'use client'

import { useEffect, useState } from 'react'
import { Download, Share } from 'lucide-react'
import { installed, needsHomeScreen, registerWorker } from './registration'

interface InstallPrompt extends Event {
  prompt(): Promise<{outcome: 'accepted' | 'dismissed'}>
}

let promptEvent: InstallPrompt | undefined

export function PwaRegistration() {
  useEffect(() => {
    void registerWorker()?.catch(() => { /* Settings explains registration failures on demand. */ })
    const capture = (event: Event) => {
      event.preventDefault()
      promptEvent = event as InstallPrompt
      window.dispatchEvent(new Event('orbit:install'))
    }
    const clear = () => {
      promptEvent = undefined
      window.dispatchEvent(new Event('orbit:install'))
    }
    window.addEventListener('beforeinstallprompt', capture)
    window.addEventListener('appinstalled', clear)
    return () => {
      window.removeEventListener('beforeinstallprompt', capture)
      window.removeEventListener('appinstalled', clear)
    }
  }, [])
  return null
}

export function InstallHelp() {
  const [, refresh] = useState(0)
  useEffect(() => {
    const update = () => refresh(n => n + 1)
    window.addEventListener('orbit:install', update)
    return () => window.removeEventListener('orbit:install', update)
  }, [])
  if (installed()) return null
  if (promptEvent) return <button className="outlined wide" onClick={async () => {
    const event = promptEvent
    promptEvent = undefined
    await event?.prompt()
    refresh(n => n + 1)
  }}><Download />Install Orbit</button>
  return <details className="install-help">
    <summary>Install Orbit on this device</summary>
    {needsHomeScreen() ? <p>Open Orbit in Safari. Tap Share <Share /> and choose Add to Home Screen. Open the new icon to turn on push.</p>
      : <p>Choose Install Orbit or Add to Home Screen from your browser’s menu. On iPhone, use Share in Safari.</p>}
  </details>
}
