// Only public assets go into this cache. Never cache navigations or API responses.
const CACHE = 'orbit-offline-v1'
const PUBLIC_ASSETS = ['/offline.html', '/icons/icon-192.png', '/icons/icon-512.png']

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(PUBLIC_ASSETS)))
})

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys()
    await Promise.all(names.filter(name => name.startsWith('orbit-offline-') && name !== CACHE)
      .map(name => caches.delete(name)))
    await self.clients.claim()
  })())
})

self.addEventListener('fetch', event => {
  const {request} = event
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin) return
  if (request.mode === 'navigate' && url.pathname === '/') {
    event.respondWith(fetch(request).catch(async () => (await caches.open(CACHE)).match('/offline.html')))
  } else if (PUBLIC_ASSETS.includes(url.pathname) && !url.search) {
    event.respondWith(caches.open(CACHE).then(async cache => await cache.match(request) || fetch(request)))
  }
})

function windows() {
  return self.clients.matchAll({type: 'window', includeUncontrolled: true})
}

self.addEventListener('push', event => {
  event.waitUntil((async () => {
    let data
    try { data = event.data?.json() } catch { /* Show a generic notification for malformed payloads. */ }
    const title = typeof data?.title === 'string' ? data.title.slice(0, 80) : 'Orbit'
    const body = typeof data?.body === 'string' ? data.body.slice(0, 180) : 'Open Orbit to check your alerts.'
    await self.registration.showNotification(title, {
      body, icon: '/icons/icon-192.png',
      tag: typeof data?.tag === 'string' ? 'orbit-' + data.tag.slice(0, 32) : undefined,
    })
    for (const client of await windows()) client.postMessage({type: 'orbit:refresh-alerts'})
  })())
})

self.addEventListener('notificationclick', event => {
  event.notification.close()
  event.waitUntil((async () => {
    // Never navigate to an address supplied in a push payload.
    for (const client of await windows()) {
      const url = new URL(client.url)
      if (url.origin === self.location.origin && url.pathname === '/') {
        await client.focus()
        client.postMessage({type: 'orbit:open-alerts'})
        return
      }
    }
    await self.clients.openWindow('/#alerts')
  })())
})
