import { useEffect, useRef, useState } from 'react'
import { ArrowUpFromLine, Download, LoaderCircle, RefreshCw, Replace } from 'lucide-react'
import { driveFiles, saveDriveFile, type DriveFile } from '../lib/integrations'
import { formatBytes } from '../lib/files'
import { DriveMark } from './GoogleIcons'
import { IconButton } from './Ui'

export function DriveFileCard({file}: {file: DriveFile}) {
  return <div className="file-card">
    <span className="file-icon"><DriveMark /></span>
    <div className="file-info">
      <strong title={file.name}>{file.name}</strong>
      <small>{formatBytes(Number(file.size || 0))} · {new Date(file.modifiedTime).toLocaleDateString(undefined, {month:'short', day:'numeric', year:'numeric'})}</small>
    </div>
    <a className="file-download" title={'Download ' + file.name} aria-label={'Download ' + file.name}
      download={file.name} href={'/api/drive/files/' + encodeURIComponent(file.id)}><Download /></a>
  </div>
}

export function DriveFiles() {
  const [files, setFiles] = useState<DriveFile[]>([])
  const [more, setMore] = useState<string>()
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const target = useRef<DriveFile | undefined>(undefined)

  async function load(page?: string) {
    setBusy(true)
    setError('')
    try {
      const result = await driveFiles(page)
      setFiles(prev => page ? [...prev, ...result.files] : result.files)
      setMore(result.nextPageToken)
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  useEffect(() => { void load() }, [])

  function choose(item?: DriveFile) {
    target.current = item
    input.current?.click()
  }

  async function upload(file: File) {
    const item = target.current
    if (item && !window.confirm('Replace the contents of “' + item.name + '” in Google Drive with “' + file.name + '”?')) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const updated = await saveDriveFile(file, item)
      setNotice((item ? 'Updated ' : 'Uploaded ') + updated.name)
      await load()
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }

  return <section className="drive-files">
    <p>Only files you upload here appear in this list. Each file can be up to 5 MB.</p>
    <input ref={input} type="file" hidden onChange={e => {
      const file = e.target.files?.[0]
      e.target.value = ''
      if (file) void upload(file)
    }} />
    <div className="row">
      <button className="outlined" disabled={busy} onClick={() => choose()}><ArrowUpFromLine />Upload to Drive</button>
      <IconButton label="Refresh Drive files" icon={busy ? LoaderCircle : RefreshCw} className={busy ? 'turning' : ''}
        disabled={busy} onClick={() => void load()} />
    </div>
    {error && <p role="alert" className="danger">{error}</p>}
    {notice && <p role="status" className="mint">{notice}</p>}
    {!files.length && !busy && !error && <p>No files uploaded yet.</p>}
    <div className="drive-list">
      {files.map(file => <div className="drive-file" key={file.id}>
        <div><strong>{file.name}</strong><small>{formatBytes(Number(file.size))} · {new Date(file.modifiedTime).toLocaleString()}</small></div>
        <a href={'/api/drive/files/' + encodeURIComponent(file.id)} className="icon-btn" download={file.name}
          title="Download" aria-label={'Download ' + file.name}><Download /></a>
        <IconButton icon={Replace} label={'Replace ' + file.name} disabled={busy} onClick={() => choose(file)} />
      </div>)}
      {more && <button className="quiet" disabled={busy} onClick={() => void load(more)}>Load more</button>}
    </div>
  </section>
}
