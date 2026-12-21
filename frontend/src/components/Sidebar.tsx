import { PanelLeftClose, Plug, Search, SquarePen, MessageSquare, Ellipsis, BookOpen, History,
  Pencil, Trash2, X, ChevronsUpDown, Settings, Folder, Cloud, Cpu } from 'lucide-react'
import { AccountMenu } from './AccountMenu'
import { useState } from 'react'
import type { Connection } from '../hooks/useModels'
import type { Workspace } from '../hooks/useWorkspace'
import { PROVIDER_LABELS, type Conversation, type Dialog } from '../lib/types'
import { IconButton, Llama, Modal } from './Ui'

interface Props {
  ws: Workspace
  connection: Connection
  navigate: (id: string | null) => void
  modal: (dialog: Dialog) => void
  hide: () => void
  visible: boolean
}

export function Sidebar({ws, connection, navigate, modal, hide, visible}: Props) {
  const [editing, setEditing] = useState<Conversation>()
  const [title, setTitle] = useState('')
  const [confirm, setConfirm] = useState(false)
  function close() { setEditing(undefined); setConfirm(false) }
  const status = connection.error ? 'Offline' : connection.loading ? 'Connecting' : 'Connected'
  return <>
    {visible && <button className="overlay mobile-only" aria-label="Close menu" onClick={hide} />}
    <aside className={'sidebar' + (visible ? ' visible' : '')}>
      <div className="brand">
        <img src="/orbit.svg" alt="" width="33" />Orbit
        <IconButton className="desktop-only" icon={PanelLeftClose} label="Collapse sidebar" onClick={hide} />
        <IconButton className="mobile-only" icon={X} label="Close sidebar" onClick={hide} />
      </div>
      <button className="new-chat" onClick={() => navigate(null)}>
        <SquarePen />New chat <kbd>Ctrl ⇧ O</kbd>
      </button>
      <nav>
        <button onClick={() => modal('search')}><Search />Search chats<kbd>Ctrl K</kbd></button>
        <button onClick={() => modal('files')}><Folder />Orbit Storage</button>
        <button onClick={() => modal('prompts')}><BookOpen />Prompt library</button>
        <button onClick={() => modal('history')}><History />Run history</button>
      </nav>
      <div className="recents">
        <h3>Recent chats</h3>
        <div className="scroll-list">
          {!ws.chats.length && <p className="empty-note">No chats yet</p>}
          {ws.chats.map(c => <div key={c.id} className={'recent' + (c.id === ws.current?.id ? ' active' : '')}>
            <button onClick={() => navigate(c.id)} title={c.title}>
              <MessageSquare /><span>{c.title}</span>
            </button>
            <IconButton icon={Ellipsis} label="Chat options" onClick={() => {setEditing(c); setTitle(c.title)}} />
          </div>)}
        </div>
      </div>
      <button className="nav-btn" onClick={() => modal('providers')}><Cpu />Model providers</button>
      <button className="nav-btn" onClick={() => modal('integrations')}><Plug />Integrations</button>
      <button className="nav-btn" onClick={() => modal('settings')}><Settings />Settings</button>
      <button className="server" onClick={() => modal('providers')} title="Manage model providers">
        <span className="server-logo">{ws.settings.provider === 'ollama' ? <Llama /> : <Cloud size={18} />}</span>
        <span>{PROVIDER_LABELS[ws.settings.provider]}<small><i className={'dot ' + status.toLowerCase()} />{status}</small></span>
        <ChevronsUpDown />
      </button>
      <AccountMenu ws={ws} />
    </aside>
    {editing && <Modal title={confirm ? 'Delete chat?' : 'Chat options'} close={close}>
      {confirm ? <><p>Remove “{editing.title}” and its run history from this workspace?</p>
        <div className="form-actions">
          <button className="outlined" onClick={close}>Cancel</button>
          <button className="primary" onClick={() => {ws.remove(editing.id); close()}}><Trash2 />Delete chat</button>
        </div></> : <form onSubmit={e => { e.preventDefault(); ws.rename(editing.id, title); close() }}>
          <label>Chat title<input value={title} maxLength={100} onChange={e => setTitle(e.target.value)} /></label>
          <div className="form-actions">
            <button className="danger" type="button" onClick={() => setConfirm(true)} disabled={editing.id === ws.busyId}><Trash2 />Delete</button>
            <button className="primary" disabled={!title.trim() || editing.id === ws.busyId}><Pencil />Rename</button>
          </div>
        </form>}
    </Modal>}
  </>
}
