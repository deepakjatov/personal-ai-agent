import { json } from './session'

export type Service = 'email' | 'drive'
export interface IntegrationStatus {
  configured: boolean
  connected: boolean
  can_send?: boolean
  can_read_all?: boolean
  reconnect?: boolean
}

export function status(service: Service) {
  return json<IntegrationStatus>(service + '/status')
}

export async function connect(service: Service, options?: { fullRead?: boolean }) {
  const query = service === 'drive' && options?.fullRead ? '?full_read=true' : ''
  const result = await json<{authorization_url: string}>(service + '/connect' + query, {method:'POST'})
  window.location.assign(result.authorization_url)
}

export function disconnect(service: Service) {
  return json<IntegrationStatus>(service + '/disconnect', {method:'POST'})
}

export interface DriveFile {
  id: string
  name: string
  version: string
  modifiedTime: string
  size?: string
  mimeType?: string
}

export function driveFiles(page?: string) {
  const query = page ? '?' + new URLSearchParams({page}) : ''
  return json<{files:DriveFile[]; nextPageToken?:string}>('drive/files' + query)
}

export function saveDriveFile(upload: File, target?: DriveFile) {
  if (!upload.size || upload.size > 5_000_000) throw new Error('Choose a non-empty file up to 5 MB.')
  const url = target
    ? 'drive/files/' + encodeURIComponent(target.id) + '?' + new URLSearchParams({version:target.version})
    : 'drive/files?' + new URLSearchParams({name:upload.name})
  return json<DriveFile>(url, {
    method: target ? 'PUT' : 'POST', body:upload, headers:{'Content-Type':'application/octet-stream'},
  })
}

export interface McpToolSpec {
  name: string
  description: string
  inputSchema: Record<string, unknown>
}

export interface McpServer {
  id: string
  name: string
  url: string
  has_token: boolean
  enabled: boolean
  enabled_tools: string[]
  cached_tools: McpToolSpec[]
  last_error: string | null
  updated_at: string | null
}

export function listMcpServers() {
  return json<{servers: McpServer[]}>('mcp/servers')
}

export function addMcpServer(payload: {name: string; url: string; token?: string}) {
  return json<McpServer>('mcp/servers', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  })
}

export function updateMcpServer(id: string, payload: {enabled?: boolean; enabled_tools?: string[]; token?: string; clear_token?: boolean}) {
  return json<McpServer>('mcp/servers/' + encodeURIComponent(id), {
    method: 'PATCH',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  })
}

export function refreshMcpServer(id: string) {
  return json<McpServer>('mcp/servers/' + encodeURIComponent(id) + '/refresh', {method: 'POST'})
}

export async function removeMcpServer(id: string) {
  await json<void>('mcp/servers/' + encodeURIComponent(id), {method: 'DELETE'})
}
