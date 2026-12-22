import { useEffect, useRef, useState } from 'react'

type Phase = {
  key: string
  label: string
  prerequisite: string
  purpose: string
  review: string[]
}
type PhaseList =
  | { state: 'workflow_required' }
  | { state: 'target_required'; phases: Phase[] }

type View =
  | { kind: 'loading' }
  | { kind: 'error'; message: string; retryable: boolean }
  | { kind: 'ready'; list: PhaseList }

export function PhasesPage({ id, home, phaseKey }: { id: string; home: string; phaseKey?: string }) {
  const base = home + '/phases'
  const heading = useRef<HTMLHeadingElement>(null)
  const [view, setView] = useState<View>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      const fallback = 'Could not load phases. Check that ResearchScribe is running and retry.'
      let result: View
      try {
        const response = await fetch(`/v1/projects/${encodeURIComponent(id)}/phases`, { signal: controller.signal })
        if (response.ok) result = { kind: 'ready', list: await response.json() }
        else if (response.status === 401) {
          result = { kind: 'error', message: 'Restart ResearchScribe to open a new session.', retryable: false }
        } else if (response.status === 404) {
          result = { kind: 'error', message: 'This project could not be found.', retryable: false }
        } else if (response.status === 503) {
          result = { kind: 'error', message: 'Local storage is unavailable. Restore access and retry.', retryable: true }
        } else {
          result = { kind: 'error', message: fallback, retryable: true }
        }
      } catch {
        result = { kind: 'error', message: fallback, retryable: true }
      }
      if (!controller.signal.aborted) setView(result)
    }
    void load()
    return () => controller.abort()
  }, [id, attempt])

  const phases = view.kind === 'ready' && view.list.state === 'target_required' ? view.list.phases : undefined
  const phase = phases?.find(candidate => candidate.key === phaseKey)
  const title = phase?.label ?? (phases && phaseKey ? 'Phase unavailable' : 'Phases')

  useEffect(() => {
    heading.current?.focus()
  }, [title, phaseKey])

  return <div className="project-content">
    <h1 ref={heading} tabIndex={-1}>{title}</h1>
    {view.kind === 'loading' && <p role="status">Loading phases…</p>}
    {view.kind === 'error' && <>
      <p role="alert" className="project-error">{view.message}</p>
      {view.retryable && <button onClick={() => {
        setView({ kind: 'loading' })
        setAttempt(previous => previous + 1)
      }}>Retry loading phases</button>}
    </>}
    {view.kind === 'ready' && view.list.state === 'workflow_required' && <>
      <p>Initialize this project's workflow to view its phases.</p>
      <a className="project-back" href={home}>Go to project home</a>
    </>}
    {phases && (!phaseKey ? <>
      <h2>Awaiting document target</h2>
      <p>Choose a thesis or paper target before starting phase work.</p>
      <div className="phase-columns" aria-hidden="true"><span>Phase</span><span>Prerequisite</span></div>
      <ol className="phase-list">
        {phases.map(item => <li key={item.key}>
          <a className="phase-row" href={base + '/' + encodeURIComponent(item.key)}>
            <strong>{item.label}</strong>
            <span><span className="phase-mobile-label">Prerequisite · </span>{item.prerequisite}</span>
          </a>
        </li>)}
      </ol>
    </> : <>
      {phase ? <>
        <p>{phase.purpose}</p>
        <p><strong>Prerequisite</strong> · {phase.prerequisite}</p>
        <section className="phase-review" aria-labelledby="phase-review-title">
          <h2 id="phase-review-title">What you review</h2>
          <ul>{phase.review.map(item => <li key={item}>{item}</li>)}</ul>
        </section>
      </> : <p>This phase is unavailable for this workflow.</p>}
      <a className="project-back" href={base}>Back to phases</a>
    </>)}
  </div>
}
