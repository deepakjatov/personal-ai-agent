import { json } from './session'

export type Service = 'email' | 'drive'
export interface IntegrationStatus {
  configured: boolean
  connected: boolean
  can_send?: boolean
  reconnect?: boolean
}

export function status(service: Service) {
  return json<IntegrationStatus>(service + '/status')
}

export async function connect(service: Service) {
  const result = await json<{authorization_url: string}>(service + '/connect', {method:'POST'})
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
  size: string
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
