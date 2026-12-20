import { useCallback, useEffect, useState } from 'react'
import type { Dialog } from '../../lib/types'
import { unread } from './api'

export function useAlerts(setDialog: (dialog: Dialog) => void) {
  const [count, setCount] = useState(0)
  const [revision, refresh] = useState(0)
  const open = useCallback(() => {
    setDialog('alerts')
    refresh(n => n + 1)
  }, [setDialog])

  useEffect(() => {
    let active = true
    const check = async () => {
      if (document.hidden) return
      const result = await unread().catch(() => null)
      if (active && result) setCount(result.unread)
    }
    const deepLink = () => {
      if (location.hash !== '#alerts') return
      history.replaceState(null, '', location.pathname + location.search)
      open()
    }
    const receive = (event: MessageEvent) => {
      if (event.data?.type === 'orbit:open-alerts') open()
      if (event.data?.type === 'orbit:refresh-alerts') refresh(n => n + 1)
    }
    deepLink()
    void check()
    const timer = window.setInterval(check, 60_000)
    window.addEventListener('hashchange', deepLink)
    document.addEventListener('visibilitychange', check)
    navigator.serviceWorker?.addEventListener('message', receive)
    return () => {
      active = false
      window.clearInterval(timer)
      window.removeEventListener('hashchange', deepLink)
      document.removeEventListener('visibilitychange', check)
      navigator.serviceWorker?.removeEventListener('message', receive)
    }
  }, [open, revision])

  return {count, setCount, revision, open}
}
