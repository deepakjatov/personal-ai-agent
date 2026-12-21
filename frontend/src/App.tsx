import { useEffect, useRef, useState } from 'react'
import { Bell, Cpu, Folder, LockKeyhole, Menu, Plug, Settings as SettingsIcon, Wrench } from 'lucide-react'
import { Sidebar } from './components/Sidebar'
import { ChatPanel } from './components/ChatPanel'
import { Header } from './components/Header'
import { Composer } from './components/Composer'
import { Controls } from './components/Controls'
import { Messages } from './components/Messages'
import { HomeView } from './components/HomeView'
import { VoiceView } from './components/VoiceView'
import { Trace } from './components/Trace'
import { Dialogs, Preferences } from './components/Dialogs'
import { Integrations } from './components/Integrations'
import { ModelProviders } from './components/ModelProviders'
import { ToolsPage } from './components/ToolsPage'
import { Files } from './components/Files'
import { IconButton } from './components/Ui'
import { AlertCenter } from './features/notifications/AlertCenter'
import { useAlerts } from './features/notifications/useAlerts'
import { useWorkspace } from './hooks/useWorkspace'
import { useModels } from './hooks/useModels'
import { chooseModel } from './lib/chat'
import type { Attachment, Dialog, Page, Panel } from './lib/types'

import type { Account, Snapshot } from './lib/session'

const PAGE_META: Record<Exclude<Page, 'chat'>, { title: string; subtitle: string; Icon: typeof Folder }> = {
  files: { title: 'Orbit Storage', subtitle: 'Workspace files, uploads, and text attachments for chat', Icon: Folder },
  alerts: { title: 'Alerts', subtitle: 'Inbox monitoring, job alerts, and notification preferences', Icon: Bell },
  providers: { title: 'Model providers', subtitle: 'Local Ollama tunnel and encrypted workspace cloud API keys', Icon: Cpu },
  tools: { title: 'Tools', subtitle: 'All built-in and MCP agent tools with live availability and schemas', Icon: Wrench },
  integrations: { title: 'Integrations', subtitle: 'Connected Google services and Streamable HTTP MCP servers', Icon: Plug },
  settings: { title: 'Settings', subtitle: 'Appearance, agent tool permissions, and workspace preferences', Icon: SettingsIcon },
}

export default function App({account, initial, integrationNotice}: {account: Account; initial: Snapshot; integrationNotice?: string}) {
  const ws = useWorkspace(account, initial)
  const {settings, current, select} = ws
  const connection = useModels(settings.provider, settings.endpoint)
  const model = chooseModel(connection.models, settings.model)
  const [page, setPage] = useState<Page>(integrationNotice !== undefined ? 'integrations' : 'chat')
  const [dialog, setDialog] = useState<Dialog>(null)
  const alerts = useAlerts(next => {
    if (next === 'alerts' || next === 'integrations' || next === 'providers' || next === 'settings' || next === 'files') {
      setPage(next)
      setDialog(null)
    } else {
      setDialog(next)
    }
  })
  const [notice, setNotice] = useState(integrationNotice)
  const [mode, setMode] = useState<'chat' | 'voice'>('chat')
  const [panel, setPanel] = useState<Panel>(null)
  const [traceId, setTraceId] = useState<string>()
  const [draft, setDraft] = useState('')
  const [attachment, setAttachment] = useState<Attachment>()
  const [draftId, setDraftId] = useState(0)
  const input = useRef<HTMLTextAreaElement>(null)
  const [collapsed, collapse] = useState(false)
  const [menu, showMenu] = useState(false)

  useEffect(() => {
    if (!matchMedia('(max-width: 1100px)').matches) setPanel('chats')
  }, [])

  function openPage(next: Page) {
    setPage(next)
    setDialog(null)
    showMenu(false)
    if (next === 'chat' && !matchMedia('(max-width: 1100px)').matches && !panel) {
      setPanel('chats')
    }
  }

  function handleDialog(name: Dialog) {
    if (name === 'files' || name === 'alerts' || name === 'providers' || name === 'integrations' || name === 'settings') {
      openPage(name)
      return
    }
    setDialog(name)
  }

  function navigate(id: string | null, turnId?: string) {
    select(id)
    setPage('chat')
    setDialog(null)
    setDraft('')
    setAttachment(undefined)
    setDraftId(value => value + 1)
    showMenu(false)
    setTraceId(turnId)
    if (turnId) setPanel('trace')
    else if (matchMedia('(max-width: 1100px)').matches) setPanel(null)
    if (id === null) requestAnimationFrame(() => input.current?.focus())
  }

  function compose(text: string) {
    setPage('chat')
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

  const pageMeta = page === 'chat' ? null : PAGE_META[page]

  return <div className={'app ' + settings.theme + (collapsed ? ' collapsed' : '')}>
    <Sidebar
      ws={ws}
      activePage={page}
      unread={alerts.count}
      visible={menu}
      collapsed={collapsed}
      toggleCollapse={() => collapse(v => !v)}
      selectPage={openPage}
      hide={() => { if (matchMedia('(max-width: 800px)').matches) showMenu(false); else collapse(true) }}
    />
    <main>
      {page === 'chat' ? <>
        <Header provider={settings.provider} model={model} connection={connection}
          choose={model => ws.patch({model})}
          chooseProvider={provider => ws.patch({provider})}
          mode={mode} setMode={setMode}
          openAlerts={() => openPage('alerts')} unread={alerts.count}
          panel={panel} toggle={next => setPanel(panel === next ? null : next)} settings={() => openPage('providers')}
          collapsed={false} openSidebar={() => {collapse(false); showMenu(matchMedia('(max-width: 800px)').matches)}} />
        {ws.saveError && <div role="alert" className="notice">{ws.saveError}<button onClick={() => void ws.flush()}>Retry</button></div>}
        {mode === 'voice' ? (
          <VoiceView ws={ws} model={model} send={text => send(text)} />
        ) : current ? <>
          <Messages key={current.id} turns={current.turns} canRetry={!ws.busyId && !!model}
            settings={{ provider: settings.provider, endpoint: settings.endpoint, model, options: settings.options }}
            updateDraft={ws.updateDraft}
            retry={t => send(t.question, t.file, true)} trace={id => {setTraceId(id); setPanel('trace')}} />
          <div className="measure chat-bottom">{composer}</div>
        </> : <HomeView
          ws={ws}
          connection={connection}
          model={model}
          unread={alerts.count}
          composer={composer}
          compose={compose}
          openChat={id => navigate(id)}
          openDialog={handleDialog}
        />}
        <footer><LockKeyhole />Private chat history · {account.organization.name}</footer>
      </> : pageMeta && <>
        <header className="topbar module-topbar">
          <IconButton className="mobile-only" icon={Menu} label="Open menu" onClick={() => showMenu(true)} />
          <div className="module-topbar-title">
            <pageMeta.Icon size={18} className="accent" />
            <div>
              <h1>{pageMeta.title}</h1>
              <small>{pageMeta.subtitle}</small>
            </div>
          </div>
        </header>
        {ws.saveError && <div role="alert" className="notice module-notice">{ws.saveError}<button onClick={() => void ws.flush()}>Retry</button></div>}
        <div className="module-scroll">
          {page === 'files' && <Files asPage close={() => openPage('chat')} enabled={settings.fileTools}
            attach={file => {
              setAttachment(file)
              openPage('chat')
              requestAnimationFrame(() => input.current?.focus())
            }} />}
          {page === 'alerts' && <AlertCenter asPage close={() => openPage('chat')} connect={() => openPage('integrations')}
            onCount={alerts.setCount} revision={alerts.revision} />}
          {page === 'providers' && <ModelProviders asPage ws={ws} close={() => openPage('chat')} refresh={connection.refresh} />}
          {page === 'tools' && <ToolsPage ws={ws} openPage={openPage} />}
          {page === 'integrations' && <Integrations asPage ws={ws} notice={notice} close={() => {
            setNotice(undefined)
            openPage('chat')
          }} />}
          {page === 'settings' && <Preferences asPage ws={ws} close={() => openPage('chat')} refresh={connection.refresh} openPage={openPage} />}
        </div>
      </>}
    </main>
    {page === 'chat' && <>
      {panel && <button aria-label="Close side panel" className="overlay panel-overlay" onClick={() => setPanel(null)} />}
      <ChatPanel
        ws={ws}
        open={panel === 'chats'}
        closePanel={() => setPanel(null)}
        navigate={navigate}
        modal={name => { setDialog(name); if (matchMedia('(max-width: 1100px)').matches) setPanel(null) }}
      />
      {panel === 'config' && <Controls ws={ws} close={() => setPanel(null)} expand={() => setDialog('system')} />}
      {panel === 'trace' && <Trace turns={current?.turns ?? []} selected={traceId} select={setTraceId} close={() => setPanel(null)} />}
    </>}
    {dialog === 'files' ? <Files close={() => setDialog(null)} enabled={settings.fileTools}
      attach={file => {
        setAttachment(file)
        setDialog(null)
        requestAnimationFrame(() => input.current?.focus())
      }} /> :
      dialog && <Dialogs key={dialog} ws={ws} dialog={dialog} close={() => setDialog(null)} navigate={navigate} suggest={compose} refresh={connection.refresh} />}
  </div>
}
