import { useState } from 'react'
import { LoaderCircle, Mail, MailOpen } from 'lucide-react'
import { readEmail } from '../lib/api'
import type { EmailDetail, EmailSummary } from '../lib/types'
import { Modal } from './Ui'

function shortDate(value: string) {
  const parsed = Date.parse(value)
  if (Number.isNaN(parsed)) return value
  return new Date(parsed).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

export function EmailCard({ email }: { email: EmailSummary }) {
  const [open, setOpen] = useState(false)
  const [detail, setDetail] = useState<EmailDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function view() {
    setOpen(true)
    if (detail || loading) return
    setLoading(true)
    setError('')
    try {
      setDetail(await readEmail(email.id))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  return <>
    <button type="button" className="file-card email-card" onClick={view}>
      <div className={'file-icon ' + (email.unread ? 'peach' : 'muted')}>
        {email.unread ? <Mail size={18} /> : <MailOpen size={18} />}
      </div>
      <div className="file-info">
        <strong>{email.subject}</strong>
        <small>{email.sender} · {shortDate(email.date)}</small>
        {email.snippet && <small className="email-snippet">{email.snippet}</small>}
      </div>
    </button>
    {open && <Modal title={email.subject} close={() => setOpen(false)}>
      <dl className="email-meta">
        <dt>From</dt><dd>{detail?.sender ?? email.sender}</dd>
        {detail?.to && <><dt>To</dt><dd>{detail.to}</dd></>}
        <dt>Date</dt><dd>{detail?.date ?? email.date}</dd>
      </dl>
      {loading && <p className="waiting" role="status"><LoaderCircle className="turning" /> Loading email…</p>}
      {error && <p className="danger" role="alert">{error}</p>}
      {detail && <>
        <pre className="email-body">{detail.body || '(Empty message)'}</pre>
        {detail.truncated && <small className="muted">Message truncated to 8,000 characters.</small>}
      </>}
      <div className="form-actions">
        <button type="button" className="primary" onClick={() => setOpen(false)}>Close</button>
      </div>
    </Modal>}
  </>
}
