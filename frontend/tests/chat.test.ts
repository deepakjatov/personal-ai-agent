import { test } from 'node:test'
import assert from 'node:assert/strict'
import { advance, chooseModel, context, previousRuns, promptText, restore } from '../src/lib/chat'
import { decodeEvents } from '../src/lib/api'
import { defaults, type Turn } from '../src/lib/types'
import { downloadUrl, formatBytes } from '../src/lib/files'
import { MCP_PRESETS } from '../src/lib/mcpCatalog'

const turn: Turn = {
  id: 't', question: 'hi', answer: 'hello', started: 1, elapsed: 10, status: 'done', model: 'sample',
  options: defaults.options, historyCount: 0,
}

test('model selection honors user preference then chooses smallest locally available model', () => {
  const options = [{ name:'large', size: 9 }, { name:'small', size: 3 }]
  assert.equal(chooseModel(options, 'large'), 'large')
  assert.equal(chooseModel(options, 'missing'), 'small')
  assert.equal(chooseModel([], 'missing'), '')
})

test('stream decoder preserves Unicode across split packets and handles final unterminated line', async () => {
  const data = new TextEncoder().encode('{"type":"delta","content":"❤️世界"}\n\n{"type":"done"}')
  const body = new ReadableStream({
    start(controller) {
      for (const byte of data) controller.enqueue(Uint8Array.of(byte))
      controller.close()
    },
  })
  const result = []
  for await (const event of decodeEvents(body)) result.push(event)
  assert.deepEqual(result, [{type:'delta', content:'❤️世界'}, {type:'done'}])
})

test('context skips interrupted answers and honors the turn count', () => {
  const chat = { id: 'a', title: 'a', turns: [
    {...turn, question:'old'}, turn, {...turn, status: 'error' as const},
  ]}
  assert.deepEqual(context(chat, 0), [])
  assert.deepEqual(context(chat, 1), [{role:'user', content:'hi'}, {role:'assistant', content:'hello'}])
  assert.equal(context(chat, 10).length, 4)
})

test('the first token timestamp survives later deltas and a reload marks incomplete turns stopped', () => {
  const started = advance({...turn, answer:''}, {type:'delta', elapsed_ms:64, content:'Hi'})
  const next = advance(started, {type:'delta', elapsed_ms:100, content:'!'})
  assert.equal(next.firstToken, 64)
  assert.equal(next.answer, 'Hi!')
  const saved = restore([{id:'1', title:'test', turns:[turn, next]}])
  assert.deepEqual(saved[0].turns.map(t => t.status), ['done', 'stopped'])
})

test('attachments are included with the original question', () => {
  const result = promptText({...turn, file: {name:'note.txt', text:'Text to summarize'}})
  assert.match(result, /^hi.*note\.txt.*Text to summarize$/s)
})

test('regeneration retains previous traces without duplicating context', () => {
  const chat = { id: 'one', title: 'Example', turns: [turn] }
  const turns = previousRuns(chat, true)
  assert.equal(turns[0].superseded, true)
  assert.equal(turn.superseded, undefined)
  turns.push({...turn, id:'new', answer:'replacement'})
  assert.deepEqual(context({...chat, turns}, 5).map(m => m.content), ['hi', 'replacement'])
})

test('file search events persist verified cards and escape filenames in download URLs', () => {
  const file = {name:'March #2 & tax.pdf', version:'v1', modified:0, size:1048576}
  const started = advance(turn, {
    type:'tool_start', name:'find_files', direct:false, query:'tax', elapsed_ms:8,
  })
  const result = advance(started, {type:'tool_result', files:[file], total:1, elapsed_ms:15})
  assert.deepEqual(result.search, {query:'tax', direct:false, start:8, end:15, total:1, files:[file]})
  assert.equal(downloadUrl(file), '/api/files/download?name=March+%232+%26+tax.pdf&version=v1')
  assert.equal(formatBytes(file.size), '1 MiB')
})

test('email search events record summary cards separately from files', () => {
  const email = {
    id: 'm1', thread_id: 't1', sender: 'Alice <a@example.com>', subject: 'Invoice',
    date: 'Sat, 20 Dec 2026 01:00:00 +0530', snippet: 'Attached', unread: true,
  }
  const started = advance(turn, {
    type: 'tool_start', name: 'find_emails', direct: true, query: 'is:unread', elapsed_ms: 4,
  })
  const result = advance(started, { type: 'tool_result', emails: [email], total: 1, elapsed_ms: 12 })
  assert.deepEqual(result.emailSearch, { query: 'is:unread', mode: 'search', direct: true, start: 4, end: 12, total: 1, emails: [email] })
  assert.equal(result.search, undefined)
})

test('summarize and draft tool events update turn state cleanly', () => {
  const sumStarted = advance(turn, {
    type: 'tool_start', name: 'summarize_emails', direct: true, query: '', elapsed_ms: 5,
  })
  assert.equal(sumStarted.emailSearch?.mode, 'summarize')

  const draft = { to: 'bob@example.com', subject: 'Hello', body: 'Hi Bob', status: 'pending' as const }
  const draftStarted = advance(turn, {
    type: 'tool_start', name: 'draft_email', direct: false, query: 'bob@example.com', elapsed_ms: 6,
  })
  const draftDone = advance(draftStarted, { type: 'tool_result', draft, total: 1, elapsed_ms: 9 })
  assert.deepEqual(draftDone.emailDraft, draft)
})

test('drive search and read events record Drive cards separately from local files', () => {
  const driveFile = {
    id: 'drv_1', name: 'notes.md', version: '1', modifiedTime: '2026-12-20T01:00:00Z', size: '256',
  }
  const started = advance(turn, {
    type: 'tool_start', name: 'find_drive_files', direct: true, query: 'notes', elapsed_ms: 5,
  })
  const result = advance(started, { type: 'tool_result', drive_files: [driveFile], total: 1, elapsed_ms: 14 })
  assert.deepEqual(result.driveSearch, {
    query: 'notes', mode: 'search', direct: true, start: 5, end: 14, total: 1, files: [driveFile],
  })
  assert.equal(result.search, undefined)

  const readStarted = advance(turn, {
    type: 'tool_start', name: 'read_drive_file', direct: true, query: 'notes.md', elapsed_ms: 7,
  })
  assert.equal(readStarted.driveSearch?.mode, 'read')
})

test('mcp tool events record server, tool, and preview in turn state', () => {
  const started = advance(turn, {
    type: 'tool_start', name: 'mcp_tool', direct: false, query: 'Drive MCP · search_files', elapsed_ms: 10,
  })
  const finished = advance(started, {
    type: 'tool_result',
    mcp_result: { server: 'Drive MCP', tool: 'search_files', preview: 'Found report.pdf', ok: true },
    total: 1,
    elapsed_ms: 25,
  })
  assert.deepEqual(finished.mcpRun, {
    server: 'Drive MCP', tool: 'search_files', label: 'Drive MCP · search_files',
    start: 10, end: 25, preview: 'Found report.pdf', ok: true,
  })
})

test('mcp catalog presets have unique ids and valid HTTPS endpoints', () => {
  const ids = new Set(MCP_PRESETS.map(p => p.id))
  assert.equal(ids.size, MCP_PRESETS.length)
  for (const required of ['drive', 'docs', 'sheets', 'slack', 'github', 'notion']) {
    assert.ok(ids.has(required), `missing preset: ${required}`)
  }
  for (const preset of MCP_PRESETS) {
    assert.equal(new URL(preset.url).protocol, 'https:')
  }
})
