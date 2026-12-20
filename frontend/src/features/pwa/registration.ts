let registration: Promise<ServiceWorkerRegistration> | undefined

export function registerWorker() {
  if (!window.isSecureContext || !('serviceWorker' in navigator)) return undefined
  registration ??= navigator.serviceWorker.register('/sw.js', {scope: '/', updateViaCache: 'none'})
    .catch(error => {
      registration = undefined
      throw error
    })
  return registration
}

export function installed() {
  return window.matchMedia('(display-mode: standalone)').matches ||
    (navigator as Navigator & {standalone?: boolean}).standalone === true
}

export function needsHomeScreen() {
  return !installed() && (/iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1))
}

export function pushIssue() {
  if (!window.isSecureContext) return 'Open Orbit over HTTPS to enable push.'
  if (needsHomeScreen()) return 'Install Orbit on your Home Screen, then open it from the new icon.'
  if (!('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window)) {
    return 'Web Push is unavailable in this browser. You can still use the inbox.'
  }
  return Notification.permission === 'denied' ? 'Allow notifications for Orbit in your device or browser settings.' : ''
}
