import {
  Bell,
  Cpu,
  Folder,
  MessageSquare,
  PanelLeftClose,
  Plug,
  Settings,
  X,
} from 'lucide-react'
import { AccountMenu } from './AccountMenu'
import type { Workspace } from '../hooks/useWorkspace'
import type { Page } from '../lib/types'
import { IconButton } from './Ui'

interface Props {
  ws: Workspace
  activePage: Page
  unread: number
  selectPage: (page: Page) => void
  hide: () => void
  visible: boolean
}

export function Sidebar({ ws, activePage, unread, selectPage, hide, visible }: Props) {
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
        <button className={activePage === 'chat' ? 'active' : ''} aria-current={activePage === 'chat' ? 'page' : undefined} onClick={() => selectPage('chat')}>
          <MessageSquare />Chat
        </button>
        <button className={activePage === 'files' ? 'active' : ''} aria-current={activePage === 'files' ? 'page' : undefined} onClick={() => selectPage('files')}>
          <Folder />Orbit Storage
        </button>
        <button className={activePage === 'alerts' ? 'active' : ''} aria-current={activePage === 'alerts' ? 'page' : undefined} onClick={() => selectPage('alerts')}>
          <Bell />Alerts{unread > 0 && <span className="nav-badge">{unread > 99 ? '99+' : unread}</span>}
        </button>

        <span className="nav-section">Platform</span>
        <button className={activePage === 'providers' ? 'active' : ''} aria-current={activePage === 'providers' ? 'page' : undefined} onClick={() => selectPage('providers')}>
          <Cpu />Model providers
        </button>
        <button className={activePage === 'integrations' ? 'active' : ''} aria-current={activePage === 'integrations' ? 'page' : undefined} onClick={() => selectPage('integrations')}>
          <Plug />Integrations
        </button>
      </nav>

      <div className="sidebar-footer">
        <button className={'nav-btn' + (activePage === 'settings' ? ' active' : '')} aria-current={activePage === 'settings' ? 'page' : undefined} onClick={() => selectPage('settings')}>
          <Settings />Settings
        </button>
        <AccountMenu ws={ws} />
      </div>
    </aside>
  </>
}
