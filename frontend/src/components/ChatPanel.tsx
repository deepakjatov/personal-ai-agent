import {
  BookOpen,
  Ellipsis,
  History,
  MessageSquare,
  PanelLeftClose,
  Pencil,
  Search,
  SquarePen,
  Trash2,
  X,
} from 'lucide-react'
import { useState } from 'react'
import type { Workspace } from '../hooks/useWorkspace'
import type { Conversation, Dialog } from '../lib/types'
import { IconButton, Modal } from './Ui'

interface Props {
  ws: Workspace
  open: boolean
  closePanel: () => void
  navigate: (id: string | null) => void
  modal: (dialog: Dialog) => void
}

export function ChatPanel({ ws, open, closePanel, navigate, modal }: Props) {
  const [editing, setEditing] = useState<Conversation>()
  const [title, setTitle] = useState('')
  const [confirm, setConfirm] = useState(false)
  function closeModal() { setEditing(undefined); setConfirm(false) }

  if (!open) return null

  return <>
    <button className="overlay chat-panel-overlay" aria-label="Close chat panel" onClick={closePanel} />
    <section className="chat-panel" aria-label="Chat workspace">
      <div className="chat-panel-head">
        <strong>Chat</strong>
        <IconButton className="desktop-only" icon={PanelLeftClose} label="Hide chat panel" onClick={closePanel} />
        <IconButton className="mobile-only" icon={X} label="Close chat panel" onClick={closePanel} />
      </div>

      <button className="new-chat" onClick={() => navigate(null)}>
        <SquarePen />New chat <kbd>Ctrl ⇧ O</kbd>
      </button>

      <div className="chat-panel-tools">
        <button onClick={() => modal('search')}><Search />Search chats<kbd>Ctrl K</kbd></button>
        <button onClick={() => modal('prompts')}><BookOpen />Prompt library</button>
        <button onClick={() => modal('history')}><History />Run history</button>
      </div>

      <div className="recents">
        <h3>Recent chats</h3>
        <div className="scroll-list">
          {!ws.chats.length && <p className="empty-note">No chats yet</p>}
          {ws.chats.map(c => <div key={c.id} className={'recent' + (c.id === ws.current?.id ? ' active' : '')}>
            <button onClick={() => navigate(c.id)} title={c.title}>
              <MessageSquare /><span>{c.title}</span>
            </button>
            <IconButton icon={Ellipsis} label="Chat options" onClick={() => { setEditing(c); setTitle(c.title) }} />
          </div>)}
        </div>
      </div>
    </section>

    {editing && <Modal title={confirm ? 'Delete chat?' : 'Chat options'} close={closeModal}>
      {confirm ? <><p>Remove “{editing.title}” and its run history from this workspace?</p>
        <div className="form-actions">
          <button className="outlined" onClick={closeModal}>Cancel</button>
          <button className="primary" onClick={() => { ws.remove(editing.id); closeModal() }}><Trash2 />Delete chat</button>
        </div></> : <form onSubmit={e => { e.preventDefault(); ws.rename(editing.id, title); closeModal() }}>
          <label>Chat title<input value={title} maxLength={100} onChange={e => setTitle(e.target.value)} /></label>
          <div className="form-actions">
            <button className="danger" type="button" onClick={() => setConfirm(true)} disabled={editing.id === ws.busyId}><Trash2 />Delete</button>
            <button className="primary" disabled={!title.trim() || editing.id === ws.busyId}><Pencil />Rename</button>
          </div>
        </form>}
    </Modal>}
  </>
}
