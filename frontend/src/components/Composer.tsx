import { ArrowUp, FileText, FolderOpen, Paperclip, Square, X, ScrollText, RefreshCw } from 'lucide-react'
import { useRef, useState, useLayoutEffect, type RefObject } from 'react'
import type { Workspace } from '../hooks/useWorkspace'
import type { Connection } from '../hooks/useModels'
import { PROVIDER_LABELS, type Attachment } from '../lib/types'
import { textAttachment } from '../lib/files'
import { IconButton } from './Ui'

interface Props {
  ws: Workspace
  connection: Connection
  model: string
  system: () => void
  file?: Attachment
  setFile: (file?: Attachment) => void
  library: () => void
  draft: string
  setDraft: (value: string) => void
  input: RefObject<HTMLTextAreaElement | null>
  send: (text: string, file?: Attachment) => void
}

export function Composer({ws, connection, model, system, draft, setDraft, input, send, file, setFile, library}: Props) {
  const fileInput = useRef<HTMLInputElement>(null)
  const [error, setError] = useState('')
  const [reading, setReading] = useState(false)
  const active = ws.busyId && ws.busyId === ws.current?.id
  const disabled = !model || !draft.trim() || !!ws.busyId || reading
  useLayoutEffect(() => {
    if (!input.current) return
    input.current.style.height = 'auto'
    input.current.style.height = input.current.scrollHeight + 'px'
  }, [draft, input])

  async function attach(item?: File) {
    if (!item) return
    setReading(true)
    setError('')
    try {
      setFile(await textAttachment(item))
      input.current?.focus()
    } catch (e) {
      setError((e as Error).message)
    } finally { setReading(false) }
  }

  function submit() {
    if (disabled) return
    if (/^\/files?\b/i.test(draft.trim()) && (!ws.settings.fileTools || file)) {
      setError(file ? 'Remove the text attachment before searching Files.' : 'Enable agent file search in Settings first.')
      return
    }
    if (draft.length + (file?.text.length ?? 0) + (file?.name.length ?? 0) > 99970) {
      setError('Shorten the message or attachment to under 100,000 characters.')
      return
    }
    send(draft.trim(), file)
    setFile(undefined)
    setDraft('')
    setError('')
  }

  return <>
    {!model && !connection.loading && <div className="notice" role="status">
      {connection.error || (connection.provider === 'ollama'
        ? 'No chat models found. Install one with ollama pull gpt-oss:20b.'
        : `Add your ${PROVIDER_LABELS[connection.provider]} API key in Settings to start chatting.`)}
      <button onClick={connection.refresh}><RefreshCw />Retry</button>
    </div>}
    {error && <div role="alert" className="notice">{error}<IconButton icon={X} label="Dismiss" onClick={() => setError('')} /></div>}
    {ws.busyId && !active && <div className="notice">Generating a reply in another chat.
      <button onClick={ws.stop}>Stop</button>
    </div>}
    <div className="composer">
      {file && <div className="attachment"><FileText /><span>{file.name}</span>
        <IconButton icon={X} label="Remove file" onClick={() => setFile(undefined)} /></div>}
      <textarea ref={input} value={draft} aria-label="Message" rows={1} placeholder="Ask anything..."
        onChange={e => setDraft(e.target.value)} onKeyDown={e => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing && !e.shiftKey && (ws.settings.enterSends || e.ctrlKey || e.metaKey)) {
            e.preventDefault()
            submit()
          }
        }} />
      <div className="composer-tools">
        <input type="file" hidden ref={fileInput} onChange={e => { void attach(e.target.files?.[0]); e.target.value = '' }} />
        <IconButton className="attach" icon={Paperclip} label="Attach text or code file" onClick={() => fileInput.current?.click()} />
        <IconButton className="attach" icon={FolderOpen} label="Browse or upload to Orbit Storage" onClick={library} />
        <span className="separator" />
        <button onClick={system} title="Edit system prompt"><ScrollText />System prompt</button>
        {active ? <button className="send" aria-label="Stop generating" onClick={ws.stop}><Square fill="currentColor" size={15} /></button> :
          <button className="send" aria-label="Send message" title={ws.settings.enterSends ? 'Send (Enter)' : 'Send (Ctrl+Enter)'} disabled={disabled} onClick={submit}><ArrowUp size={22} /></button>}
      </div>
    </div>
  </>
}
