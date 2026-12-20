import { useState } from 'react'
import { Check, LoaderCircle, Mail, Send, ShieldCheck, Trash2 } from 'lucide-react'
import { connectEmail, saveEmailDraft, sendEmail } from '../lib/api'
import type { EmailDraft } from '../lib/types'

interface Props {
  draft: EmailDraft
  onChange: (next: EmailDraft) => void
}

export function EmailDraftCard({ draft, onChange }: Props) {
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState<'draft' | 'send' | 'auth' | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const locked = draft.status === 'sent' || draft.status === 'discarded' || busy !== null
  const needsAuth = /send\/draft permission|not granted|not connected/i.test(error)

  const updateField = (patch: Partial<EmailDraft>) => {
    setError('')
    setNotice('')
    setConfirming(false)
    onChange({ ...draft, ...patch })
  }

  async function authorize() {
    setBusy('auth')
    setError('')
    setNotice('')
    try {
      const next = await connectEmail()
      if (next.can_send) {
        setNotice('Send access granted. You can now save or send this email.')
      } else {
        setError('Gmail reconnected, but compose/send permission was not granted. Approve all requested Gmail boxes.')
      }
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  async function save() {
    setBusy('draft')
    setError('')
    try {
      const result = await saveEmailDraft({ to: draft.to, subject: draft.subject, body: draft.body })
      onChange({ ...draft, status: 'drafted', draftId: result.id })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  async function send() {
    setBusy('send')
    setError('')
    try {
      const result = await sendEmail({
        to: draft.to,
        subject: draft.subject,
        body: draft.body,
        draft_id: draft.draftId,
      })
      setConfirming(false)
      onChange({ ...draft, status: 'sent', messageId: result.id })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  const badge = draft.status === 'sent'
    ? 'Sent'
    : draft.status === 'drafted'
      ? 'Saved to Gmail Drafts'
      : draft.status === 'discarded'
        ? 'Discarded'
        : 'Draft · Review before sending'

  return <div className="draft-card" role="region" aria-label="Email draft">
    <div className="draft-head">
      <Mail size={16} />
      <strong>Email draft</strong>
      <span className={'draft-badge ' + draft.status}>{badge}</span>
    </div>
    <label>To
      <input type="text" disabled={locked} value={draft.to} placeholder="recipient@example.com"
        onChange={e => updateField({ to: e.target.value })} />
    </label>
    <label>Subject
      <input type="text" disabled={locked} value={draft.subject} placeholder="Email subject"
        onChange={e => updateField({ subject: e.target.value })} />
    </label>
    <label>Message
      <textarea rows={5} disabled={locked} value={draft.body} placeholder="Write your message…"
        onChange={e => updateField({ body: e.target.value })} />
    </label>
    {error && <div className="draft-error-row">
      <p role="alert" className="danger draft-error">{error}</p>
      {needsAuth && <button type="button" className="outlined compact" disabled={busy !== null} onClick={authorize}>
        {busy === 'auth' ? <LoaderCircle className="turning" size={14} /> : <ShieldCheck size={14} />}
        Grant send access
      </button>}
    </div>}
    {notice && <p role="status" className="mint draft-note"><Check size={14} /> {notice}</p>}
    {draft.status === 'sent' && <p className="mint draft-note"><Check size={14} /> Sent to {draft.to}.</p>}
    {draft.status === 'discarded' && <p className="muted draft-note">This draft was discarded.</p>}
    {draft.status !== 'sent' && draft.status !== 'discarded' && (
      confirming ? <div className="draft-confirm" role="alertdialog" aria-label="Confirm sending email">
        <span>Send this email to <b>{draft.to || 'recipient'}</b> now?</span>
        <div className="draft-actions">
          <button type="button" className="quiet compact" disabled={busy !== null} onClick={() => setConfirming(false)}>Cancel</button>
          <button type="button" className="primary compact" disabled={busy !== null} onClick={send}>
            {busy === 'send' ? <LoaderCircle className="turning" size={14} /> : <Send size={14} />}
            Confirm & Send
          </button>
        </div>
      </div> : <div className="draft-actions">
        <button type="button" className="outlined compact" disabled={locked} onClick={save}>
          {busy === 'draft' && <LoaderCircle className="turning" size={14} />}
          {draft.status === 'drafted' ? 'Save Copy' : 'Save Draft'}
        </button>
        <button type="button" className="primary compact" disabled={locked} onClick={() => { setError(''); setConfirming(true) }}>
          <Send size={14} /> Send Email
        </button>
        <button type="button" className="quiet compact" disabled={locked} onClick={() => updateField({ status: 'discarded' })}>
          <Trash2 size={14} /> Discard
        </button>
      </div>
    )}
  </div>
}
