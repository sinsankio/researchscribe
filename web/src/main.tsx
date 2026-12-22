import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Projects } from './projects'
import './style.css'

type State = 'checking' | 'ready' | 'storage' | 'session' | 'offline'
const folderStatus = 'No folder selected'
const labels: Record<State, string> = {
  checking: 'Checking local workspace…', ready: 'Local workspace ready',
  storage: 'Local storage unavailable', session: 'Session expired', offline: 'Local server unavailable'
}

function readProjectId() {
  return /^#\/projects\/([^/]+)$/.exec(location.hash)?.[1] ?? ''
}

function Welcome() {
  const [state, setState] = useState<State>('checking')
  const [id, setId] = useState(readProjectId)
  const dialog = useRef<HTMLDialogElement>(null)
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
  useEffect(() => {
    const update = () => setId(readProjectId())
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])

  const dashboard = state === 'ready' && id !== ''
  const detailsLabel = dashboard ? 'Research access' : 'Workspace details'
  const details = <><h2>{detailsLabel}</h2>
    <dl>
      {!dashboard && <><dt>Local storage</dt><dd>{state === 'ready' ? 'Ready' : state === 'storage' ? 'Unavailable' : 'Unconfirmed'}</dd></>}
      <dt>Research folder</dt><dd>{folderStatus}</dd>
      {dashboard && <><dt>Project execution</dt><dd>Disabled</dd></>}
    </dl>
  </>
  const welcome = <><h1>Welcome to ResearchScribe</h1><p>Your research, thoughtfully documented.</p></>
  return <div className="shell">
    <header><a href="#" aria-label="ResearchScribe home"><b>RS</b><strong>ResearchScribe</strong></a><span>Project home</span><small>{folderStatus}</small></header>
    <aside><span>Project home</span>{!dashboard && <small>Project execution<br/>Disabled</small>}</aside>
    <main>
      {state === 'ready' ? <Projects id={id}>{welcome}
        <p role="status">Local workspace ready</p>
      </Projects> : <>{welcome}
      <section aria-live="polite"><h2>{labels[state]}</h2>
        {state === 'storage' && <p>Allow write access to the application data directory, then retry.</p>}
        {state === 'session' && <p>Restart ResearchScribe and open the new launch link.</p>}
        {state === 'offline' && <p>Check that ResearchScribe is running, then retry.</p>}
      </section>
      {(state === 'storage' || state === 'offline') && <button className="retry" onClick={check}>Retry</button>}
      </>}
      <button className="details" onClick={() => dialog.current?.showModal()}>{detailsLabel}</button>
    </main>
    <section className="inspector">{details}</section>
    <dialog ref={dialog} aria-label={detailsLabel}>{details}<button onClick={() => dialog.current?.close()}>Close</button></dialog>
  </div>
}
createRoot(document.getElementById('root')!).render(<Welcome />)

