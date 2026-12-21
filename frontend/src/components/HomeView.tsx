import { useEffect, useState, type ReactNode } from 'react'
import {
  ArrowUpRight,
  Bell,
  Cpu,
  Folder,
  MessageSquare,
  Plug,
  Sparkles,
} from 'lucide-react'
import type { Connection } from '../hooks/useModels'
import type { Workspace } from '../hooks/useWorkspace'
import { listMcpServers, status as integrationStatus, type IntegrationStatus } from '../lib/integrations'
import { prompts } from '../lib/prompts'
import { PROVIDER_LABELS, type Dialog } from '../lib/types'
import { Orb } from './Orb'

interface Props {
  ws: Workspace
  connection: Connection
  model: string
  unread: number
  composer: ReactNode
  compose: (text: string) => void
  openChat: (id: string) => void
  openDialog: (dialog: Dialog) => void
}

function relativeTime(timestamp?: number): string {
  if (!timestamp) return ''
  const diff = Math.max(0, Date.now() - timestamp)
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  return days === 1 ? 'Yesterday' : `${days}d ago`
}

function firstName(name: string): string {
  const token = name.trim().split(/\s+/)[0]
  if (!token) return ''
  return token.charAt(0).toUpperCase() + token.slice(1).toLowerCase()
}

export function HomeView({ ws, connection, model, unread, composer, compose, openChat, openDialog }: Props) {
  const { settings, chats, account } = ws
  const [gmail, setGmail] = useState<IntegrationStatus | null>(null)
  const [drive, setDrive] = useState<IntegrationStatus | null>(null)
  const [mcpCount, setMcpCount] = useState<number | null>(null)

  useEffect(() => {
    let active = true
    integrationStatus('email').then(s => { if (active) setGmail(s) }).catch(() => undefined)
    integrationStatus('drive').then(s => { if (active) setDrive(s) }).catch(() => undefined)
    listMcpServers().then(res => { if (active) setMcpCount(res.servers.length) }).catch(() => undefined)
    return () => { active = false }
  }, [])

  const providerLabel = PROVIDER_LABELS[settings.provider]
  const connStatus = connection.error ? 'offline' : connection.loading ? 'connecting' : 'online'
  const connText = connection.error ? 'Offline' : connection.loading ? 'Connecting…' : 'Ready'

  const connectedCount =
    (gmail?.connected ? 1 : 0) +
    (drive?.connected ? 1 : 0) +
    (mcpCount ? 1 : 0)
  const connectedSummary = [
    gmail?.connected ? 'Gmail' : null,
    drive?.connected ? 'Drive' : null,
    mcpCount ? `${mcpCount} MCP` : null,
  ].filter(Boolean).join(' · ')

  const toolFlags = [
    { key: 'storage', label: 'Orbit Storage', enabled: settings.fileTools },
    { key: 'gmail', label: 'Gmail', enabled: settings.emailTools && !!gmail?.connected },
    { key: 'drive', label: 'Drive', enabled: settings.driveTools && !!drive?.connected },
    { key: 'mcp', label: 'MCP', enabled: settings.mcpTools && !!mcpCount },
  ]
  const enabledTools = toolFlags.filter(t => t.enabled).length
  const recentChats = chats.slice(0, 4)
  const name = firstName(account.user.name)

  return <div className="home">
    <div className="home-inner">
      <section className="home-hero">
        <Orb animate={settings.animate} light={settings.theme === 'light'} />
        <div className="home-status-pill">
          <i className={'dot ' + connStatus} />
          <span>{providerLabel}{model ? ` · ${model}` : ''}</span>
          <span className="pill-sep">·</span>
          <span>{connText}</span>
        </div>
        <h1>{name ? `Welcome back, ${name}` : 'How can I help today?'}</h1>
        <p className="home-subtitle">Your private AI workspace for reasoning, files, email, and agent tools.</p>
        <div className="home-composer">{composer}</div>
        <div className="home-tool-strip" aria-label="Agent tool status">
          {toolFlags.map(tool => (
            <button
              key={tool.key}
              type="button"
              className={'tool-chip' + (tool.enabled ? ' on' : '')}
              onClick={() => openDialog(tool.key === 'storage' ? 'files' : 'integrations')}
            >
              <i />{tool.label}
            </button>
          ))}
        </div>
      </section>

      <section className="home-stats" aria-label="Workspace overview">
        <button type="button" className="stat-card" onClick={() => openDialog('providers')}>
          <div className="stat-head">
            <Cpu size={16} className="peach" />
            <span>Model provider</span>
            <ArrowUpRight size={14} className="stat-arrow" />
          </div>
          <strong>{providerLabel}</strong>
          <small>{model || connText}</small>
        </button>

        <button type="button" className="stat-card" onClick={() => openDialog('integrations')}>
          <div className="stat-head">
            <Plug size={16} className="mint" />
            <span>Integrations</span>
            <ArrowUpRight size={14} className="stat-arrow" />
          </div>
          <strong>{connectedCount} connected</strong>
          <small>{connectedSummary || 'Connect Gmail, Drive or MCP'}</small>
        </button>

        <button type="button" className="stat-card" onClick={() => openDialog('alerts')}>
          <div className="stat-head">
            <Bell size={16} className="sky" />
            <span>Alerts</span>
            <ArrowUpRight size={14} className="stat-arrow" />
          </div>
          <strong>{unread > 0 ? `${unread} unread` : 'All caught up'}</strong>
          <small>{unread > 0 ? 'Review new email alerts' : 'No unread inbox alerts'}</small>
        </button>

        <button type="button" className="stat-card" onClick={() => openDialog('files')}>
          <div className="stat-head">
            <Folder size={16} className="lilac" />
            <span>Workspace</span>
            <ArrowUpRight size={14} className="stat-arrow" />
          </div>
          <strong>{enabledTools}/{toolFlags.length} tools active</strong>
          <small>{account.organization.name}</small>
        </button>
      </section>

      <section className="home-grid">
        <div className="home-card">
          <div className="home-card-head">
            <h2><Sparkles size={15} className="peach" /> Quick starters</h2>
            <button type="button" className="quiet compact" onClick={() => openDialog('prompts')}>All prompts</button>
          </div>
          <div className="starter-grid">
            {prompts.slice(0, 4).map(p => (
              <button type="button" key={p.title} className="starter-card" onClick={() => compose(p.text)}>
                <p.icon size={17} className={p.color} />
                <div>
                  <strong>{p.title}</strong>
                  <small>{p.text.trim().slice(0, 56)}{p.text.trim().length > 56 ? '…' : ''}</small>
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="home-card">
          <div className="home-card-head">
            <h2><MessageSquare size={15} className="sky" /> Recent chats</h2>
            {chats.length > 0 && (
              <button type="button" className="quiet compact" onClick={() => openDialog('search')}>Search</button>
            )}
          </div>
          {recentChats.length > 0 ? (
            <div className="home-recents">
              {recentChats.map(chat => {
                const last = chat.turns.at(-1)
                return (
                  <button type="button" key={chat.id} className="home-recent-row" onClick={() => openChat(chat.id)}>
                    <MessageSquare size={15} className="muted" />
                    <div className="home-recent-copy">
                      <strong>{chat.title}</strong>
                      <small>{last?.model || providerLabel} · {chat.turns.length} {chat.turns.length === 1 ? 'turn' : 'turns'}</small>
                    </div>
                    <span className="home-recent-time">{relativeTime(last?.started)}</span>
                  </button>
                )
              })}
            </div>
          ) : (
            <div className="home-empty">
              <p>No conversations yet.</p>
              <small>Ask a question above or pick a starter on the left to begin.</small>
            </div>
          )}
        </div>
      </section>
    </div>
  </div>
}
