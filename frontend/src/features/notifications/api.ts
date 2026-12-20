import { json } from '../../lib/session'

export type Category = 'applied' | 'shortlist' | 'assessment' | 'interview' | 'offer' | 'rejected'

export interface Alert {
  id: string
  message_id: string
  sender: string
  subject: string
  received_at: string
  category: Category
  title: string
  read: boolean
}

export interface Device {
  id: string
  label: string
  current: boolean
  created_at: string
}

export interface Preferences {
  public_key: string | null
  gmail: boolean
  monitoring: boolean
  checked_at: string | null
  failed: boolean
  options: Record<Category, string>
  categories: Category[]
  devices: Device[]
}

function write<T>(path: string, payload: unknown, method = 'POST') {
  return json<T>('notifications/' + path, {
    method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload),
  })
}

export function history(applications: boolean, before?: string) {
  const query = new URLSearchParams({applications: String(applications)})
  if (before) query.set('before', before)
  return json<{items: Alert[]; next: string | null}>('notifications?' + query)
}

export const unread = () => json<{unread: number}>('notifications/unread')
export const read = (id: string | null) => write<{unread: number}>('read', {id})
export const settings = () => json<Preferences>('notifications/settings')
export const configure = (monitoring: boolean, categories: Category[]) =>
  write<Preferences>('settings', {monitoring, categories}, 'PUT')
export const subscribe = (subscription: PushSubscription, label: string) =>
  write<{id: string}>('devices', {subscription: subscription.toJSON(), label})
export const remove = (id: string) => json('notifications/devices/' + encodeURIComponent(id), {method: 'DELETE'})
export const test = () => write('test', {})
