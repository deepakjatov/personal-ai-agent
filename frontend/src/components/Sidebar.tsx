import {
  Bell,
  ChevronsUpDown,
  Cloud,
  Cpu,
  Folder,
  MessageSquare,
  PanelLeftClose,
  Plug,
  Settings,
  X,
} from 'lucide-react'
import { AccountMenu } from './AccountMenu'
import type { Connection } from '../hooks/useModels'
import type { Workspace } from '../hooks/useWorkspace'
import { PROVIDER_LABELS, type Dialog } from '../lib/types'
import { IconButton, Llama } from './Ui'

interface Props {
  ws: Workspace
  connection: Connection
  activeDialog: Dialog
  unread: number
  openChat: () => void
  modal: (dialog: Dialog) => void
  hide: () => void
  visible: boolean
}

export function Sidebar({ ws, connection, activeDialog, unread, openChat, modal, hide, visible }: Props) {
  const status = connection.error ? 'Offline' : connection.loading ? 'Connecting' : 'Connected'
  const chatActive = !activeDialog

  return <>
    {visible && <button className="overlay mobile-only" aria-label="Close menu" onClick={hide} />}
    <aside className={'sidebar' + (visible ? ' visible' : '')}>
      <div className="brand">
        <img src="/orbit.svg" alt="" width="33" />Orbit
        <IconButton className="desktop-only" icon={PanelLeftClose} label="Collapse sidebar" onClick={hide} />
        <IconButton className="mobile-only" icon={X} label="Close sidebar" onClick={hide} />
      </div>

      <nav className="modules-nav" aria-label="Main modules">
        <span className="nav-section">Workspace</span>
        <button className={chatActive ? 'active' : ''} aria-current={chatActive ? 'page' : undefined} onClick={openChat}>
          <MessageSquare />Chat
        </button>
        <button className={activeDialog === 'files' ? 'active' : ''} onClick={() => modal('files')}>
          <Folder />Orbit Storage
        </button>
        <button className={activeDialog === 'alerts' ? 'active' : ''} onClick={() => modal('alerts')}>
          <Bell />Alerts{unread > 0 && <span className="nav-badge">{unread > 99 ? '99+' : unread}</span>}
        </button>

        <span className="nav-section">Platform</span>
        <button className={activeDialog === 'providers' ? 'active' : ''} onClick={() => modal('providers')}>
          <Cpu />Model providers
        </button>
        <button className={activeDialog === 'integrations' ? 'active' : ''} onClick={() => modal('integrations')}>
          <Plug />Integrations
        </button>
      </nav>

      <div className="sidebar-footer">
        <button className={'nav-btn' + (activeDialog === 'settings' ? ' active' : '')} onClick={() => modal('settings')}>
          <Settings />Settings
        </button>
        <button className="server" onClick={() => modal('providers')} title="Manage model providers">
          <span className="server-logo">{ws.settings.provider === 'ollama' ? <Llama /> : <Cloud size={18} />}</span>
          <span>{PROVIDER_LABELS[ws.settings.provider]}<small><i className={'dot ' + status.toLowerCase()} />{status}</small></span>
          <ChevronsUpDown />
        </button>
        <AccountMenu ws={ws} />
      </div>
    </aside>
  </>
}
