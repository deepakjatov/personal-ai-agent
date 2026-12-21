import { apiFetch } from './session'
import type { AgentToolsResponse, CloudProviderId, EmailActionResult, EmailDetail, Model, ProviderId, ProviderKeyStatus, Settings, StreamEvent } from './types'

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

export async function listModels(endpoint: string, signal?: AbortSignal, provider: ProviderId = 'ollama'): Promise<Model[]> {
  return (await post('models', { provider, endpoint }, signal)).json()
}

export const getProviderKeys = () => requestJson<{ providers: ProviderKeyStatus[] }>('providers')

export const saveProviderKey = (provider: CloudProviderId, apiKey: string) =>
  requestJson<ProviderKeyStatus>('providers/' + provider, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: apiKey }),
  })

export const deleteProviderKey = (provider: CloudProviderId) =>
  requestJson<ProviderKeyStatus>('providers/' + provider, { method: 'DELETE' })

export const listAgentTools = () => requestJson<AgentToolsResponse>('tools')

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
  const { model, provider, endpoint, options, system } = settings
  const response = await post('chat', {
    model, provider, endpoint, messages, options, system,
    file_tools: settings.fileTools,
    email_tools: settings.emailTools,
    drive_tools: settings.driveTools,
    mcp_tools: settings.mcpTools,
  }, signal)
  if (!response.body) throw new Error('No response stream available.')
  for await (const event of decodeEvents(response.body)) {
    onEvent(event)
    if (event.type === 'done' || event.type === 'error') return
  }
  throw new Error('The response stream ended early. Please retry.')
}

export const readEmail = (id: string) => requestJson<EmailDetail>('email/messages/' + encodeURIComponent(id))
export const summarizeEmail = (id: string, settings: Pick<Settings, 'provider' | 'endpoint' | 'model' | 'options'>) =>
  requestJson<{ summary: string }>('email/messages/' + encodeURIComponent(id) + '/summarize', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ provider: settings.provider, endpoint: settings.endpoint, model: settings.model, options: settings.options }),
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
