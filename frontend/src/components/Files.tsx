import { useEffect, useRef, useState } from 'react'
import { CloudUpload, Download, File, FileArchive, FileCode2, FileImage, FileSpreadsheet, FileText,
  FolderOpen, LoaderCircle, Paperclip, RefreshCw, Search } from 'lucide-react'
import { Modal, IconButton } from './Ui'
import { downloadUrl, formatBytes, listFiles, textAttachment, uploadFile, type Library } from '../lib/files'
import type { Attachment, StoredFile } from '../lib/types'

function fileIcon(name: string) {
  const ext = name.split('.').pop()?.toLowerCase() ?? ''
  if (['png', 'jpg', 'jpeg', 'webp', 'gif', 'svg'].includes(ext)) return [FileImage, 'lilac'] as const
  if (['csv', 'xls', 'xlsx', 'tsv'].includes(ext)) return [FileSpreadsheet, 'mint'] as const
  if (['txt', 'md', 'pdf', 'docx', 'doc', 'rtf'].includes(ext)) return [FileText, 'peach'] as const
  if (['zip', 'gz', 'tar', 'rar', '7z'].includes(ext)) return [FileArchive, 'peach'] as const
  if (['py', 'ts', 'css', 'js', 'tsx', 'html', 'json', 'java', 'xml'].includes(ext)) return [FileCode2, 'sky'] as const
  return [File, 'sky'] as const
}

export function FileCard({file, attach}: {file: StoredFile; attach?: (file: StoredFile) => void}) {
  const [Icon, color] = fileIcon(file.name)
  return <div className="file-card">
    <span className={'file-icon ' + color}><Icon /></span>
    <div className="file-info">
      <strong title={file.name}>{file.name}</strong>
      <small>{formatBytes(file.size)} · {new Date(file.modified).toLocaleDateString(undefined, {month:'short', day:'numeric', year:'numeric'})}</small>
    </div>
    {attach && file.size <= 80000 && <IconButton icon={Paperclip} label={'Attach as text: ' + file.name} onClick={() => attach(file)} />}
    <a className="file-download" title={'Download ' + file.name} aria-label={'Download ' + file.name} download={file.name}
      href={downloadUrl(file)}><Download /></a>
  </div>
}

export function Files({close, attach, enabled, asPage}: {
  close: () => void; attach: (file: Attachment) => void; enabled: boolean; asPage?: boolean
}) {
  const input = useRef<HTMLInputElement>(null)
  const [library, setLibrary] = useState<Library>()
  const [filter, setFilter] = useState('')
  const [busy, setBusy] = useState('')
  const [over, setOver] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [notice, setNotice] = useState('')

  async function reload() {
    setBusy('Loading files…')
    setErrors([])
    setNotice('')
    try { setLibrary(await listFiles()) }
    catch (err) { setErrors([(err as Error).message]) }
    finally { setBusy('') }
  }
  useEffect(() => { void reload() }, [])

  async function upload(selection: FileList | null) {
    setOver(false)
    if (!selection?.length || !library || busy) return
    const files = Array.from(selection)
    const failures: string[] = []
    const uploaded: StoredFile[] = []
    setNotice('')
    setErrors([])
    setFilter('')
    for (const [index, file] of files.entries()) {
      setBusy('Uploading ' + (index + 1) + ' of ' + files.length + ' · ' + file.name)
      try {
        if (file.size > library.max_bytes) throw new Error('Exceeds ' + formatBytes(library.max_bytes) + '.')
        uploaded.push(await uploadFile(file))
      } catch (err) { failures.push(file.name + ' — ' + (err as Error).message) }
    }
    setLibrary({...library, files:[...uploaded.reverse(), ...library.files]})
    if (uploaded.length) setNotice(uploaded.length === 1 ? 'File uploaded.' : uploaded.length + ' files uploaded.')
    setErrors(failures)
    setBusy('')
  }

  async function useText(file: StoredFile) {
    if (busy) return
    setBusy('Reading ' + file.name)
    setErrors([])
    setNotice('')
    try { attach(await textAttachment(file)) }
    catch (err) { setErrors([(err as Error).message]) }
    finally { setBusy('') }
  }

  const all = library?.files ?? []
  const shown = all.filter(f => f.name.toLowerCase().includes(filter.toLowerCase().trim()))
  return <Modal className="files-modal" title="Orbit Storage" close={close} asPage={asPage}>
    <input hidden type="file" multiple ref={input} onChange={e => {void upload(e.currentTarget.files); e.currentTarget.value = ''}} />
    <button className={'drop-area' + (over ? ' over' : '')} disabled={!library || !!busy}
      onClick={() => input.current?.click()}
      onDragOver={e => { e.preventDefault(); setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={e => {e.preventDefault(); void upload(e.dataTransfer.files)}}>
      <span className="upload-icon"><CloudUpload /></span>
      <span>Drop files here or <b>browse</b></span>
      <small>All file types{library && ' · Up to ' + formatBytes(library.max_bytes) + ' each'}</small>
    </button>
    <div role="status" className="file-status">
      {busy && <small><LoaderCircle className="turning" /> {busy}</small>}
      {notice && <small className="mint">{notice}</small>}
      {!!errors.length && <div role="alert">{errors.map((e,i) => <small key={i} className="danger">{e}</small>)}</div>}
    </div>
    <div className="row file-heading">
      <span><FolderOpen />Stored in workspace</span>
      <small>{all.length} {all.length === 1 ? 'file' : 'files'} · {formatBytes(all.reduce((n,f) => n + f.size, 0))}</small>
      <IconButton icon={RefreshCw} label="Refresh files" disabled={!!busy} onClick={() => void reload()} />
    </div>
    {all.length > 0 && <div className="search"><Search /><input aria-label="Filter files" placeholder="Search filenames…"
      value={filter} onChange={e => setFilter(e.target.value)} /></div>}
    <div className="file-list">
      {shown.map(f => <FileCard key={f.name} file={f} attach={useText} />)}
      {!shown.length && !busy && library && <p>{all.length ? 'No matching files.' : 'Your workspace has no files yet.'}</p>}
    </div>
    <div className="file-help">
      {enabled ? <>Ask for a file by name in chat, or type <code>/files</code> to list uploads.</> :
        <>Agent file search is off. Turn it on in Settings.</>}
      <br />Use the paperclip to attach UTF-8 text up to 80 KB.
    </div>
  </Modal>
}
