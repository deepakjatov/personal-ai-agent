import { useState } from 'react'
import { ArrowUpRight, Check, LoaderCircle, Plug, Search, MessageSquare, Activity } from 'lucide-react'
import type { Workspace } from '../hooks/useWorkspace'
import { defaults, type Dialog, type Settings } from '../lib/types'
import { duration } from '../lib/chat'
import { Integrations } from './Integrations'
import { listModels } from '../lib/api'
import { prompts } from '../lib/prompts'
import { Modal, Toggle } from './Ui'

interface Props {
  ws: Workspace
  dialog: Dialog
  close: () => void
  navigate: (id: string, turnId?: string) => void
  suggest: (text: string) => void
  refresh: () => void
}

export function Dialogs({ws, dialog, close, navigate, suggest, refresh}: Props) {
  const [term, setTerm] = useState('')
  if (dialog === 'settings') return <Preferences ws={ws} close={close} refresh={refresh} />
  if (dialog === 'system') return <Modal title="System prompt" close={close}>
    <p>Instructions for the model, applied to each new request across chats.</p>
    <textarea aria-label="System prompt" rows={8} maxLength={12000} autoFocus value={ws.settings.system}
      onChange={e => ws.patch({system: e.target.value})} />
    <div className="form-actions">
      <button className="quiet" onClick={() => ws.patch({system: defaults.system})}>Restore default</button>
      <button className="primary" onClick={close}>Done</button>
    </div>
  </Modal>
  if (dialog === 'prompts') return <Modal title="Prompt library" close={close}>
    <div className="choice-list">
      {prompts.map(p => <button key={p.title} onClick={() => suggest(p.text)}>
        <p.icon className={p.color} /><span>{p.title}<small>{p.text}</small></span><ArrowUpRight />
      </button>)}
    </div>
  </Modal>
  if (dialog === 'history') {
    const turns = ws.chats.flatMap(c => c.turns.map(t => ({chatId:c.id, ...t}))).sort((a,b) => b.started - a.started)
    return <Modal title="Run history" close={close}>
      {!turns.length && <p>Send a message to record your first model run. Each run includes a trace and performance metrics.</p>}
      <div className="choice-list">
        {turns.map(t => <button key={t.id} onClick={() => navigate(t.chatId, t.id)}>
          <Activity className={t.status === 'done' ? 'mint' : 'peach'} />
          <span>{t.question}<small>{t.model} · {t.superseded ? 'previous' : t.status} · {duration(t.elapsed)} · {new Date(t.started).toLocaleString()}</small></span>
          <ArrowUpRight />
        </button>)}
      </div>
    </Modal>
  }
  if (dialog === 'search') {
    const query = term.toLowerCase().trim()
    const results = ws.chats.filter(c => !query || c.title.toLowerCase().includes(query) ||
      c.turns.some(t => (t.question + ' ' + t.answer).toLowerCase().includes(query)))
    return <Modal title="Search chats" close={close}>
      <div className="search"><Search /><input autoFocus aria-label="Search chats" placeholder="Search titles and messages…" value={term}
        onChange={e => setTerm(e.target.value)} onKeyDown={e => {if (e.key === 'Enter' && results[0]) navigate(results[0].id)}} /></div>
      <div className="choice-list">
        {!results.length && <p>{term ? 'No matching chats.' : 'Your conversations will appear here.'}</p>}
        {results.map(c => <button key={c.id} onClick={() => navigate(c.id)}>
          <MessageSquare /><span>{c.title}<small>{c.turns.at(-1)?.question}</small></span><ArrowUpRight />
        </button>)}
      </div>
    </Modal>
  }
  return null
}

function Preferences({ws, close, refresh}: Pick<Props, 'ws' | 'close' | 'refresh'>) {
  const [draft, setDraft] = useState(ws.settings)
  const [checking, setChecking] = useState(false)
  const [message, setMessage] = useState('')
  const [success, setSuccess] = useState(false)
  const [integrations, showIntegrations] = useState(false)
  const patch = (values: Partial<Settings>) => setDraft(prev => ({...prev, ...values}))
  if (integrations) return <Integrations ws={ws} close={() => showIntegrations(false)} />
  async function test() {
    setChecking(true)
    setMessage('')
    try {
      const models = await listModels(draft.endpoint.trim().replace(/\/+$/, ''))
      setMessage('Connected · ' + models.length + ' chat models available')
      setSuccess(true)
    } catch (e) {
      setSuccess(false)
      setMessage((e as Error).message)
    } finally { setChecking(false) }
  }
  return <Modal title="Settings" close={close}>
    <form onSubmit={e => {
      e.preventDefault()
      ws.patch({ ...draft, endpoint: draft.endpoint.trim().replace(/\/+$/, '') })
      refresh()
      close()
    }}>
      <label>Ollama address
        {ws.account.custom_ollama ? <>
          <input type="url" list="ollama-endpoints" disabled={checking} value={draft.endpoint}
            placeholder="https://your-ollama-tunnel.trycloudflare.com"
            onChange={e => {patch({endpoint:e.target.value}); setMessage('')}} required />
          <datalist id="ollama-endpoints">
            {ws.account.endpoints.map(endpoint => <option key={endpoint} value={endpoint} />)}
          </datalist>
        </> : <select disabled={checking} value={draft.endpoint} onChange={e => {patch({endpoint:e.target.value}); setMessage('')}}>
          {ws.account.endpoints.map(endpoint => <option key={endpoint}>{endpoint}</option>)}
        </select>}
      </label>
      <div className="row">
        <span className="hint">{ws.account.custom_ollama ? 'Paste your HTTPS Ollama URL from start_ollama.py' : 'Runs on the Orbit server'}</span>
        <button type="button" className="outlined compact" disabled={checking} onClick={test}>
          {checking && <LoaderCircle className="turning" />}Test connection
        </button>
      </div>
      {message && <p role="status" className={success ? 'mint' : 'danger'}>{message}</p>}
      <hr />
      <Toggle label="Dark mode" value={draft.theme === 'dark'} change={v => patch({theme:v ? 'dark' : 'light'})} />
      <Toggle label="Animate the home screen" value={draft.animate} change={v => patch({animate:v})} />
      <Toggle label="Send with Enter" value={draft.enterSends} change={v => patch({enterSends:v})} />
      <Toggle label="Open trace when sending" value={draft.showTrace} change={v => patch({showTrace:v})} />
      <Toggle label="Let the agent search Orbit Storage" value={draft.fileTools} change={v => patch({fileTools:v})} />
      <small>Search files in your workspace and return download cards in chat.</small>
      <Toggle label="Let the agent access Gmail" value={draft.emailTools} change={v => patch({emailTools:v})} />
      <small>Search, summarize, and draft emails. Sending always requires UI confirmation.</small>
      <Toggle label="Let the agent access Google Drive" value={draft.driveTools} change={v => patch({driveTools:v})} />
      <small>Search and read text files uploaded through Orbit (read-only).</small>
      <Toggle label="Let the agent use MCP tools" value={draft.mcpTools} change={v => patch({mcpTools:v})} />
      <small>Call tools you explicitly enable on connected MCP servers in Integrations.</small>
      <button type="button" className="outlined manage-integrations" onClick={() => showIntegrations(true)}>
        <Plug />Manage integrations
      </button>
      <p>Chats and settings are saved to your account. Use Ctrl + Enter to send when Enter is off.</p>
      <div className="form-actions">
        <button type="button" className="quiet" onClick={close}>Cancel</button>
        <button type="submit" className="primary" disabled={checking}><Check />Save settings</button>
      </div>
    </form>
  </Modal>
}
