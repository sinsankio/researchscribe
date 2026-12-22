import { useEffect, useRef, useState } from 'react'
import { projectHome } from './routes'

type Workflow =
  | { state: 'not_initialized' }
  | { state: 'initialized'; phases: { key: string; label: string }[] }

type Method = 'GET' | 'PUT'
type View =
  | { kind: 'pending'; method: Method }
  | { kind: 'ready'; workflow: Workflow }
  | { kind: 'error'; method: Method; message: string; retryable: boolean }

async function requestWorkflow(url: string, method: Method, signal?: AbortSignal): Promise<View> {
  const fallback = method === 'PUT' ? 'Could not confirm workflow initialization.' : 'Could not load the workflow.'
  try {
    const response = await fetch(url, { method, signal })
    if (response.ok) return { kind: 'ready', workflow: await response.json() }
    if (response.status === 401) {
      return { kind: 'error', method, message: 'Restart ResearchScribe to open a new session.', retryable: false }
    }
    if (response.status === 404) {
      return { kind: 'error', method, message: 'This project could not be found.', retryable: false }
    }
    if (response.status === 503) {
      return { kind: 'error', method, message: fallback + ' Restore access to local storage and retry.', retryable: true }
    }
  } catch {
    // A dropped response can leave the workflow saved. PUT is safe to repeat.
  }
  return { kind: 'error', method, message: fallback + ' Check that ResearchScribe is running and retry.', retryable: true }
}

export function WorkflowCard({ projectId }: { projectId: string }) {
  const url = `/v1/projects/${encodeURIComponent(projectId)}/workflow`
  const [view, setView] = useState<View>({ kind: 'pending', method: 'GET' })
  const [loadAttempt, setLoadAttempt] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    void requestWorkflow(url, 'GET', controller.signal).then(result => {
      if (!controller.signal.aborted) setView(result)
    })
    return () => controller.abort()
  }, [url, loadAttempt])

  async function initialize() {
    setView({ kind: 'pending', method: 'PUT' })
    const result = await requestWorkflow(url, 'PUT')
    setView(result)
    if (result.kind === 'ready' && result.workflow.state === 'initialized') heading.current?.focus()
  }

  function retry(method: Method) {
    if (method === 'PUT') {
      void initialize()
    } else {
      setView({ kind: 'pending', method })
      setLoadAttempt(previous => previous + 1)
    }
  }

  return <section className="project-summary workflow-card" aria-labelledby="workflow-heading">
    <h2 id="workflow-heading" ref={heading} tabIndex={-1}>Workflow</h2>
    <div role="status">
      {view.kind === 'pending' && (view.method === 'GET' ? 'Loading workflow…' : 'Initializing workflow…')}
      {view.kind === 'ready' && (view.workflow.state === 'initialized' ? 'Initialized' : 'Not initialized')}
    </div>
    {view.kind === 'pending' && view.method === 'PUT' &&
      <div className="project-actions"><button disabled>Initialize workflow</button></div>}
    {view.kind === 'error' && <>
      <p className="project-error" role="alert">{view.message}</p>
      {view.retryable && <div className="project-actions">
        <button onClick={() => retry(view.method)}>Retry {view.method === 'PUT' ? 'initialization' : 'loading workflow'}</button>
      </div>}
    </>}
    {view.kind === 'ready' && (view.workflow.state === 'initialized' ? <>
      <p><strong>Next setup step</strong> · Choose a document target</p>
      <ol className="workflow-phases">
        {view.workflow.phases.map(phase => <li key={phase.key}>{phase.label}</li>)}
      </ol>
      <a className="project-back" href={projectHome(projectId) + '/phases'}>View phases</a>
    </> : <>
      <p>Set up the seven-phase workflow for this project.</p>
      <div className="project-actions"><button onClick={initialize}>Initialize workflow</button></div>
    </>)}
  </section>
}
