import type { Conversation, Settings } from './types'

export interface Account {
  authenticated: true
  session: string
  endpoints: string[]
  custom_ollama?: boolean
  user: { id: string; name: string; email: string }
  organization: {id: string; name: string; role: string; plan: string}
  memberships: {id: string; name: string; role: string}[]
}

export interface DocumentState {
  chats: Conversation[]
  current: string | null
  settings: Partial<Settings>
}

export type Snapshot = DocumentState & {version: number}

let sessionId = ''

// An opaque HttpOnly cookie authenticates the user. This separate ID prevents
// a stale browser tab from writing into a different account's session.
export async function apiFetch(url: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers)
  if (sessionId) headers.set('X-Orbit-Session', sessionId)
  const response = await fetch(url, {...options, headers, cache:'no-store', credentials:'same-origin'})
  if (response.headers.get('X-Orbit-Changed')) {
    location.reload()
    throw new Error('Session changed. Reloading Orbit.')
  }
  return response
}

export async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch('/api/' + path, init)
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Orbit is unavailable. Check the backend and retry.')
  }
  return response.json()
}

export async function bootstrap(signal?: AbortSignal) {
  const auth = await json<Account | {authenticated:false; configured:boolean}>('auth/session', {signal})
  if (!auth.authenticated) return {configured:auth.configured}
  sessionId = auth.session
  return {account:auth, workspace:await json<Snapshot>('workspace', {signal})}
}

export function watchSession() {
  const recheck = async () => {
    if (document.hidden) return
    const account = await json<Account | {authenticated:false}>('auth/session').catch(() => null)
    if (account && (account.authenticated ? account.session : '') !== sessionId) location.reload()
  }
  const channel = new BroadcastChannel('orbit-session')
  channel.onmessage = recheck
  const timer = window.setInterval(recheck, 60000)
  document.addEventListener('visibilitychange', recheck)
  return () => {
    channel.close()
    window.clearInterval(timer)
    document.removeEventListener('visibilitychange', recheck)
  }
}

export async function changeSession(path: string) {
  await json(path, {method:'POST'})
  const channel = new BroadcastChannel('orbit-session')
  channel.postMessage('changed')
  channel.close()
  location.assign('/')
}

// Serialize writes and coalesce token updates. A revision mismatch never
// overwrites another tab's edits.
export function workspaceWriter(version: number, notify: (message: string) => void) {
  let pending: DocumentState | undefined
  let active: Promise<void> | undefined
  let timer: number | undefined
  let failed = false
  async function drain() {
    while (pending) {
      const next = pending
      pending = undefined
      try {
        const body = JSON.stringify({...next, version})
        const result = await json<{version:number}>('workspace', {
          method:'PUT', headers:{'Content-Type':'application/json'}, body,
          keepalive: new Blob([body]).size < 60000,
        })
        version = result.version
        failed = false
        notify('')
      } catch (e) {
        pending ??= next
        failed = true
        notify('Changes are unsaved. ' + (e as Error).message)
        break
      }
    }
  }
  async function flush() {
    window.clearTimeout(timer)
    if (!active) active = drain().finally(() => {active = undefined})
    await active
    return !failed
  }
  function schedule(data: DocumentState, streaming: boolean) {
    pending = data
    window.clearTimeout(timer)
    timer = window.setTimeout(() => void flush(), streaming ? 750 : 140)
  }
  return {schedule, flush}
}
