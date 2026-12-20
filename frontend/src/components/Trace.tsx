import { Activity, Check, Cpu, FolderSearch, HardDrive, Mail, MessageSquare, Plug, Server, Text, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { duration, running } from '../lib/chat'
import type { Turn } from '../lib/types'
import { IconButton } from './Ui'

const labels = {
  pending: 'Sending', accepted: 'Accepted', generating: 'Generating', streaming: 'Streaming',
  done: 'Completed', error: 'Failed', stopped: 'Stopped',
}

export function Trace({turns, selected, select, close}: {
  turns: Turn[]; selected?: string; select: (id: string) => void; close: () => void
}) {
  const turn = turns.find(t => t.id === selected) ?? turns.at(-1)
  const [now, setNow] = useState(Date.now)
  const live = turn && running(turn.status)
  useEffect(() => {
    if (!live) return
    const interval = setInterval(() => setNow(Date.now()), 100)
    return () => clearInterval(interval)
  }, [live])
  const usage = turn?.usage
  const input = usage?.input_tokens ?? 0
  const output = usage?.output_tokens ?? 0
  const total = input + output
  const search = turn?.search
  const driveSearch = turn?.driveSearch
  const emailSearch = turn?.emailSearch
  const emailDraft = turn?.emailDraft
  const mcpRun = turn?.mcpRun
  const directTool = search?.direct || (driveSearch?.direct && driveSearch.mode !== 'read') || (emailSearch?.direct && emailSearch.mode !== 'summarize')
  const nodes = [
    {icon: MessageSquare, label: 'User message', detail: turn ? turn.question : 'Waiting for a message'},
    {icon: Server, label: 'FastAPI', detail: turn?.runId ? 'Request accepted' : 'Validate request'},
    ...(!directTool ? [{icon: Cpu, label: 'Ollama', detail: turn?.model || 'Run local model'}] : []),
    ...(search ? [{icon: FolderSearch, label: 'Orbit Storage', detail: (search.query || 'All files') +
      (search.total != null ? ' · ' + search.total + ' found' : '')}] : []),
    ...(driveSearch ? [{icon: HardDrive, label: driveSearch.mode === 'read' ? 'Read Drive file' : 'Find Drive files', detail: (driveSearch.query || 'Recent Drive files') +
      (driveSearch.total != null ? ' · ' + driveSearch.total + ' found' : '')}] : []),
    ...(emailSearch ? [{icon: Mail, label: emailSearch.mode === 'summarize' ? 'Summarize emails' : 'Find emails', detail: (emailSearch.query || 'Recent emails') +
      (emailSearch.total != null ? ' · ' + emailSearch.total + ' found' : '')}] : []),
    ...(emailDraft ? [{icon: Mail, label: 'Draft email', detail: emailDraft.to || 'Editable draft'}] : []),
    ...(mcpRun ? [{icon: Plug, label: 'MCP tool', detail: mcpRun.label + (mcpRun.ok === false ? ' · error' : '')}] : []),
    {icon: Text, label: 'Response', detail: usage ? (usage.finish_reason === 'length' ? 'Output limit reached' : 'Stream complete') : 'Stream tokens'},
  ]
  const stage = !turn ? -1 : usage ? nodes.length : turn.answer ? nodes.length - 1 :
    (search || driveSearch || emailSearch || emailDraft || mcpRun) ? nodes.length - 2 : turn.runId ? 2 : 1
  return <aside className="inspector">
    <header><Activity /><h2>Run trace</h2><IconButton icon={X} label="Close trace" onClick={close} /></header>
    <div className="panel-body">
      {turn && <>
        <select className="run-select" aria-label="Select run" value={turn.id} onChange={e => select(e.target.value)}>
          {turns.map((t,i) => <option value={t.id} key={t.id}>Run {i+1}{t.superseded && ' (previous)'} · {t.question.slice(0,60)}</option>)}
        </select>
        <div className="row">
          <span className={'run-state ' + turn.status}>{labels[turn.status]}</span>
          <span className="timing">{duration(live ? Math.max(now - turn.started, turn.elapsed) : turn.elapsed)}</span>
        </div>
      </>}
      <div className="nodes">
        {nodes.map(({icon:Icon, label, detail},i) =>
          <div key={label} className={'node ' + (stage > i ? 'complete' : stage === i ? live ? 'live' : 'failed' : '')}>
            <div className="node-icon"><Icon /></div>
            <div>{label}<small title={detail}>{detail}</small></div>
            {stage > i && <Check size={15} className="mint" />}
          </div>)}
      </div>
      {!turn ? <p>Send a message to follow it through FastAPI and Ollama, then inspect token usage and response times here.</p> :
        <>
          {turn.error && <p className="danger">{turn.error}</p>}
          {search && <details>
            <summary>Orbit Storage details</summary>
            <dl>
              <dt>Tool</dt><dd>find_files · {search.direct ? 'Direct request' : 'Ollama tool call'}</dd>
              <dt>Search</dt><dd>{search.query || 'All files'}</dd>
              <dt>Matches</dt><dd>{search.total ?? '—'}</dd>
              <dt>Search time</dt><dd>{search.end == null ? '—' : duration(search.end - search.start)}</dd>
            </dl>
          </details>}
          {driveSearch && <details>
            <summary>Google Drive details</summary>
            <dl>
              <dt>Tool</dt><dd>{driveSearch.mode === 'read' ? 'read_drive_file' : 'find_drive_files'} · {driveSearch.direct ? 'Direct request' : 'Ollama tool call'}</dd>
              <dt>Query</dt><dd>{driveSearch.query || 'Recent Drive files'}</dd>
              <dt>Matches</dt><dd>{driveSearch.total ?? '—'}</dd>
              <dt>Search time</dt><dd>{driveSearch.end == null ? '—' : duration(driveSearch.end - driveSearch.start)}</dd>
            </dl>
          </details>}
          {mcpRun && <details>
            <summary>MCP tool details</summary>
            <dl>
              <dt>Server</dt><dd>{mcpRun.server}</dd>
              <dt>Tool</dt><dd>{mcpRun.tool}</dd>
              <dt>Status</dt><dd>{mcpRun.ok == null ? '—' : mcpRun.ok ? 'OK' : 'Error'}</dd>
              <dt>Duration</dt><dd>{mcpRun.end == null ? '—' : duration(mcpRun.end - mcpRun.start)}</dd>
              {mcpRun.preview && <><dt>Output preview</dt><dd>{mcpRun.preview}</dd></>}
            </dl>
          </details>}
          {emailSearch && <details>
            <summary>Email search details</summary>
            <dl>
              <dt>Tool</dt><dd>find_emails · {emailSearch.direct ? 'Direct request' : 'Ollama tool call'}</dd>
              <dt>Query</dt><dd>{emailSearch.query || 'Recent emails'}</dd>
              <dt>Matches</dt><dd>{emailSearch.total ?? '—'}</dd>
              <dt>Search time</dt><dd>{emailSearch.end == null ? '—' : duration(emailSearch.end - emailSearch.start)}</dd>
            </dl>
          </details>}
          {!directTool && <>
          <hr />
          <h3>Performance</h3>
          <div className="metrics">
            <div><small>First token</small>{turn.firstToken != null ? duration(turn.firstToken) : '—'}</div>
            <div><small>Tokens / sec</small>{usage?.tokens_per_second ?? '—'}</div>
          </div>
          <div className="row">Token usage <b>{total || '—'}</b></div>
          <div className="token-bar">{total > 0 && <div style={{width: 100 * input / total + '%'}} />}</div>
          <div className="row legend"><span>Input {usage?.input_tokens ?? '—'}</span><span>Output {usage?.output_tokens ?? '—'}</span></div>
          </>}
          <details>
            <summary>Request details</summary>
            <dl>
              <dt>Run ID</dt><dd>{turn.runId ?? '—'}</dd>
              <dt>System prompt</dt><dd>{turn.system || '—'}</dd>
              <dt>Previous turns</dt><dd>{turn.historyCount}</dd>
              {Object.entries(turn.options).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value ?? 'Random'}</dd></div>)}
            </dl>
          </details>
          <details>
            <summary>Prompt and response</summary>
            <dl>
              <dt>Prompt</dt><dd>{turn.question}</dd>
              {turn.file && <><dt>{turn.file.name}</dt><dd>{turn.file.text}</dd></>}
              <dt>Response</dt><dd>{turn.answer || '—'}</dd>
            </dl>
          </details>
        </>}
    </div>
  </aside>
}
