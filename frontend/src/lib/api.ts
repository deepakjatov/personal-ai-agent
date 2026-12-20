import { apiFetch } from './session'
import type { EmailActionResult, EmailDetail, EmailStatus, Model, Settings, StreamEvent } from './types'

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await apiFetch('/api/' + path, init)
  } catch {
    throw new Error('FastAPI is unreachable. Check that the backend is running.')
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const detail = data?.detail
    throw new Error(Array.isArray(detail) ? detail[0].msg : detail || 'FastAPI is unavailable. Check the backend and retry.')
  }
  return response.json()
}

async function post(path: string, payload: unknown, signal?: AbortSignal) {
  let response: Response
  try {
    response = await apiFetch('/api/' + path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal,
    })
  } catch {
    throw new Error('FastAPI is unreachable. Check that the backend is running.')
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const detail = data?.detail
    throw new Error(Array.isArray(detail) ? detail[0].msg : detail || 'FastAPI is unavailable. Check the backend and retry.')
  }
  return response
}

export async function listModels(endpoint: string, signal?: AbortSignal): Promise<Model[]> {
  return (await post('models', { endpoint }, signal)).json()
}

export async function* decodeEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const {value, done} = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const lines = buffer.split('\n')
      buffer = lines.pop()!
      for (const line of lines) if (line.trim()) yield JSON.parse(line)
      if (done) break
    }
    if (buffer.trim()) yield JSON.parse(buffer)
  } finally {
    reader.releaseLock()
  }
}

export async function chat(
  settings: Settings,
  messages: {role: string; content: string}[],
  signal: AbortSignal,
  onEvent: (event: StreamEvent) => void,
) {
  const { model, endpoint, options, system } = settings
  const response = await post('chat', {
    model, endpoint, messages, options, system,
    file_tools: settings.fileTools,
    email_tools: settings.emailTools,
  }, signal)
  if (!response.body) throw new Error('No response stream available.')
  for await (const event of decodeEvents(response.body)) {
    onEvent(event)
    if (event.type === 'done' || event.type === 'error') return
  }
  throw new Error('The response stream ended early. Please retry.')
}

export const emailStatus = () => requestJson<EmailStatus>('email/status')
export async function connectEmail(): Promise<void> {
  const {authorization_url} = await requestJson<{authorization_url: string}>('email/connect', {method:'POST'})
  window.location.assign(authorization_url)
}
export const disconnectEmail = () => requestJson<EmailStatus>('email/disconnect', { method: 'POST' })
export const readEmail = (id: string) => requestJson<EmailDetail>('email/messages/' + encodeURIComponent(id))
export const summarizeEmail = (id: string, settings: Pick<Settings, 'endpoint' | 'model' | 'options'>) =>
  requestJson<{ summary: string }>('email/messages/' + encodeURIComponent(id) + '/summarize', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ endpoint: settings.endpoint, model: settings.model, options: settings.options }),
  })
export const saveEmailDraft = (payload: { to: string; subject: string; body: string }) =>
  requestJson<EmailActionResult>('email/drafts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
export const sendEmail = (payload: { to: string; subject: string; body: string; draft_id?: string }) =>
  requestJson<EmailActionResult>('email/send', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
