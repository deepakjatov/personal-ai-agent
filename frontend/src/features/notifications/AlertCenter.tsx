import { useEffect, useState } from 'react'
import { BriefcaseBusiness, Inbox, RefreshCw, SlidersHorizontal } from 'lucide-react'
import { IconButton, Modal } from '../../components/Ui'
import { AlertSettings } from './AlertSettings'
import { AlertList } from './AlertList'
import { settings, type Preferences } from './api'

const views = [
  ['Inbox', Inbox], ['Applications', BriefcaseBusiness], ['Settings', SlidersHorizontal],
] as const

interface Props {
  close: () => void
  connect: () => void
  onCount: (count: number) => void
  revision: number
  asPage?: boolean
}

export function AlertCenter({close, connect, onCount, revision, asPage}: Props) {
  const [view, select] = useState<typeof views[number][0]>('Inbox')
  const [prefs, update] = useState<Preferences>()
  const [error, setError] = useState('')
  const [refresh, reload] = useState(0)
  const version = revision + refresh
  useEffect(() => {
    let active = true
    setError('')
    settings().then(value => { if (active) update(value) })
      .catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [version])

  return <Modal title="Alerts" close={close} className="alert-center" asPage={asPage}>
    <div className="alert-tabs">
      {views.map(([name, Icon]) => <button key={name} aria-pressed={view === name} onClick={() => select(name)}>
        <Icon />{name}
      </button>)}
      <IconButton label="Refresh alerts" icon={RefreshCw} onClick={() => reload(n => n+1)} />
    </div>
    {error && <p className="danger" role="alert">{error}</p>}
    {prefs ? view === 'Settings' ?
      <AlertSettings preferences={prefs} update={update} connect={connect} /> :
      <AlertList key={view} applications={view === 'Applications'} prefs={prefs} onCount={onCount}
        onSettings={() => select('Settings')} revision={version} /> :
      !error && <p role="status">Loading alerts…</p>}
  </Modal>
}
