import { useEffect, useRef, useState } from 'react'
import { chat } from '../lib/api'
import { advance, context, previousRuns, promptText, restore } from '../lib/chat'
import { defaults, type Attachment, type Conversation, type EmailDraft, type Settings, type Turn } from '../lib/types'

import { workspaceWriter, type Account, type Snapshot } from '../lib/session'

export function useWorkspace(account: Account, initial: Snapshot) {
  const [settings, setSettings] = useState<Settings>(() => ({
    ...defaults, ...initial.settings, options: {...defaults.options, ...initial.settings.options},
    provider: initial.settings.provider ?? defaults.provider,
    endpoint: (
      account.custom_ollama && initial.settings.endpoint?.startsWith('https://')
        ? initial.settings.endpoint
        : account.endpoints.find(value => value === initial.settings.endpoint) ?? account.endpoints[0]
    ),
  }))
  const [chats, setChats] = useState<Conversation[]>(() => restore(initial.chats))
  const [selected, select] = useState<string | null>(initial.current)
  const [saveError, setSaveError] = useState('')
  const [writer] = useState(() => workspaceWriter(initial.version, setSaveError))
  const mounted = useRef(false)
  const current = chats.find(c => c.id === selected)
  const controller = useRef<AbortController | null>(null)
  const [busyId, setBusy] = useState<string | null>(null)

  useEffect(() => {
    if (mounted.current) writer.schedule({settings, chats, current:selected}, !!busyId)
    mounted.current = true
  }, [writer, settings, chats, selected, busyId])

  useEffect(() => {
    const flush = () => { void writer.flush() }
    window.addEventListener('pagehide', flush)
    return () => {
      mounted.current = false
      window.removeEventListener('pagehide', flush)
      controller.current?.abort()
    }
  }, [writer])

  function patch(values: Partial<Settings>) {
    setSettings(prev => ({ ...prev, ...values }))
  }

  function remove(id: string) {
    if (busyId === id) return
    if (id === selected) select(null)
    setChats(list => list.filter(c => c.id !== id))
  }

  function rename(id: string, title: string) {
    if (title.trim()) setChats(list => list.map(c => c.id === id ? { ...c, title: title.trim() } : c))
  }

  function updateDraft(turnId: string, draft: EmailDraft) {
    setChats(list => list.map(c => ({
      ...c,
      turns: c.turns.map(t => t.id === turnId ? { ...t, emailDraft: draft } : t),
    })))
  }

  async function send(model: string, question: string, file?: Attachment, retry = false) {
    if (controller.current || !model || !question.trim()) return
    const abort = new AbortController()
    controller.current = abort
    const id = current?.id ?? crypto.randomUUID()
    const previous = previousRuns(current, retry)
    const title = current?.title ?? question.replace(/\s+/g, ' ').slice(0, 64)
    const history = context({ id, title, turns: previous }, settings.history)
    let turn: Turn = {
      id: crypto.randomUUID(), question, file, model, answer: '', status: 'pending',
      elapsed: 0, started: Date.now(), historyCount: history.length / 2, options: settings.options, system: settings.system,
    }
    function update(next: Turn) {
      turn = next
      setChats(list => [{ id, title, turns: [...previous, next] }, ...list.filter(c => c.id !== id)])
    }
    update(turn)
    select(id)
    setBusy(id)
    try {
      const messages = [...history, { role: 'user', content: promptText(turn) }]
      await chat(
        { ...settings, model, fileTools: settings.fileTools && !file, emailTools: settings.emailTools && !file, driveTools: settings.driveTools && !file, mcpTools: settings.mcpTools && !file },
        messages, abort.signal, event => update(advance(turn, event)),
      )
    } catch (e) {
      const stopped = abort.signal.aborted
      update({
        ...turn, elapsed: Date.now() - turn.started, status: stopped ? 'stopped' : 'error',
        error: stopped ? undefined : e instanceof Error ? e.message : 'Unexpected chat error.',
      })
    } finally {
      controller.current = null
      setBusy(null)
    }
    return turn.status
  }

  return {
    settings, patch, chats, current, select, remove, rename, updateDraft, busyId,
    stop: () => controller.current?.abort(), send, saveError, account, flush: writer.flush,
  }
}

export type Workspace = ReturnType<typeof useWorkspace>
