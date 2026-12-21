import {
  Bell,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Folder,
  MessageSquare,
  Plug,
  Settings,
  Wrench,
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
  collapsed: boolean
  toggleCollapse: () => void
  visible: boolean
}

export function Sidebar({ ws, activePage, unread, selectPage, hide, collapsed, toggleCollapse, visible }: Props) {
  return <>
    {visible && <button className="overlay mobile-only" aria-label="Close menu" onClick={hide} />}
    <aside className={'sidebar' + (visible ? ' visible' : '')}>
      <button
        type="button"
        className="sidebar-edge-toggle desktop-only"
        title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        onClick={toggleCollapse}
      >
        {collapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
      </button>
      <div className="brand">
        {collapsed ? (
          <button type="button" className="brand-expand desktop-only" title="Expand sidebar" aria-label="Expand sidebar" onClick={toggleCollapse}>
            <img src="/orbit.svg" alt="Orbit" width="33" />
          </button>
        ) : <>
          <img src="/orbit.svg" alt="" width="33" /><span>Orbit</span>
        </>}
        <IconButton className="mobile-only" icon={X} label="Close sidebar" onClick={hide} />
      </div>

      <nav className="modules-nav" aria-label="Main modules">
        <span className="nav-section">Workspace</span>
        <button title="Chat" aria-label="Chat" className={activePage === 'chat' ? 'active' : ''} aria-current={activePage === 'chat' ? 'page' : undefined} onClick={() => selectPage('chat')}>
          <MessageSquare /><span>Chat</span>
        </button>
        <button title="Orbit Storage" aria-label="Orbit Storage" className={activePage === 'files' ? 'active' : ''} aria-current={activePage === 'files' ? 'page' : undefined} onClick={() => selectPage('files')}>
          <Folder /><span>Orbit Storage</span>
        </button>
        <button title={unread > 0 ? `Alerts (${unread} unread)` : 'Alerts'} aria-label={unread > 0 ? `Alerts, ${unread} unread` : 'Alerts'} className={activePage === 'alerts' ? 'active' : ''} aria-current={activePage === 'alerts' ? 'page' : undefined} onClick={() => selectPage('alerts')}>
          <Bell /><span>Alerts</span>{unread > 0 && <span className="nav-badge">{unread > 99 ? '99+' : unread}</span>}
        </button>

        <span className="nav-section">Platform</span>
        <button title="Model providers" aria-label="Model providers" className={activePage === 'providers' ? 'active' : ''} aria-current={activePage === 'providers' ? 'page' : undefined} onClick={() => selectPage('providers')}>
          <Cpu /><span>Model providers</span>
        </button>
        <button title="Tools" aria-label="Tools" className={activePage === 'tools' ? 'active' : ''} aria-current={activePage === 'tools' ? 'page' : undefined} onClick={() => selectPage('tools')}>
          <Wrench /><span>Tools</span>
        </button>
        <button title="Integrations" aria-label="Integrations" className={activePage === 'integrations' ? 'active' : ''} aria-current={activePage === 'integrations' ? 'page' : undefined} onClick={() => selectPage('integrations')}>
          <Plug /><span>Integrations</span>
        </button>
      </nav>

      <div className="sidebar-footer">
        <button title="Settings" aria-label="Settings" className={'nav-btn' + (activePage === 'settings' ? ' active' : '')} aria-current={activePage === 'settings' ? 'page' : undefined} onClick={() => selectPage('settings')}>
          <Settings /><span>Settings</span>
        </button>
        <AccountMenu ws={ws} />
      </div>
    </aside>
  </>
}
