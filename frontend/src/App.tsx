import { useEffect, useRef, useState } from 'react'
import { LockKeyhole } from 'lucide-react'
import { Sidebar } from './components/Sidebar'
import { ChatPanel } from './components/ChatPanel'
import { Header } from './components/Header'
import { Composer } from './components/Composer'
import { Controls } from './components/Controls'
import { Messages } from './components/Messages'
import { Orb } from './components/Orb'
import { Trace } from './components/Trace'
import { Dialogs } from './components/Dialogs'
import { Integrations } from './components/Integrations'
import { ModelProviders } from './components/ModelProviders'
import { Files } from './components/Files'
import { AlertCenter } from './features/notifications/AlertCenter'
import { useAlerts } from './features/notifications/useAlerts'
import { useWorkspace } from './hooks/useWorkspace'
import { useModels } from './hooks/useModels'
import { chooseModel } from './lib/chat'
import { prompts } from './lib/prompts'
import type { Attachment, Dialog, Panel } from './lib/types'

import type { Account, Snapshot } from './lib/session'

export default function App({account, initial, integrationNotice}: {account: Account; initial: Snapshot; integrationNotice?: string}) {
  const ws = useWorkspace(account, initial)
  const {settings, current, select} = ws
  const connection = useModels(settings.provider, settings.endpoint)
  const model = chooseModel(connection.models, settings.model)
  const [dialog, setDialog] = useState<Dialog>(integrationNotice !== undefined ? 'integrations' : null)
  const alerts = useAlerts(setDialog)
  const [notice, setNotice] = useState(integrationNotice)
  const [panel, setPanel] = useState<Panel>(null)
  const [traceId, setTraceId] = useState<string>()
  const [draft, setDraft] = useState('')
  const [attachment, setAttachment] = useState<Attachment>()
  const [draftId, setDraftId] = useState(0)
  const input = useRef<HTMLTextAreaElement>(null)
  const [collapsed, collapse] = useState(false)
  const [menu, showMenu] = useState(false)
  const [chatPanel, setChatPanel] = useState(true)

  useEffect(() => {
    if (matchMedia('(max-width: 1050px)').matches) setChatPanel(false)
  }, [])

  function navigate(id: string | null, turnId?: string) {
    select(id)
    setDialog(null)
    setDraft('')
    setAttachment(undefined)
    setDraftId(value => value + 1)
    showMenu(false)
    if (matchMedia('(max-width: 1050px)').matches) setChatPanel(false)
    setTraceId(turnId)
    if (turnId) setPanel('trace')
    else if (id === null || matchMedia('(max-width: 1100px)').matches) setPanel(null)
    if (id === null) requestAnimationFrame(() => input.current?.focus())
  }

  function compose(text: string) {
    setDialog(null)
    setDraft(prev => prev ? prev + '\n' + text : text)
    requestAnimationFrame(() => {
      input.current?.focus()
      input.current?.setSelectionRange(100000, 100000)
    })
  }

  function send(text: string, file?: Attachment, retry = false) {
    setTraceId(undefined)
    if (settings.showTrace) setPanel('trace')
    void ws.send(model, text, file, retry).then(status => {
      if (status === 'error') connection.refresh()
    })
    requestAnimationFrame(() => input.current?.focus())
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (dialog) return
      if (e.key === 'Escape') { setPanel(null); showMenu(false) }
      if (e.ctrlKey || e.metaKey) {
        if (e.key.toLowerCase() === 'k') { e.preventDefault(); setDialog('search'); showMenu(false) }
        if (e.key.toLowerCase() === 'o' && e.shiftKey) { e.preventDefault(); navigate(null) }
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  })
  const composer = <Composer ws={ws} connection={connection} key={current?.id ?? draftId} input={input}
    file={attachment} setFile={setAttachment} library={() => setDialog('files')}
    model={model} system={() => setDialog('system')} send={send} draft={draft} setDraft={setDraft} />
  return <div className={'app ' + settings.theme + (collapsed ? ' collapsed' : '')}>
    <Sidebar
      ws={ws}
      connection={connection}
      activeDialog={dialog}
      unread={alerts.count}
      visible={menu}
      openChat={() => { setDialog(null); setChatPanel(true); showMenu(false) }}
      modal={name => { setDialog(name); showMenu(false) }}
      hide={() => { if (matchMedia('(max-width: 800px)').matches) showMenu(false); else collapse(true) }}
    />
    <ChatPanel
      ws={ws}
      open={chatPanel}
      closePanel={() => setChatPanel(false)}
      navigate={navigate}
      modal={name => { setDialog(name); if (matchMedia('(max-width: 1050px)').matches) setChatPanel(false) }}
    />
    <main>
      <Header provider={settings.provider} model={model} connection={connection}
        choose={model => ws.patch({model})}
        chooseProvider={provider => ws.patch({provider})}
        openAlerts={alerts.open} unread={alerts.count}
        panel={panel} toggle={next => setPanel(panel === next ? null : next)} settings={() => setDialog('providers')}
        collapsed={collapsed} openSidebar={() => {collapse(false); showMenu(matchMedia('(max-width: 800px)').matches)}}
        chatPanelOpen={chatPanel} toggleChatPanel={() => setChatPanel(open => !open)} />
      {ws.saveError && <div role="alert" className="notice">{ws.saveError}<button onClick={() => void ws.flush()}>Retry</button></div>}
      {current ? <>
        <Messages key={current.id} turns={current.turns} canRetry={!ws.busyId && !!model}
          settings={{ provider: settings.provider, endpoint: settings.endpoint, model, options: settings.options }}
          updateDraft={ws.updateDraft}
          retry={t => send(t.question, t.file, true)} trace={id => {setTraceId(id); setPanel('trace')}} />
        <div className="measure chat-bottom">{composer}</div>
      </> : <div className="home">
        <div className="measure welcome">
          <Orb animate={settings.animate} light={settings.theme === 'light'} />
          <h1>How can I help today?</h1>
          {composer}
          <div className="suggestions">
            {prompts.slice(0,4).map(p => <button key={p.title} onClick={() => compose(p.text)}>
              <p.icon className={p.color} />{p.title}
            </button>)}
          </div>
        </div>
      </div>}
      <footer><LockKeyhole />Private chat history · {account.organization.name}</footer>
    </main>
    {panel && <button aria-label="Close side panel" className="overlay panel-overlay" onClick={() => setPanel(null)} />}
    {panel === 'config' && <Controls ws={ws} close={() => setPanel(null)} expand={() => setDialog('system')} />}
    {panel === 'trace' && <Trace turns={current?.turns ?? []} selected={traceId} select={setTraceId} close={() => setPanel(null)} />}
    {dialog === 'alerts' ? <AlertCenter close={() => setDialog(null)} connect={() => setDialog('integrations')}
      onCount={alerts.setCount} revision={alerts.revision} /> :
      dialog === 'providers' ? <ModelProviders ws={ws} close={() => setDialog(null)} refresh={connection.refresh} /> :
      dialog === 'integrations' ? <Integrations ws={ws} notice={notice} close={() => {
      setNotice(undefined)
      setDialog(null)
    }} /> : dialog === 'files' ? <Files close={() => setDialog(null)} enabled={settings.fileTools}
      attach={file => {
        setAttachment(file)
        setDialog(null)
        requestAnimationFrame(() => input.current?.focus())
      }} /> :
      dialog && <Dialogs key={dialog} ws={ws} dialog={dialog} close={() => setDialog(null)} navigate={navigate} suggest={compose} refresh={connection.refresh} />}
  </div>
}
