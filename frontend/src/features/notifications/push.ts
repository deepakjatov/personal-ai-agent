import * as api from './api'
import { pushIssue, registerWorker } from '../pwa/registration'

export function applicationKey(value: string) {
  const encoded = value.replace(/-/g, '+').replace(/_/g, '/')
  return Uint8Array.from(atob(encoded.padEnd(Math.ceil(encoded.length / 4) * 4, '=')), c => c.charCodeAt(0))
}

function deviceName() {
  const platform = /iPhone|iPad|Android|Windows|Macintosh|Linux/.exec(navigator.userAgent)?.[0]
  return platform === 'Macintosh' ? 'Mac' : platform || 'Browser'
}

export async function browserSubscription() {
  if (!('serviceWorker' in navigator && 'PushManager' in window)) return null
  const registration = await navigator.serviceWorker.getRegistration('/')
  return registration?.pushManager.getSubscription() ?? null
}

// Called directly by a click. Safari requires permission to be requested before any asynchronous work.
export async function enable(publicKey: string) {
  const problem = pushIssue()
  if (problem) throw new Error(problem)
  if (await Notification.requestPermission() !== 'granted') {
    throw new Error('Permission was not granted. Alerts are still available in Orbit.')
  }
  await registerWorker()
  const registration = await navigator.serviceWorker.ready
  const current = await registration.pushManager.getSubscription()
  if (current) await current.unsubscribe()
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true, applicationServerKey: applicationKey(publicKey),
  })
  try {
    await api.subscribe(subscription, deviceName())
  } catch (error) {
    await subscription.unsubscribe().catch(() => false)
    throw error
  }
}

export async function disable(device: api.Device) {
  await api.remove(device.id)
  if (device.current) await (await browserSubscription())?.unsubscribe()
}
