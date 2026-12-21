import { Bell, Check, ChevronDown, Cloud, MessageSquare, MessagesSquare, Mic, PanelLeft, RefreshCw, SlidersHorizontal, Activity, Box, Menu } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Connection } from '../hooks/useModels'
import { getProviderKeys } from '../lib/api'
import { PROVIDER_LABELS, PROVIDERS, type CloudProviderId, type Panel, type ProviderId, type ProviderKeyStatus } from '../lib/types'
import { IconButton, Llama } from './Ui'

interface Props {
  provider: ProviderId
  model: string
  connection: Connection
  choose: (model: string) => void
  chooseProvider: (provider: ProviderId) => void
  mode: 'chat' | 'voice'
  setMode: (mode: 'chat' | 'voice') => void
  panel: Panel
  toggle: (panel: Panel) => void
  openSidebar: () => void
  collapsed: boolean
  settings: () => void
  openAlerts: () => void
  unread: number
}

export function Header({provider, model, connection, choose, chooseProvider, mode, setMode, panel, toggle, openSidebar, collapsed, settings, openAlerts, unread}: Props) {
  const [open, setOpen] = useState(false)
  const [keyStates, setKeyStates] = useState<Partial<Record<CloudProviderId, ProviderKeyStatus>>>({})
  const root = useRef<HTMLDivElement>(null)
  const {models, error, loading, refresh} = connection
  const label = PROVIDER_LABELS[provider]
  useEffect(() => {
    const hide = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false)
    }
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', hide)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', hide)
      document.removeEventListener('keydown', escape)
    }
  }, [])
  useEffect(() => {
    if (!open) return
    let active = true
    getProviderKeys().then(res => {
      if (!active) return
      const map: Partial<Record<CloudProviderId, ProviderKeyStatus>> = {}
      for (const item of res.providers) map[item.provider] = item
      setKeyStates(map)
    }).catch(() => undefined)
    return () => { active = false }
  }, [open])
  return <header className="topbar">
    <IconButton className="mobile-only" icon={Menu} label="Open menu" onClick={openSidebar} />
    {collapsed && <IconButton icon={PanelLeft} className="desktop-only" label="Show sidebar" onClick={openSidebar} />}
    <div ref={root} className="model-wrap">
      <button className="model-btn" aria-label="Select model" aria-expanded={open} onClick={() => setOpen(!open)}>
        {provider === 'ollama' ? <Llama /> : <Cloud size={16} />}
        <span>{model || (loading ? 'Connecting…' : 'Select model')}</span>
        <ChevronDown size={15} />
      </button>
      {open && <div className="model-menu popup">
        <div className="provider-select-wrap">
          <label htmlFor="orbit-provider-select">Provider</label>
          <select id="orbit-provider-select" aria-label="Model provider" value={provider}
            onChange={e => chooseProvider(e.target.value as ProviderId)}>
            {PROVIDERS.map(id => <option key={id} value={id}>
              {PROVIDER_LABELS[id]}{id === 'ollama' ? ' (Local)' : keyStates[id]?.configured ? ' · Connected' : ' · Add key'}
            </option>)}
          </select>
        </div>
        <div className="row"><b>{label} models</b><IconButton className={loading ? 'spin' : ''} icon={RefreshCw} label="Refresh models" onClick={refresh} /></div>
        {models.map(m => <button key={m.name} onClick={() => {choose(m.name); setOpen(false)}}>
          <Box /><span>{m.name}<small>{m.size > 0 ? `${m.parameters} · ${(m.size / 1e9).toFixed(1)} GB` : (m.label || m.family || 'Cloud')}</small></span>
          {m.name === model && <Check className="accent" />}
        </button>)}
        {!models.length && <p>{loading ? `Checking ${label}…` : error || (provider === 'ollama'
          ? 'No chat models found. Run ollama pull gpt-oss:20b to install one.'
          : `No ${label} chat models available.`)}</p>}
        <button className="menu-footer" onClick={() => {setOpen(false); settings()}}>
          Manage model providers
        </button>
      </div>}
    </div>
    {!error && model && <span className="local-badge">{provider === 'ollama' ? 'Local' : label}</span>}
    <div className="mode-switch" role="tablist" aria-label="Interaction mode">
      <button type="button" role="tab" aria-selected={mode === 'chat'} className={mode === 'chat' ? 'active' : ''} onClick={() => setMode('chat')}>
        <MessageSquare /><span>Chat</span>
      </button>
      <button type="button" role="tab" aria-selected={mode === 'voice'} className={mode === 'voice' ? 'active' : ''} onClick={() => setMode('voice')}>
        <Mic /><span>Voice</span>
      </button>
    </div>
    <div className="toolbar">
      <button className="alert-bell" title="Alerts" aria-label={unread ? `Alerts, ${unread} unread` : 'Alerts'} onClick={openAlerts}>
        <Bell />{unread > 0 && <b>{unread > 99 ? '99+' : unread}</b>}
      </button>
      <button title="Toggle chat panel" aria-label="Toggle chat panel" aria-pressed={panel === 'chats'} onClick={() => toggle('chats')}>
        <MessagesSquare /><span>Chats</span>
      </button>
      <button title="Run trace" aria-label="Run trace" aria-pressed={panel === 'trace'} onClick={() => toggle('trace')}>
        <Activity /><span>Trace</span>
      </button>
      <button title="Configure model" aria-label="Configure model" className="outlined" aria-pressed={panel === 'config'} onClick={() => toggle('config')}>
        <SlidersHorizontal /><span>Configure</span>
      </button>
    </div>
  </header>
}
