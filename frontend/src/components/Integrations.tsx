import { useEffect, useState } from 'react'
import { ChevronLeft, LoaderCircle, Plug } from 'lucide-react'
import type { Workspace } from '../hooks/useWorkspace'
import { connect, disconnect, listMcpServers, status, type IntegrationStatus, type Service } from '../lib/integrations'
import { DriveMark, GmailMark, GoogleMark } from './GoogleIcons'
import { DriveFiles } from './DriveFiles'
import { McpServers } from './McpServers'
import { Modal } from './Ui'

const providers = {
  email: {title:'Gmail', detail:'Read, draft and send emails', Icon:GmailMark},
  drive: {title:'Google Drive', detail:'Read, create and update files uploaded through Orbit', Icon:DriveMark},
}

function Connected() {
  return <span className="connection-status">Connected</span>
}

interface Props {
  ws: Workspace
  close: () => void
  notice?: string
  asPage?: boolean
}

export function Integrations({ws, close, notice, asPage}: Props) {
  const [states, setStates] = useState<Partial<Record<Service, IntegrationStatus | null>>>({})
  const [mcpCount, setMcpCount] = useState<number>()
  const [busy, setBusy] = useState<Service>()
  const [detail, setDetail] = useState<Service | 'mcp'>()
  const [error, setError] = useState(notice || '')
  const [refresh, reload] = useState(0)

  useEffect(() => {
    let active = true
    for (const name of ['email','drive'] as const) {
      status(name).catch(() => null).then(state => {
        if (active) setStates(prev => ({...prev, [name]:state}))
      })
    }
    listMcpServers().then(res => {
      if (active) setMcpCount(res.servers.length)
    }).catch(() => { if (active) setMcpCount(undefined) })
    return () => { active = false }
  }, [refresh])

  async function change(name: Service, remove = false, fullRead = false) {
    setBusy(name)
    setError('')
    try {
      if (remove) {
        const state = await disconnect(name)
        setStates(prev => ({...prev, [name]:state}))
        setDetail(undefined)
      } else {
        if (!await ws.flush()) throw new Error('Save your chat changes before connecting.')
        await connect(name, { fullRead })
      }
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(undefined) }
  }

  function row(name: Service) {
    const {title, detail:description, Icon} = providers[name]
    const state = states[name]
    return <div className="integration-row" key={name}>
      <span className="integration-logo"><Icon /></span>
      <div className="integration-label">
        <strong>{title}</strong>
        <small>{state === null ? 'Unable to check connection' : state?.reconnect ? 'Access expired'
          : state?.configured === false ? 'Google access is not configured'
          : name === 'email' && state?.connected && !state.can_send ? 'Read-only access'
          : name === 'drive' && state?.connected && state.can_read_all ? 'Read all Drive files & Google Docs · Upload/update Orbit files'
          : description}</small>
      </div>
      <div className="integration-actions">
        {state === undefined || busy === name ? <LoaderCircle className="turning" aria-label={'Checking ' + title} />
          : state === null ? <button className="outlined" onClick={() => reload(v => v + 1)}>Retry</button>
          : state.connected || state.reconnect ? <>
            {state.connected && <Connected />}
            <button className="outlined" disabled={!!busy} aria-label={'Manage ' + title}
              onClick={() => {setError(''); setDetail(name)}}>Manage</button>
          </> : <button className="outlined" disabled={!!busy || !!ws.busyId || !state.configured}
            aria-label={'Connect ' + title} onClick={() => void change(name)}>Connect</button>}
      </div>
    </div>
  }

  return <Modal title="Integrations" className="integrations" close={close} asPage={asPage}>
    {!detail ? <>
      <p>Choose which services Orbit can access in this workspace.</p>
      <div className="integration-row">
        <span className="integration-logo"><GoogleMark /></span>
        <div className="integration-label"><strong>Google Account</strong>
          <small>Authentication and profile · {ws.account.user.email}</small></div>
        <div className="integration-actions"><Connected /></div>
      </div>
      {row('email')}
      {row('drive')}
      <div className="integration-row">
        <span className="integration-logo"><Plug /></span>
        <div className="integration-label">
          <strong>MCP Servers</strong>
          <small>{mcpCount ? `${mcpCount} server${mcpCount === 1 ? '' : 's'} connected · Drive, Docs, Sheets, Gmail, Calendar, GitHub, Notion, Slack & more` : 'Drive, Docs, Sheets, Gmail, Calendar, GitHub, Notion, Slack, Linear, Figma & more'}</small>
        </div>
        <div className="integration-actions">
          {mcpCount ? <Connected /> : null}
          <button className="outlined" disabled={!!busy} aria-label="Manage MCP Servers"
            onClick={() => {setError(''); setDetail('mcp')}}>Manage</button>
        </div>
      </div>
    </> : detail === 'mcp' ? <>
      <button className="integration-back" onClick={() => {setDetail(undefined); setError(''); reload(v => v + 1)}}>
        <ChevronLeft />All integrations
      </button>
      <div className="integration-row">
        <span className="integration-logo"><Plug /></span>
        <div className="integration-label"><strong>MCP Servers</strong><small>Streamable HTTP client (per-workspace)</small></div>
      </div>
      <McpServers />
    </> : <>
      <button className="integration-back" onClick={() => {setDetail(undefined); setError('')}}>
        <ChevronLeft />All integrations
      </button>
      <div className="integration-row">
        <span className="integration-logo">{detail === 'drive' ? <DriveMark /> : <GmailMark />}</span>
        <div className="integration-label"><strong>{providers[detail].title}</strong><small>{ws.account.user.email}</small></div>
        <div className="integration-actions">{states[detail]?.connected && <Connected />}</div>
      </div>
      {states[detail]?.reconnect ? <p>Your access expired. Reconnect to continue.</p>
        : detail === 'drive' ? <DriveFiles canReadAll={!!states.drive?.can_read_all} /> : <p>{states.email?.can_send
          ? 'Orbit can search and read messages, save drafts and send emails after you confirm.'
          : 'Orbit can search and read messages. Grant send access to save drafts and send emails.'}</p>}
      <div className="integration-controls">
        <button className="outlined" disabled={!!busy} onClick={() => void change(detail, true)}>Disconnect</button>
        {(states[detail]?.reconnect || (detail === 'email' && !states.email?.can_send) || (detail === 'drive' && !states.drive?.can_read_all)) &&
          <button className="primary" disabled={!!busy || !!ws.busyId}
            onClick={() => void change(detail, false, detail === 'drive' && !states.drive?.can_read_all && !states.drive?.reconnect)}>
            {states[detail]?.reconnect ? 'Reconnect' : detail === 'drive' ? 'Grant full read access' : 'Grant send access'}
          </button>}
      </div>
      <small>Disconnecting removes Orbit’s saved access in this workspace. Your Google account stays signed in.</small>
    </>}
    {ws.busyId && <p>Wait for your chat to finish before connecting a service.</p>}
    {error && <p className="danger" role="alert">{error}</p>}
  </Modal>
}
