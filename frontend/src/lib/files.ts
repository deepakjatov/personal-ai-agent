import { apiFetch } from './session'
import type { Attachment, StoredFile } from './types'

export interface Library { files: StoredFile[]; max_bytes: number }

async function request(url: string, options?: RequestInit) {
  const response = await apiFetch(url, { cache: 'no-store', ...options })
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'File service unavailable. Check the backend.')
  }
  return response
}

export async function listFiles(): Promise<Library> {
  return (await request('/api/files')).json()
}

export async function uploadFile(file: File): Promise<StoredFile> {
  const query = new URLSearchParams({name: file.name})
  return (await request('/api/files?' + query, {
    method: 'PUT', body: file, headers: {'Content-Type': 'application/octet-stream'},
  })).json()
}

export function downloadUrl(file: StoredFile) {
  return '/api/files/download?' + new URLSearchParams({name: file.name, version: file.version})
}

export async function textAttachment(item: File | StoredFile): Promise<Attachment> {
  if (item.size > 80000) throw new Error('Choose a text file up to 80 KB. Use Files to store larger uploads.')
  const source = 'version' in item ? await request(downloadUrl(item)) : item
  const bytes = await source.arrayBuffer()
  let text: string
  try { text = new TextDecoder('utf-8', {fatal:true}).decode(bytes) }
  catch { throw new Error('Only UTF-8 text and code can be attached as context.') }
  if (text.includes('\0') || !text.trim()) throw new Error('Choose a non-empty UTF-8 text or code file.')
  return {name:item.name, text}
}

export function formatBytes(size: number) {
  if (size < 1024) return size + ' B'
  const power = Math.min(Math.floor(Math.log(size) / Math.log(1024)), 3)
  return Number((size / 1024 ** power).toFixed(1)) + ' ' + ['B', 'KiB', 'MiB', 'GiB'][power]
}
