import { useEffect, useState } from 'react'
import { BellRing, ChevronRight, Mail, Smartphone } from 'lucide-react'
import { Toggle } from '../../components/Ui'
import { InstallHelp } from '../pwa/InstallHelp'
import { pushIssue } from '../pwa/registration'
import * as api from './api'
import { browserSubscription, disable, enable } from './push'

interface Props {
  preferences: api.Preferences
  update: (next: api.Preferences) => void
  connect: () => void
}

export function AlertSettings({preferences: prefs, update, connect}: Props) {
  const [busy, setBusy] = useState(false)
  const [local, setLocal] = useState<boolean>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const device = prefs.devices.find(d => d.current)
  const issue = pushIssue()

  useEffect(() => {
    let active = true
    browserSubscription().then(value => { if (active) setLocal(!!value) })
      .catch(() => { if (active) setLocal(false) })
    return () => { active = false }
  }, [prefs])

  async function run(action: () => Promise<api.Preferences | void>, success = '') {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const result = await action()
      update(result ?? await api.settings())
      setNotice(success)
    } catch (err) {
      setError((err as Error).message)
      const next = await api.settings().catch(() => null)
      if (next) update(next)
    } finally {
      setBusy(false)
    }
  }

  function categoryChanged(key: api.Category, checked: boolean) {
    const categories = checked ? [...prefs.categories, key] : prefs.categories.filter(item => item !== key)
    void run(() => api.configure(true, categories))
  }

  return <fieldset className="alert-settings" disabled={busy}>
    <h3><Mail /> Gmail monitoring</h3>
    {prefs.gmail ? <>
      <Toggle label="Track new job emails" value={prefs.monitoring}
        change={value => void run(() => api.configure(value, prefs.categories))} />
      <small>Orbit checks new inbox subjects and snippets for application updates. It saves matches privately in this workspace.</small>
      {prefs.failed && <p className="danger">The last check failed. Orbit will retry. <button onClick={connect}>Check Gmail</button></p>}
    </> : <>
      <p>Connect Gmail to start tracking job applications in this workspace.</p>
      <button className="outlined wide" onClick={connect}>Open integrations <ChevronRight /></button>
    </>}
    <hr />
    <h3><Smartphone /> This device</h3>
    <p>Push shows the type of update on your lock screen. Sender names and email text stay in Orbit.</p>
    {issue ? <small>{issue}</small> : !prefs.public_key ?
      <small>Web Push needs a server signing key and contact address.</small> :
      device && local ? <div className="alert-actions">
        <button className="outlined" onClick={() => void run(async () => { await api.test() }, 'Test accepted by the push service.')}>Send test</button>
        <button className="quiet" onClick={() => void run(() => disable(device))}>Turn off push</button>
      </div> :
      <button className="primary wide" disabled={local === undefined}
        onClick={() => void run(() => enable(prefs.public_key!), 'Push enabled on this device.')}>
        <BellRing />{device ? 'Restore push' : 'Enable push notifications'}</button>}
    {device && (issue || !prefs.public_key || local === false) &&
      <button className="quiet" onClick={() => void run(() => disable(device))}>Remove this device</button>}
    {notice && <p role="status" className="mint">{notice}</p>}
    {error && <p role="alert" className="danger">{error}</p>}
    <InstallHelp />
    {prefs.monitoring && <>
      <hr />
      <h3>Push categories</h3>
      <small>All matches stay in your inbox. Choose which ones also notify your devices.</small>
      {(Object.keys(prefs.options) as api.Category[]).map(key =>
        <Toggle key={key} label={prefs.options[key]} value={prefs.categories.includes(key)}
          change={checked => categoryChanged(key, checked)} />)}
    </>}
    {prefs.devices.some(d => !d.current) && <>
      <hr />
      <h3>Other devices</h3>
      {prefs.devices.filter(d => !d.current).map(d => <div className="row alert-device" key={d.id}>
        <span>{d.label}<small>Added {new Date(d.created_at).toLocaleDateString()}</small></span>
        <button className="outlined compact" onClick={() => void run(() => disable(d))}>Remove</button>
      </div>)}
    </>}
  </fieldset>
}
