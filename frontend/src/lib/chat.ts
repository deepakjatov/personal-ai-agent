import type { Conversation, Settings, StreamEvent, Turn } from './types'

export function running(status: Turn['status']) {
  return ['pending', 'accepted', 'generating', 'streaming'].includes(status)
}

export function promptText(turn: Pick<Turn, 'question' | 'file'>) {
  return turn.file ? turn.question + '\n\n--- File: ' + turn.file.name + ' ---\n' + turn.file.text : turn.question
}

export function previousRuns(chat: Conversation | undefined, retry: boolean) {
  const turns = chat?.turns ?? []
  if (!retry || !turns.length) return turns
  return [...turns.slice(0, -1), { ...turns[turns.length - 1], superseded: true }]
}

export function context(chat: Conversation | undefined, n: number) {
  if (!n || !chat) return []
  return chat.turns.filter(t => t.status === 'done' && !t.superseded).slice(-n).flatMap(t => [
    { role: 'user', content: promptText(t) },
    {
      role: 'assistant',
      content: t.answer
        + (t.search?.files?.length ? '\nFiles returned: ' + t.search.files.map(f => f.name).join(', ') : '')
        + (t.driveSearch?.files?.length ? '\nDrive files returned: ' + t.driveSearch.files.map(f => f.name).join(', ') : '')
        + (t.emailSearch?.emails?.length ? '\nEmails returned: ' + t.emailSearch.emails.map(e => `${e.subject} (from ${e.sender})`).join('; ') : '')
        + (t.emailDraft ? `\nDraft card (${t.emailDraft.status}): To: ${t.emailDraft.to} | Subject: ${t.emailDraft.subject} | Body: ${t.emailDraft.body}` : ''),
    },
  ])
}

export function advance(turn: Turn, event: StreamEvent): Turn {
  const current = { ...turn, elapsed: event.elapsed_ms }
  switch (event.type) {
    case 'accepted': return { ...current, status: 'accepted', runId: event.run_id }
    case 'generating': return { ...current, status: 'generating' }
    case 'tool_start':
      if (event.name === 'find_emails' || event.name === 'summarize_emails') {
        return {
          ...current, status: 'generating', answer: '',
          emailSearch: {
            query: event.query,
            direct: event.direct,
            mode: event.name === 'summarize_emails' ? 'summarize' : 'search',
            start: event.elapsed_ms,
          },
        }
      }
      if (event.name === 'mcp_tool') {
        const [server = 'MCP', tool = ''] = event.query.split(' · ')
        return {
          ...current, status: 'generating', answer: '',
          mcpRun: { server, tool, label: event.query, start: event.elapsed_ms },
        }
      }
      if (event.name === 'find_drive_files' || event.name === 'read_drive_file') {
        return {
          ...current, status: 'generating', answer: '',
          driveSearch: {
            query: event.query,
            direct: event.direct,
            mode: event.name === 'read_drive_file' ? 'read' : 'search',
            start: event.elapsed_ms,
          },
        }
      }
      if (event.name === 'draft_email') {
        return {
          ...current, status: 'generating', answer: '',
          emailDraft: { to: event.query, subject: '', body: '', status: 'pending' },
        }
      }
      return {
        ...current, status: 'generating', answer: '',
        search: { query: event.query, direct: event.direct, start: event.elapsed_ms },
      }
    case 'tool_result':
      if (event.draft) {
        return { ...current, emailDraft: event.draft }
      }
      if (event.mcp_result && current.mcpRun) {
        return {
          ...current,
          mcpRun: {
            ...current.mcpRun,
            server: event.mcp_result.server,
            tool: event.mcp_result.tool,
            preview: event.mcp_result.preview,
            ok: event.mcp_result.ok,
            end: event.elapsed_ms,
          },
        }
      }
      if (event.drive_files !== undefined && current.driveSearch) {
        return {
          ...current, driveSearch: { ...current.driveSearch, end: event.elapsed_ms, total: event.total, files: event.drive_files },
        }
      }
      if (event.emails !== undefined && current.emailSearch) {
        return {
          ...current, emailSearch: { ...current.emailSearch, end: event.elapsed_ms, total: event.total, emails: event.emails },
        }
      }
      return current.search ? {
        ...current, search: { ...current.search, end: event.elapsed_ms, total: event.total, files: event.files },
      } : current
    case 'delta': return {
      ...current, status: 'streaming', answer: current.answer + event.content,
      firstToken: current.firstToken ?? event.elapsed_ms,
    }
    case 'done': return { ...current, status: 'done', usage: event, firstToken: event.first_token_ms }
    case 'error': return { ...current, status: 'error', error: event.message }
  }
}

export function restore(chats: Conversation[]): Conversation[] {
  return chats.map(chat => ({
    ...chat, turns: chat.turns.map(t => running(t.status) ? { ...t, status: 'stopped' } : t),
  }))
}

export function chooseModel(available: {name: string; size: number}[], preferred: Settings['model']) {
  return available.find(m => m.name === preferred)?.name
    ?? [...available].sort((a, b) => a.size - b.size)[0]?.name
    ?? ''
}

export const duration = (ms: number) => ms < 1000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(2) + ' s'
