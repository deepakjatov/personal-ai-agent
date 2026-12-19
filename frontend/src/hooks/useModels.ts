import { useCallback, useEffect, useState } from 'react'
import { listModels } from '../lib/api'
import type { Model } from '../lib/types'

export function useModels(endpoint: string) {
  const [models, setModels] = useState<Model[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const refresh = useCallback(() => setAttempt(a => a + 1), [])

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError('')
    listModels(endpoint, controller.signal).then(data => {
      if (!controller.signal.aborted) setModels(data)
    }).catch(e => {
      if (controller.signal.aborted) return
      setModels([])
      setError(e.message)
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [endpoint, attempt])

  useEffect(() => {
    if (!error) return
    const timer = window.setTimeout(refresh, 15000)
    return () => clearTimeout(timer)
  }, [error, refresh])

  return { models, loading, error, refresh }
}

export type Connection = ReturnType<typeof useModels>
