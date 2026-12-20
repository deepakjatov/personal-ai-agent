'use client'

import { useEffect, useState } from 'react'
import { LoaderCircle, ShieldCheck } from 'lucide-react'
import App from '../App'
import { bootstrap, watchSession } from '../lib/session'
import { GoogleMark } from './GoogleIcons'
import { Orb } from './Orb'

const failures: Record<string, string> = {
  invalid_state: 'The sign-in link expired or was already used. Please start again.',
  cancelled: 'Google authorization was cancelled.',
  invalid_identity: 'Google could not verify this account. Try another account.',
  different_account: 'Choose the same Google account you used to sign in.',
  gmail_failed: 'Gmail access was not granted. Try connecting again.',
  drive_failed: 'Drive access was not granted. Try connecting again.',
  login_failed: 'Google sign-in could not be completed. Check your connection and try again.',
}

export function Authentication() {
  const [state, setState] = useState<Awaited<ReturnType<typeof bootstrap>>>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState<string>()

  useEffect(() => {
    const params = new URLSearchParams(location.search)
    const reason = params.get('auth_error') || ''
    const message = Object.hasOwn(failures, reason) ? failures[reason] : ''
    const integration = params.has('gmail') || params.has('drive') || params.has('integration')
    if (message || integration) {
      setNotice(message)
      history.replaceState(null, '', '/')
    }

    const controller = new AbortController()
    bootstrap(controller.signal).then(setState).catch(() => {
      if (!controller.signal.aborted) setError('Could not reach Orbit. Check the server and try again.')
    })
    const restore = (e: PageTransitionEvent) => { if (e.persisted) location.reload() }
    window.addEventListener('pageshow', restore)
    const stop = watchSession()
    return () => {
      controller.abort()
      stop()
      window.removeEventListener('pageshow', restore)
    }
  }, [])

  if (state?.account && state.workspace) return <App account={state.account} initial={state.workspace}
    integrationNotice={notice} />

  return <main className="app dark signin">
    <div className="brand"><img src="/orbit.svg" alt=""/>Orbit</div>
    <section>
      <Orb animate light={false} />
      <h1>Welcome to Orbit</h1>
      <p>Sign in to access your chats, files and AI tools.</p>
      {error ? <button className="outlined" onClick={() => location.reload()}>Try again</button>
        : !state ? <LoaderCircle aria-label="Checking session" className="turning" />
        : state.configured ? <a className="google-button" href="/api/auth/google/login"><GoogleMark />Continue with Google</a>
        : <p className="danger">Google sign-in needs a Web client. Ask the workspace administrator to configure it.</p>}
      {(error || notice) && <p role="alert">{error || notice}</p>}
    </section>
    <footer><ShieldCheck />Gmail and Drive access are optional and requested separately</footer>
  </main>
}
