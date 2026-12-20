import { useEffect, useState } from 'react'
import { Award, CalendarDays, CheckCheck, ClipboardCheck, FileCheck, Inbox, Mail, MailMinus, Star } from 'lucide-react'
import { readEmail } from '../../lib/api'
import * as api from './api'

const icons = {
  applied: FileCheck, shortlist: Star, assessment: ClipboardCheck,
  interview: CalendarDays, offer: Award, rejected: MailMinus,
}

function Message({id}: {id: string}) {
  const [body, setBody] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    readEmail(id).then(email => {
      if (active) setBody((email.body || '(Empty message)') + (email.truncated ? '…' : ''))
    }).catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [id])
  if (error) return <p role="alert" className="danger">{error}</p>
  return <pre className="alert-message">{body || 'Loading message…'}</pre>
}

interface Props {
  applications: boolean
  prefs: api.Preferences
  onSettings: () => void
  onCount: (count: number) => void
  revision: number
}

export function AlertList({applications, prefs, onSettings, onCount, revision}: Props) {
  const [items, setItems] = useState<api.Alert[]>([])
  const [more, setMore] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [opened, setOpened] = useState<string>()

  useEffect(() => {
    let active = true
    setError('')
    Promise.all([api.history(applications), api.unread()]).then(([page, result]) => {
      if (!active) return
      setItems(page.items)
      setMore(page.next)
      onCount(result.unread)
    }).catch(err => { if (active) setError(err.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [applications, revision, onCount])

  async function loadMore() {
    if (!more || loading) return
    setLoading(true)
    setError('')
    try {
      const page = await api.history(applications, more)
      setItems(prev => [...prev, ...page.items])
      setMore(page.next)
    } catch (err) { setError((err as Error).message) }
    finally { setLoading(false) }
  }

  async function markRead(id: string | null) {
    setError('')
    try {
      const result = await api.read(id)
      onCount(result.unread)
      setItems(prev => prev.map(item => id === null || item.id === id ? {...item, read:true} : item))
    } catch (err) { setError((err as Error).message) }
  }

  return <>
    <div className="row alert-summary">
      {applications ? <small>Latest stage per Gmail thread</small> :
        <small className={prefs.monitoring && !prefs.failed ? 'mint' : ''}>
          {prefs.failed ? 'Gmail check failed' : !prefs.monitoring ? 'Monitoring off' :
            prefs.checked_at ? 'Checked ' + new Date(prefs.checked_at).toLocaleString(undefined,
              {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'}) : 'Waiting for first check'}
        </small>}
      {!applications && items.some(item => !item.read) &&
        <button className="compact" onClick={() => void markRead(null)}><CheckCheck />Mark all read</button>}
    </div>
    {error && <p role="alert" className="danger">{error}</p>}
    {!items.length && !loading && !error && <section className="alerts-empty">
      <div className="alert-emblem">{applications ? <FileCheck /> : <Inbox />}</div>
      <h2>{prefs.monitoring ? applications ? 'No applications yet' : 'You’re all caught up' : 'Track your job applications'}</h2>
      <p>{prefs.monitoring ? 'New application updates will appear here when Orbit finds a match in Gmail.' :
        'Get updates on shortlists, assessments, interviews and offers from your Gmail inbox.'}</p>
      <button className={prefs.monitoring ? 'outlined' : 'primary'} onClick={onSettings}>
        {prefs.monitoring ? 'Manage alerts' : 'Set up alerts'}
      </button>
    </section>}
    {items.map(item => {
      const Icon = icons[item.category]
      const expanded = opened === item.id
      return <article className={'alert-entry ' + item.category} key={item.id}>
        <button aria-expanded={expanded} onClick={() => {
          setOpened(expanded ? undefined : item.id)
          if (!item.read) void markRead(item.id)
        }}>
          <span className="alert-icon"><Icon /></span>
          <span className="alert-copy">
            <strong>{item.title}{!item.read && <i aria-label="Unread" />}</strong>
            <span>{item.subject}</span>
            <small>{item.sender}</small>
          </span>
          <time dateTime={item.received_at} title={new Date(item.received_at).toLocaleString()}>
            {new Date(item.received_at).toLocaleDateString(undefined, {month:'short', day:'numeric'})}
          </time>
        </button>
        {expanded && <div className="alert-detail">
          <small><Mail /> {item.sender} · {new Date(item.received_at).toLocaleString()}</small>
          {prefs.gmail ? <Message id={item.message_id} /> : <p>Reconnect Gmail to open this message.</p>}
        </div>}
      </article>
    })}
    {loading ? <p role="status">Loading updates…</p> :
      more && <button className="outlined wide" onClick={() => void loadMore()}>Load more</button>}
  </>
}
