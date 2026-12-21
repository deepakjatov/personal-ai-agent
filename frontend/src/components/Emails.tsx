import { useState } from 'react'
import { LoaderCircle, Mail, MailOpen, Sparkles } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { readEmail, summarizeEmail } from '../lib/api'
import type { EmailDetail, EmailSummary, Settings } from '../lib/types'
import { Modal } from './Ui'

function shortDate(value: string) {
  const parsed = Date.parse(value)
  if (Number.isNaN(parsed)) return value
  return new Date(parsed).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

export function EmailCard({ email, settings }: { email: EmailSummary; settings: Pick<Settings, 'provider' | 'endpoint' | 'model' | 'options'> }) {
  const [open, setOpen] = useState(false)
  const [detail, setDetail] = useState<EmailDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [summary, setSummary] = useState('')
  const [summarizing, setSummarizing] = useState(false)
  const [summaryError, setSummaryError] = useState('')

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

  async function summarize() {
    if (summarizing) return
    setSummarizing(true)
    setSummaryError('')
    try {
      const result = await summarizeEmail(email.id, settings)
      setSummary(result.summary)
    } catch (e) {
      setSummaryError((e as Error).message)
    } finally {
      setSummarizing(false)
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
      {summary && <div className="email-summary">
        <div className="email-summary-head"><Sparkles size={14} /> AI Summary</div>
        <div className="markdown"><Markdown remarkPlugins={[remarkGfm]}>{summary}</Markdown></div>
      </div>}
      {summaryError && <p className="danger" role="alert">{summaryError}</p>}
      {loading && <p className="waiting" role="status"><LoaderCircle className="turning" /> Loading email…</p>}
      {error && <p className="danger" role="alert">{error}</p>}
      {detail && <>
        <pre className="email-body">{detail.body || '(Empty message)'}</pre>
        {detail.truncated && <small className="muted">Message truncated to 8,000 characters.</small>}
      </>}
      <div className="form-actions">
        <button type="button" className="outlined" disabled={summarizing || !settings.model} onClick={summarize}>
          {summarizing ? <LoaderCircle className="turning" size={14} /> : <Sparkles size={14} />}
          {summary ? 'Re-summarize' : 'Summarize'}
        </button>
        <button type="button" className="primary" onClick={() => setOpen(false)}>Close</button>
      </div>
    </Modal>}
  </>
}
