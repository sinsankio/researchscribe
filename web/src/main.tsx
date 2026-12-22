import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Projects } from './projects'
import { Workspace } from './workspace'
import './style.css'

type State = 'checking' | 'ready' | 'storage' | 'session' | 'offline'
const labels: Record<State, string> = {
  checking: 'Checking local workspace…', ready: 'Local workspace ready',
  storage: 'Local storage unavailable', session: 'Session expired', offline: 'Local server unavailable'
}

function Welcome() {
  const [state, setState] = useState<State>('checking')
  async function check() {
    setState('checking')
    try {
      const response = await fetch('/api/health', {cache: 'no-store'})
      const data = await response.json()
      if (response.ok && data.status === 'ready' && data.storage === 'ready') setState('ready')
      else if (response.status === 401) setState('session')
      else if (data.code === 'storage_unavailable') setState('storage')
      else setState('offline')
    } catch {
      setState('offline')
    }
  }
  useEffect(() => { void check() }, [])
  const welcome = <><h1>Welcome to ResearchScribe</h1><p>Your research, thoughtfully documented.</p></>
  if (state === 'ready') return <Projects>{welcome}<p role="status">Local workspace ready</p></Projects>
  return <Workspace storage={state === 'storage' ? 'Unavailable' : 'Unconfirmed'}>
    {welcome}
    <section aria-live="polite"><h2>{labels[state]}</h2>
      {state === 'storage' && <p>Allow write access to the application data directory, then retry.</p>}
      {state === 'session' && <p>Restart ResearchScribe and open the new launch link.</p>}
      {state === 'offline' && <p>Check that ResearchScribe is running, then retry.</p>}
    </section>
    {(state === 'storage' || state === 'offline') && <button className="retry" onClick={check}>Retry</button>}
  </Workspace>
}
createRoot(document.getElementById('root')!).render(<Welcome />)

