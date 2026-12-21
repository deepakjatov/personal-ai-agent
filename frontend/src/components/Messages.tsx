import { useLayoutEffect, useRef } from 'react'
import { Activity, FileText, RotateCw } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { duration, running } from '../lib/chat'
import type { EmailDraft, Settings, Turn } from '../lib/types'
import { CopyButton, IconButton } from './Ui'
import { FileCard } from './Files'
import { DriveFileCard } from './DriveFiles'
import { EmailCard } from './Emails'
import { EmailDraftCard } from './EmailDraftCard'

interface Props {
  turns: Turn[]
  settings: Pick<Settings, 'provider' | 'endpoint' | 'model' | 'options'>
  updateDraft: (turnId: string, draft: EmailDraft) => void
  retry: (turn: Turn) => void
  canRetry: boolean
  trace: (id: string) => void
}

export function Messages({turns, settings, updateDraft, retry, canRetry, trace}: Props) {
  const scroll = useRef<HTMLDivElement>(null)
  const follow = useRef(true)
  const lastId = turns.at(-1)?.id
  useLayoutEffect(() => { follow.current = true }, [lastId])
  useLayoutEffect(() => {
    const el = scroll.current!
    if (follow.current) el.scrollTop = el.scrollHeight
  }, [turns])
  return <div className="messages" ref={scroll} onScroll={e => {
    const el = e.currentTarget
    follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80
  }}>
    <div className="measure">
      {turns.filter(t => !t.superseded).map(t => <article key={t.id}>
        <div className="question">
          {t.file && <div className="attachment"><FileText />{t.file.name}</div>}
          {t.question}
        </div>
        <div className="answer">
          <div className="author"><img src="/orbit.svg" alt="" />Orbit<span>{t.search?.direct ? 'Orbit Storage' : t.driveSearch?.direct && t.driveSearch.mode !== 'read' ? 'Google Drive' : t.emailSearch?.direct && t.emailSearch.mode !== 'summarize' ? 'Gmail' : t.emailDraft ? 'Draft' : t.model}</span></div>
          <div className="markdown">
            {t.answer && <Markdown remarkPlugins={[remarkGfm]} components={{
              a: props => <a {...props} target="_blank" rel="noreferrer noopener" />,
              img: props => <span>{props.alt || 'Image'}</span>,
              pre: ({children}) => <pre>{children}</pre>,
            }}>{t.answer}</Markdown>}
            {running(t.status) && !t.answer && <span className="waiting" role="status">{t.mcpRun ? 'Running ' + t.mcpRun.label : t.search ? 'Searching Orbit Storage' : t.driveSearch ? (t.driveSearch.mode === 'read' ? 'Reading Drive file' : 'Searching Google Drive') : t.emailSearch ? (t.emailSearch.mode === 'summarize' ? 'Summarizing emails' : 'Searching Gmail') : t.emailDraft ? 'Preparing draft' : 'Generating'}<span>…</span></span>}
            {t.status === 'error' && <div className="notice" role="alert">{t.error}</div>}
            {t.status === 'stopped' && <p className="muted">Generation stopped.</p>}
            {t.usage?.finish_reason === 'length' && <p className="muted">Output limit reached.</p>}
          </div>
          {!!t.search?.files?.length && <div className="answer-files">
            {t.search.files.map(f => <FileCard key={f.name} file={f} />)}
          </div>}
          {!!t.driveSearch?.files?.length && <div className="answer-files">
            {t.driveSearch.files.map(f => <DriveFileCard key={f.id} file={f} />)}
          </div>}
          {!!t.emailSearch?.emails?.length && <div className="answer-files">
            {t.emailSearch.emails.map(e => <EmailCard key={e.id} email={e} settings={settings} />)}
          </div>}
          {t.emailDraft && <div className="answer-files">
            <EmailDraftCard draft={t.emailDraft} onChange={next => updateDraft(t.id, next)} />
          </div>}
          <div className="answer-tools">
            {t.answer && <CopyButton text={t.answer} />}
            {canRetry && t.id === lastId && <IconButton label="Regenerate" icon={RotateCw} onClick={() => retry(t)} />}
            <button onClick={() => trace(t.id)} title="Inspect run"><Activity />{running(t.status) ? 'Live trace' : duration(t.elapsed)}
              {t.usage?.output_tokens != null && ' · ' + t.usage.output_tokens + ' tokens'}</button>
          </div>
        </div>
      </article>)}
    </div>
  </div>
}
