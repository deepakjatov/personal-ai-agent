import { useEffect, useState } from 'react'
import { Check, ChevronLeft, Cloud, KeyRound, LoaderCircle, Trash2 } from 'lucide-react'
import type { Workspace } from '../hooks/useWorkspace'
import { deleteProviderKey, getProviderKeys, listModels, saveProviderKey } from '../lib/api'
import {
  PROVIDER_LABELS,
  PROVIDERS,
  type CloudProviderId,
  type ProviderId,
  type ProviderKeyStatus,
} from '../lib/types'
import { Llama, Modal } from './Ui'

const PROVIDER_META: Record<ProviderId, { description: string; placeholder?: string }> = {
  ollama: { description: 'Local server or HTTPS tunnel (start_ollama.py)' },
  openai: { description: 'GPT-5, GPT-4.1, GPT-4o & o-series models', placeholder: 'sk-...' },
  gemini: { description: 'Gemini 2.5 Flash, Pro & Flash-Lite models', placeholder: 'AIza...' },
  mistral: { description: 'Mistral Large, Small & Codestral models', placeholder: 'Mistral API key' },
  groq: { description: 'Ultra-fast Llama, GPT-OSS & Qwen inference', placeholder: 'gsk_...' },
}

function StatusPill({ text, tone = 'green' }: { text: string; tone?: 'green' | 'accent' }) {
  return <span className={'connection-status' + (tone === 'accent' ? ' accent-pill' : '')}>{text}</span>
}

interface Props {
  ws: Workspace
  close: () => void
  refresh: () => void
  asPage?: boolean
}

export function ModelProviders({ ws, close, refresh, asPage }: Props) {
  const [keyStates, setKeyStates] = useState<Partial<Record<CloudProviderId, ProviderKeyStatus>>>({})
  const [detail, setDetail] = useState<ProviderId>()
  const [endpointDraft, setEndpointDraft] = useState(ws.settings.endpoint)
  const [keyInput, setKeyInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [checking, setChecking] = useState(false)
  const [message, setMessage] = useState('')
  const [success, setSuccess] = useState(false)

  useEffect(() => {
    let active = true
    getProviderKeys()
      .then(res => {
        if (!active) return
        const map: Partial<Record<CloudProviderId, ProviderKeyStatus>> = {}
        for (const item of res.providers) map[item.provider] = item
        setKeyStates(map)
      })
      .catch(() => undefined)
    return () => { active = false }
  }, [])

  function openDetail(id: ProviderId) {
    setDetail(id)
    setEndpointDraft(ws.settings.endpoint)
    setKeyInput('')
    setMessage('')
  }

  function useProvider(id: ProviderId) {
    ws.patch({ provider: id })
    refresh()
    setMessage(`${PROVIDER_LABELS[id]} is now your active model provider.`)
    setSuccess(true)
  }

  async function saveKey(id: CloudProviderId) {
    if (!keyInput.trim()) return
    setBusy(true)
    setMessage('')
    try {
      const saved = await saveProviderKey(id, keyInput.trim())
      setKeyStates(prev => ({ ...prev, [id]: saved }))
      setKeyInput('')
      setSuccess(true)
      setMessage(`${PROVIDER_LABELS[id]} API key saved securely to your workspace.`)
      refresh()
    } catch (e) {
      setSuccess(false)
      setMessage((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function removeKey(id: CloudProviderId) {
    setBusy(true)
    setMessage('')
    try {
      const removed = await deleteProviderKey(id)
      setKeyStates(prev => ({ ...prev, [id]: removed }))
      setSuccess(true)
      setMessage(removed.configured
        ? `Removed workspace key. Using server default for ${PROVIDER_LABELS[id]}.`
        : `${PROVIDER_LABELS[id]} API key removed.`)
      refresh()
    } catch (e) {
      setSuccess(false)
      setMessage((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function testProvider(id: ProviderId) {
    setChecking(true)
    setMessage('')
    try {
      const endpoint = (id === 'ollama' ? endpointDraft : ws.settings.endpoint).trim().replace(/\/+$/, '')
      const models = await listModels(endpoint, undefined, id)
      setMessage(`Connected to ${PROVIDER_LABELS[id]} · ${models.length} chat models available`)
      setSuccess(true)
    } catch (e) {
      setSuccess(false)
      setMessage((e as Error).message)
    } finally {
      setChecking(false)
    }
  }

  function saveOllama(setActive: boolean) {
    const cleaned = endpointDraft.trim().replace(/\/+$/, '')
    if (!cleaned) return
    ws.patch(setActive ? { provider: 'ollama', endpoint: cleaned } : { endpoint: cleaned })
    refresh()
    setSuccess(true)
    setMessage(setActive ? 'Ollama URL saved and set as active provider.' : 'Ollama URL saved.')
  }

  const activeCloud = detail && detail !== 'ollama' ? detail : null
  const activeKeyState = activeCloud ? keyStates[activeCloud] : undefined

  return <Modal title="Model providers" className="integrations" close={close} asPage={asPage}>
    {!detail ? <>
      <p>Choose which AI provider Orbit uses and manage your encrypted workspace API keys.</p>
      {PROVIDERS.map(id => {
        const isActive = ws.settings.provider === id
        const keyState = id === 'ollama' ? undefined : keyStates[id]
        const subtitle = id === 'ollama'
          ? ws.settings.endpoint
          : keyState?.configured
            ? `${keyState.source === 'server' ? 'Server key' : 'Workspace key'} · ${keyState.hint}`
            : PROVIDER_META[id].description
        return <div className="integration-row" key={id}>
          <span className="integration-logo provider-logo">
            {id === 'ollama' ? <Llama /> : <Cloud size={22} />}
          </span>
          <div className="integration-label">
            <strong>{PROVIDER_LABELS[id]}</strong>
            <small>{subtitle}</small>
          </div>
          <div className="integration-actions">
            {isActive ? <StatusPill text="Active" tone="accent" />
              : keyState?.configured ? <StatusPill text="Connected" /> : null}
            {!isActive && (id === 'ollama' || keyState?.configured) && (
              <button type="button" className="outlined" onClick={() => useProvider(id)}>Use</button>
            )}
            <button type="button" className="outlined" onClick={() => openDetail(id)}>
              {id === 'ollama' || keyState?.configured ? 'Manage' : 'Configure'}
            </button>
          </div>
        </div>
      })}
    </> : <>
      <button type="button" className="integration-back" onClick={() => { setDetail(undefined); setMessage('') }}>
        <ChevronLeft />All model providers
      </button>
      <div className="integration-row">
        <span className="integration-logo provider-logo">
          {detail === 'ollama' ? <Llama /> : <Cloud size={22} />}
        </span>
        <div className="integration-label">
          <strong>{PROVIDER_LABELS[detail]}</strong>
          <small>{PROVIDER_META[detail].description}</small>
        </div>
        <div className="integration-actions">
          {ws.settings.provider === detail && <StatusPill text="Active" tone="accent" />}
        </div>
      </div>

      {detail === 'ollama' ? <form className="provider-detail-form" onSubmit={e => { e.preventDefault(); saveOllama(true) }}>
        <label>Ollama address
          {ws.account.custom_ollama ? <>
            <input type="url" list="providers-ollama-endpoints" disabled={checking} value={endpointDraft}
              placeholder="https://ollama.deepakjatov.space"
              onChange={e => { setEndpointDraft(e.target.value); setMessage('') }} required />
            <datalist id="providers-ollama-endpoints">
              {ws.account.endpoints.map(endpoint => <option key={endpoint} value={endpoint} />)}
            </datalist>
          </> : <select disabled={checking} value={endpointDraft} onChange={e => { setEndpointDraft(e.target.value); setMessage('') }}>
            {ws.account.endpoints.map(endpoint => <option key={endpoint}>{endpoint}</option>)}
          </select>}
        </label>
        <small>{ws.account.custom_ollama ? 'Paste your HTTPS Ollama URL from start_ollama.py.' : 'Runs on the Orbit server.'}</small>
        <div className="integration-controls">
          <button type="button" className="outlined" disabled={checking} onClick={() => void testProvider('ollama')}>
            {checking && <LoaderCircle className="turning" size={14} />}Test connection
          </button>
          <div className="integration-actions">
            <button type="button" className="outlined" disabled={checking} onClick={() => saveOllama(false)}>Save URL</button>
            <button type="submit" className="primary" disabled={checking}><Check size={15} />Save &amp; use</button>
          </div>
        </div>
      </form> : activeCloud && <div className="provider-detail-form">
        <div className="provider-key-box">
          <div className="row">
            <span className="hint">
              <KeyRound size={13} />{' '}
              {activeKeyState?.configured
                ? `${activeKeyState.source === 'server' ? 'Server key' : 'Workspace key'} active (${activeKeyState.hint})`
                : `No ${PROVIDER_LABELS[activeCloud]} API key saved yet`}
            </span>
            {activeKeyState?.source === 'workspace' && (
              <button type="button" className="danger compact" disabled={busy || checking} onClick={() => void removeKey(activeCloud)}>
                <Trash2 size={13} />Remove
              </button>
            )}
          </div>
          <label>{activeKeyState?.source === 'workspace' ? `Replace ${PROVIDER_LABELS[activeCloud]} API key` : `${PROVIDER_LABELS[activeCloud]} API key`}
            <div className="provider-key-input">
              <input type="password" autoComplete="off" spellCheck={false}
                disabled={busy || checking}
                value={keyInput}
                placeholder={PROVIDER_META[activeCloud].placeholder}
                onChange={e => { setKeyInput(e.target.value); setMessage('') }} />
              <button type="button" className="outlined compact"
                disabled={busy || checking || !keyInput.trim()}
                onClick={() => void saveKey(activeCloud)}>
                {busy ? <LoaderCircle className="turning" size={14} /> : 'Save key'}
              </button>
            </div>
          </label>
          <small>Encrypted per workspace. Never sent back to your browser after saving.</small>
        </div>
        <div className="integration-controls">
          <button type="button" className="outlined" disabled={checking || busy} onClick={() => void testProvider(activeCloud)}>
            {checking && <LoaderCircle className="turning" size={14} />}Test connection
          </button>
          {ws.settings.provider !== activeCloud && (
            <button type="button" className="primary" disabled={checking || busy || !activeKeyState?.configured}
              onClick={() => useProvider(activeCloud)}>
              <Check size={15} />Use {PROVIDER_LABELS[activeCloud]}
            </button>
          )}
        </div>
      </div>}
    </>}
    {message && <p role="status" className={success ? 'mint' : 'danger'}>{message}</p>}
  </Modal>
}
