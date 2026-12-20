import { useEffect, useState } from 'react'
import { ChevronDown, LogOut, UserRound } from 'lucide-react'
import type { Workspace } from '../hooks/useWorkspace'
import { changeSession, json } from '../lib/session'
import { CopyButton, Modal } from './Ui'

interface Member { id: string; name: string; role: string }
const path = 'organizations/members'

function Sharing() {
  const [members, setMembers] = useState<Member[]>()
  const [target, setTarget] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const refresh = async () => setMembers(await json<Member[]>(path))
  useEffect(() => { refresh().catch(e => setError(e.message)) }, [])

  async function update(member?: Member) {
    if (member && !window.confirm('Remove ' + member.name + ' from this workspace? They will lose file access and their Gmail connection here.')) return
    setError('')
    setBusy(true)
    try {
      if (member) await json(path + '/' + member.id, {method:'DELETE'})
      else {
        await json(path, {
          method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({user_id:target.trim()}),
        })
        setTarget('')
      }
      await refresh()
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <details className="sharing">
    <summary>Manage workspace access{members && ' (' + members.length + ')'}</summary>
    <p>Members can view, download and upload all workspace files. Your chats, settings and Gmail stay private.</p>
    <form onSubmit={e => {e.preventDefault(); void update()}}>
      <label>Member’s Orbit account ID
        <input value={target} onChange={e => setTarget(e.target.value)} required autoComplete="off"
          placeholder="Paste an account ID" pattern="[a-fA-F0-9]{8}(-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}" />
      </label>
      <button className="outlined compact" disabled={busy || !target.trim()}>Add member</button>
    </form>
    {members?.map(member => <div className="row" key={member.id}>
      <span>{member.name}<small>{member.role} · {member.id.slice(0,8)}</small></span>
      <button className="danger" disabled={busy} onClick={() => void update(member)}>Remove</button>
    </div>)}
    {error && <p className="danger" role="alert">{error}</p>}
  </details>
}

export function AccountMenu({ws}: {ws: Workspace}) {
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  const {user, organization, memberships} = ws.account
  async function action(path: string) {
    try {
      if (ws.busyId) ws.stop()
      const saved = await ws.flush()
      if (!saved && !window.confirm('Some changes could not be saved. Leave this workspace anyway?')) return
      await changeSession(path)
    } catch (e) { setError((e as Error).message) }
  }
  return <>
    <button className="account-btn" onClick={() => setOpen(true)} aria-label="Account and workspace">
      <span className="initial">{user.name[0]?.toUpperCase() || <UserRound />}</span>
      <span>{user.name}<small>{organization.name} · {organization.plan}</small></span><ChevronDown />
    </button>
    {open && <Modal title="Your account" close={() => setOpen(false)}>
      <div className="account-details"><strong>{user.name}</strong><small>{user.email}</small></div>
      <div className="row account-details"><small>Account ID · {user.id}</small><CopyButton text={user.id} /></div>
      <hr />
      <h3>Workspaces</h3>
      <div className="choice-list">
        {memberships.map(item => <button key={item.id} disabled={item.id === organization.id || !!ws.busyId}
          onClick={() => void action('organizations/' + item.id + '/switch')}>
          <span>{item.name}<small>{item.role}{item.id === organization.id && ' · Current workspace'}</small></span>
        </button>)}
      </div>
      {organization.role === 'owner' && <Sharing />}
      {error && <p className="danger">{error}</p>}
      <div className="form-actions"><button className="outlined" onClick={() => void action('auth/logout')}><LogOut />Sign out</button></div>
    </Modal>}
  </>
}
