import { useEffect, useState } from 'react'
import { ArrowUpRight, Check, Cpu, KeyRound, LoaderCircle, Plug, Search, MessageSquare, Activity, Trash2 } from 'lucide-react'
import type { Workspace } from '../hooks/useWorkspace'
import { defaults, PROVIDER_LABELS, PROVIDERS, type CloudProviderId, type Dialog, type Page, type ProviderId, type ProviderKeyStatus, type Settings } from '../lib/types'
import { duration } from '../lib/chat'
import { Integrations } from './Integrations'
import { ModelProviders } from './ModelProviders'
import { deleteProviderKey, getProviderKeys, listModels, saveProviderKey } from '../lib/api'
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

const KEY_PLACEHOLDERS: Record<CloudProviderId, string> = {
  openai: 'sk-...',
  gemini: 'AIza...',
  mistral: 'Mistral API key',
  groq: 'gsk_...',
}

export function Preferences({ws, close, refresh, asPage, openPage}: Pick<Props, 'ws' | 'close' | 'refresh'> & { asPage?: boolean; openPage?: (page: Page) => void }) {
  const [draft, setDraft] = useState(ws.settings)
  const [checking, setChecking] = useState(false)
  const [savingKey, setSavingKey] = useState(false)
  const [keyInput, setKeyInput] = useState('')
  const [keyStates, setKeyStates] = useState<Partial<Record<CloudProviderId, ProviderKeyStatus>>>({})
  const [message, setMessage] = useState('')
  const [success, setSuccess] = useState(false)
  const [integrations, showIntegrations] = useState(false)
  const [providers, showProviders] = useState(false)
  const patch = (values: Partial<Settings>) => setDraft(prev => ({...prev, ...values}))

  useEffect(() => {
    let active = true
    getProviderKeys().then(res => {
      if (!active) return
      const map: Partial<Record<CloudProviderId, ProviderKeyStatus>> = {}
      for (const item of res.providers) map[item.provider] = item
      setKeyStates(map)
    }).catch(() => undefined)
    return () => { active = false }
  }, [])

  if (integrations) return <Integrations ws={ws} close={() => showIntegrations(false)} />
  if (providers) return <ModelProviders ws={ws} close={() => showProviders(false)} refresh={refresh} />

  const activeProvider: ProviderId = draft.provider
  const cloudProvider = activeProvider === 'ollama' ? null : activeProvider
  const activeKeyState = cloudProvider ? keyStates[cloudProvider] : undefined

  async function saveKey() {
    if (!cloudProvider || !keyInput.trim()) return
    setSavingKey(true)
    setMessage('')
    try {
      const saved = await saveProviderKey(cloudProvider, keyInput.trim())
      setKeyStates(prev => ({ ...prev, [cloudProvider]: saved }))
      setKeyInput('')
      setSuccess(true)
      setMessage(`${PROVIDER_LABELS[cloudProvider]} API key saved securely to your workspace.`)
      refresh()
    } catch (e) {
      setSuccess(false)
      setMessage((e as Error).message)
    } finally {
      setSavingKey(false)
    }
  }

  async function removeKey() {
    if (!cloudProvider) return
    setSavingKey(true)
    setMessage('')
    try {
      const removed = await deleteProviderKey(cloudProvider)
      setKeyStates(prev => ({ ...prev, [cloudProvider]: removed }))
      setSuccess(true)
      setMessage(removed.configured
        ? `Removed workspace key. Using server default for ${PROVIDER_LABELS[cloudProvider]}.`
        : `${PROVIDER_LABELS[cloudProvider]} API key removed.`)
      refresh()
    } catch (e) {
      setSuccess(false)
      setMessage((e as Error).message)
    } finally {
      setSavingKey(false)
    }
  }

  async function test() {
    setChecking(true)
    setMessage('')
    try {
      const endpoint = draft.endpoint.trim().replace(/\/+$/, '')
      const models = await listModels(endpoint, undefined, activeProvider)
      setMessage(`Connected to ${PROVIDER_LABELS[activeProvider]} · ${models.length} chat models available`)
      setSuccess(true)
    } catch (e) {
      setSuccess(false)
      setMessage((e as Error).message)
    } finally { setChecking(false) }
  }

  return <Modal title="Settings" close={close} asPage={asPage}>
    <form onSubmit={e => {
      e.preventDefault()
      ws.patch({ ...draft, endpoint: draft.endpoint.trim().replace(/\/+$/, '') })
      refresh()
      close()
    }}>
      <label>Model provider
        <select disabled={checking || savingKey} value={activeProvider}
          onChange={e => {
            patch({ provider: e.target.value as ProviderId })
            setKeyInput('')
            setMessage('')
          }}>
          {PROVIDERS.map(id => <option key={id} value={id}>
            {PROVIDER_LABELS[id]}{id === 'ollama' ? ' (Local / Tunnel)' : keyStates[id]?.configured ? ' · Key saved' : ''}
          </option>)}
        </select>
      </label>

      {activeProvider === 'ollama' ? <>
        <label>Ollama address
          {ws.account.custom_ollama ? <>
            <input type="url" list="ollama-endpoints" disabled={checking} value={draft.endpoint}
              placeholder="https://ollama.deepakjatov.space"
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
      </> : cloudProvider && <div className="provider-key-box">
        <div className="row">
          <span className="hint">
            <KeyRound size={13} />{' '}
            {activeKeyState?.configured
              ? `${activeKeyState.source === 'server' ? 'Server key' : 'Workspace key'} active (${activeKeyState.hint})`
              : `No ${PROVIDER_LABELS[cloudProvider]} API key saved yet`}
          </span>
          {activeKeyState?.source === 'workspace' && <button type="button" className="danger compact"
            disabled={savingKey || checking} onClick={() => void removeKey()}>
            <Trash2 size={13} />Remove
          </button>}
        </div>
        <label>{activeKeyState?.source === 'workspace' ? `Replace ${PROVIDER_LABELS[cloudProvider]} API key` : `${PROVIDER_LABELS[cloudProvider]} API key`}
          <div className="provider-key-input">
            <input type="password" autoComplete="off" spellCheck={false}
              disabled={savingKey || checking}
              value={keyInput}
              placeholder={KEY_PLACEHOLDERS[cloudProvider]}
              onChange={e => { setKeyInput(e.target.value); setMessage('') }} />
            <button type="button" className="outlined compact"
              disabled={savingKey || checking || !keyInput.trim()}
              onClick={() => void saveKey()}>
              {savingKey ? <LoaderCircle className="turning" size={14} /> : 'Save key'}
            </button>
          </div>
        </label>
        <div className="row">
          <small>Encrypted per workspace. Never sent to your browser after saving.</small>
          <button type="button" className="outlined compact" disabled={checking || savingKey} onClick={test}>
            {checking && <LoaderCircle className="turning" />}Test connection
          </button>
        </div>
      </div>}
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
      <button type="button" className="outlined manage-integrations" onClick={() => openPage ? openPage('providers') : showProviders(true)}>
        <Cpu />Manage model providers
      </button>
      <button type="button" className="outlined manage-integrations" onClick={() => openPage ? openPage('integrations') : showIntegrations(true)}>
        <Plug />Manage integrations
      </button>
      <p>Chats and settings are saved to your account. Use Ctrl + Enter to send when Enter is off.</p>
      <div className="form-actions">
        {!asPage && <button type="button" className="quiet" onClick={close}>Cancel</button>}
        <button type="submit" className="primary" disabled={checking}><Check />Save settings</button>
      </div>
    </form>
  </Modal>
}
