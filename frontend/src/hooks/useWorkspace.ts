import { useEffect, useRef, useState } from 'react'
import { chat } from '../lib/api'
import { advance, context, previousRuns, promptText, restore } from '../lib/chat'
import { defaults, type Attachment, type Conversation, type EmailDraft, type Settings, type Turn } from '../lib/types'

function read<T>(key: string, fallback: T): T {
  try { return JSON.parse(localStorage.getItem('orbit.' + key) ?? 'null') ?? fallback }
  catch { return fallback }
}

function useLocal<T>(key: string, load: () => T, delay = 0) {
  const [data, setData] = useState(load)
  const [failed, setFailed] = useState(false)
  const saved = useRef(data)
  useEffect(() => {
    if (data === saved.current) return
    const save = () => {
      if (data === saved.current) return
      try {
        localStorage.setItem('orbit.' + key, JSON.stringify(data))
        saved.current = data
        setFailed(false)
      } catch { setFailed(true) }
    }
    // Avoid synchronous storage writes on every streamed token.
    const timer = setTimeout(save, delay)
    window.addEventListener('pagehide', save)
    return () => {
      clearTimeout(timer)
      window.removeEventListener('pagehide', save)
    }
  }, [data, delay, key])
  return [data, setData, failed] as const
}

export function useWorkspace() {
  const [settings, setSettings, configError] = useLocal('settings', () => {
    const values = read<Partial<Settings>>('settings', {})
    return { ...defaults, ...values, options: { ...defaults.options, ...values.options } }
  })
  const [chats, setChats, saveError] = useLocal('chats', () => restore(read<Conversation[]>('chats', [])), 180)
  const [selected, select] = useLocal<string | null>('current', () => read('current', null))
  const current = chats.find(c => c.id === selected)
  const controller = useRef<AbortController | null>(null)
  const [busyId, setBusy] = useState<string | null>(null)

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
        { ...settings, model, fileTools: settings.fileTools && !file, emailTools: settings.emailTools && !file },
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
    stop: () => controller.current?.abort(), send, storageFull: saveError || configError,
  }
}

export type Workspace = ReturnType<typeof useWorkspace>
