import { useEffect, useState } from 'react'
import { LoaderCircle, ShieldCheck } from 'lucide-react'
import App from '../App'
import { bootstrap, watchSession } from '../lib/session'
import { Orb } from './Orb'

const failures: Record<string, string> = {
  invalid_state: 'The sign-in link expired or was already used. Please start again.',
  cancelled: 'Google authorization was cancelled.',
  invalid_identity: 'Google could not verify this account. Try another account.',
  different_account: 'To connect Gmail, select the Google account you used to sign in.',
  gmail_failed: 'Gmail access was not granted. Try connecting again in Settings.',
  login_failed: 'Google sign-in could not be completed. Check your connection and try again.',
}

function GoogleMark() {
  return <svg aria-hidden viewBox="0 0 18 18" width="19" height="19">
    <path fill="#4285F4" d="M17.64 9.2c0-.64-.057-1.252-.164-1.841H9v3.481h4.844a4.14 4.14 0 0 1-1.798 2.715v2.258h2.909c1.702-1.568 2.685-3.878 2.685-6.613Z"/>
    <path fill="#34A853" d="M9 18c2.43 0 4.467-.806 5.955-2.188l-2.91-2.257c-.806.54-1.836.86-3.045.86a5.4 5.4 0 0 1-5.072-3.73H.921v2.33A9 9 0 0 0 9 18Z"/>
    <path fill="#FBBC05" d="M3.928 10.685a5.41 5.41 0 0 1 0-3.37v-2.33H.921a9 9 0 0 0 0 8.03l3.007-2.33Z"/>
    <path fill="#EA4335" d="M9 3.585c1.321 0 2.507.454 3.44 1.345l2.58-2.581A8.6 8.6 0 0 0 9 0 9 9 0 0 0 .921 4.985l3.007 2.33A5.4 5.4 0 0 1 9 3.585Z"/>
  </svg>
}

export function Authentication() {
  const [state, setState] = useState<Awaited<ReturnType<typeof bootstrap>>>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(() => {
    const params = new URLSearchParams(location.search)
    return failures[params.get('auth_error') || ''] || (params.has('gmail') ? 'Gmail connected.' : '')
  })
  useEffect(() => {
    if (notice) history.replaceState({}, '', '/')
    bootstrap().then(setState).catch(() => setError('Could not reach Orbit. Check the server and try again.'))
    const restore = (e: PageTransitionEvent) => { if (e.persisted) location.reload() }
    window.addEventListener('pageshow', restore)
    const stop = watchSession()
    return () => { stop(); window.removeEventListener('pageshow', restore) }
  }, [])

  if (state?.account && state.workspace) return <>
    <App account={state.account} initial={state.workspace} />
    {notice && <button className="login-notice" onClick={() => setNotice('')}>{notice} ×</button>}
  </>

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
    <footer><ShieldCheck />Gmail access is optional and requested separately</footer>
  </main>
}
