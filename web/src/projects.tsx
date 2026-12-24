import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { ActivityPage } from './activity'
import { ApprovalsPage } from './approvals'
import { RevisionHistory } from './revision-history'
import { PhasesPage } from './phases'
import { projectHome, readWorkspaceRoute } from './routes'
import { SettingsPage, useApplicationSettings } from './settings'
import { WorkflowCard } from './workflow'
import { Workspace } from './workspace'

const modes = {
  ongoing: ['Connect an ongoing project', 'I have notes, results, or a draft.'],
  question: ['Begin with a question', 'I’ll add evidence as the study develops.']
} as const
type Mode = keyof typeof modes
type Project = { id: string; name: string; entry_mode: Mode; created_at: string }
const endpoint = '/v1/projects'

function errorMessage(status: number, fallback: string) {
  if (status === 401) return 'Restart ResearchScribe to open a new session.'
  if (status === 503) return 'Local storage is unavailable. Restore access and try again.'
  if (status === 404) return 'This project could not be found.'
  if (status === 409) return 'This save conflicts with an earlier request. Submit again to start a new save.'
  if (status === 422) return 'Check the project name and starting point.'
  return fallback
}

type DashboardState =
  | { kind: 'ready'; project: Project }
  | { kind: 'error'; message: string; retryable: boolean }

export function Projects({ children }: { children: ReactNode }) {
  const settings = useApplicationSettings()
  const [route, setRoute] = useState(readWorkspaceRoute)
  const id = route.kind === 'project' ? route.id : ''
  const [loaded, setLoaded] = useState<{ id: string; state: DashboardState }>()
  const [attempt, setAttempt] = useState(0)
  const active = loaded?.id === id ? loaded.state : undefined
  const current = active?.kind === 'ready' ? active.project : undefined
  const [projects, setProjects] = useState<Project[]>([])
  const [name, setName] = useState('')
  const [mode, setMode] = useState<Mode>()
  const [validation, setValidation] = useState({ name: '', mode: false })
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [listError, setListError] = useState('')
  const [listLoading, setListLoading] = useState(false)
  const [listAttempt, setListAttempt] = useState(0)
  const [pickerOpen, setPickerOpen] = useState(false)
  const picker = useRef<HTMLDialogElement>(null)
  const pickerReturn = useRef<HTMLElement>(null)
  const nameField = useRef<HTMLInputElement>(null)
  const firstMode = useRef<HTMLInputElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const focusName = useRef(false)
  const pending = useRef<{ payload: string; key: string }>(null)

  useEffect(() => {
    const navigate = () => {
      picker.current?.close()
      setRoute(readWorkspaceRoute())
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  useEffect(() => {
    if (!id) {
      setLoaded(undefined)
      return
    }
    const controller = new AbortController()
    const fallback = 'Could not open the project. Check that ResearchScribe is running.'
    async function load() {
      try {
        const response = await fetch(`${endpoint}/${encodeURIComponent(id)}`, { signal: controller.signal })
        const state: DashboardState = response.ok
          ? { kind: 'ready', project: await response.json() }
          : { kind: 'error', message: errorMessage(response.status, fallback),
            retryable: response.status !== 401 && response.status !== 404 }
        if (!controller.signal.aborted) setLoaded({ id, state })
      } catch {
        if (!controller.signal.aborted) setLoaded({ id, state: { kind: 'error', message: fallback, retryable: true } })
      }
    }
    void load()
    return () => controller.abort()
  }, [id, attempt])

  useEffect(() => {
    if (route.kind === 'welcome' && focusName.current) {
      nameField.current?.focus()
      focusName.current = false
    } else if (route.kind !== 'welcome') {
      heading.current?.focus()
    }
  }, [route, active])

  useEffect(() => {
    if (route.kind !== 'welcome' && !pickerOpen) return
    const controller = new AbortController()
    setListError('')
    setListLoading(true)
    fetch(endpoint, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) {
          if (!controller.signal.aborted) setListError(errorMessage(response.status, 'Could not list saved projects.'))
          return
        }
        const saved: Project[] = await response.json()
        if (!controller.signal.aborted) setProjects(saved)
      })
      .catch(() => {
        if (!controller.signal.aborted) setListError('Could not list saved projects.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setListLoading(false)
      })
    return () => controller.abort()
  }, [route.kind, listAttempt, pickerOpen])

  function open(saved: Project) {
    const target = projectHome(saved.id)
    if (location.hash !== target) pickerReturn.current = null
    picker.current?.close()
    location.hash = target
  }

  function openPicker(trigger: HTMLElement) {
    pickerReturn.current = trigger
    setListError('')
    setListLoading(true)
    setPickerOpen(true)
    picker.current?.showModal()
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return
    const trimmed = name.trim()
    const problem = !trimmed ? 'Enter a project name.' :
      Array.from(trimmed).length > 120 ? 'Use 120 characters or fewer.' : ''
    setValidation({ name: problem, mode: !mode })
    if (problem || !mode) {
      (problem ? nameField : firstMode).current?.focus()
      return
    }

    const payload = JSON.stringify({ name: trimmed, entry_mode: mode })
    if (pending.current?.payload !== payload) {
      pending.current = { payload, key: crypto.randomUUID() }
    }
    setSaving(true)
    setSaveError('')
    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': pending.current.key },
        body: payload
      })
      if (!response.ok) {
        if (response.status === 409) pending.current = null
        setSaveError(errorMessage(response.status, 'Could not save the project. Try again.'))
        return
      }
      const saved: Project = await response.json()
      pending.current = null
      setName('')
      setMode(undefined)
      open(saved)
    } catch {
      setSaveError('Could not confirm the save. Try again.')
    } finally {
      setSaving(false)
    }
  }

  const listProblem = listError && <p role="alert">{listError} <button className="secondary" type="button"
    onClick={() => setListAttempt(listAttempt + 1)}>Retry listing projects</button></p>
  const focusForm = () => { focusName.current = true }

  function renderProject() {
    if (active?.kind === 'error' || route.kind === 'unavailable') {
      return <div className="project-content">
        <h1 ref={heading} tabIndex={-1}>{id ? 'Project unavailable' : 'Page unavailable'}</h1>
        <p role="alert">{active?.kind === 'error' ? active.message : 'This workspace link could not be opened.'}</p>
        <div className="project-actions">
          <a className="project-back" href="#/" onClick={focusForm}>Back to welcome</a>
          {active?.kind === 'error' && active.retryable && <button onClick={() => {
            setLoaded(undefined)
            setAttempt(previous => previous + 1)
          }}>Retry opening project</button>}
        </div>
      </div>
    }
    if (!current || route.kind !== 'project') return <p role="status">Opening project…</p>
    if (route.section === 'approvals') {
      if (route.history && route.reviewId) return <RevisionHistory key={current.id + '/' + route.reviewId}
        id={current.id} home={route.home} reviewId={route.reviewId} revision={route.revision} compare={route.compare} />
      return <ApprovalsPage key={route.home + '/' + (route.reviewId ?? '')}
        id={current.id} home={route.home} reviewId={route.reviewId} />
    }
    if (route.section === 'phases') {
      return <PhasesPage key={current.id} id={current.id} home={route.home} phaseKey={route.phaseKey} />
    }
    if (route.section === 'activity') return <ActivityPage key={current.id} id={current.id} home={route.home} />
    if (route.section === 'settings') return <SettingsPage settings={settings} />
    if (route.section === 'unavailable') return <div className="project-content">
      <h1 ref={heading} tabIndex={-1}>Section unavailable</h1>
      <p>This section is unavailable for {current.name}.</p>
      <a className="project-back" href={route.home}>Back to project home</a>
    </div>
    return <div className="project-content dashboard">
      <h1 ref={heading} tabIndex={-1}>{current.name}</h1>
      <section className="project-summary" aria-labelledby="project-details">
        <h2 id="project-details">Project details</h2>
        <dl>
          <dt>Starting point</dt><dd>{modes[current.entry_mode][0]}</dd>
          <dt>Created</dt><dd><time dateTime={current.created_at}>{new Date(current.created_at).toLocaleDateString()}</time></dd>
        </dl>
      </section>
      <WorkflowCard key={current.id} projectId={current.id} />
      <div className="project-actions">
        <a className="project-back" href="#/" onClick={focusForm}>Create another project</a>
      </div>
    </div>
  }

  const navigation = current && route.kind === 'project'
    ? { name: current.name, home: route.home, section: route.section } : undefined
  const settingsLink = route.kind === 'settings' ? 'current' : route.kind === 'welcome' ? 'available' : undefined
  return <Workspace storage="Ready" project={navigation} openPicker={openPicker} settings={settingsLink}>
    {route.kind === 'settings' ? <SettingsPage settings={settings} /> : route.kind !== 'welcome' ? renderProject() : <>
    {children}
    <form className="project-content" noValidate onSubmit={save}>
      <label className="project-label" htmlFor="project-name">Project name</label>
      <input id="project-name" ref={nameField} value={name} required readOnly={saving}
        onChange={event => {
          setName(event.target.value)
          setValidation(previous => ({ ...previous, name: '' }))
        }}
        aria-invalid={Boolean(validation.name)} aria-describedby={validation.name ? 'project-name-error' : undefined} />
      {validation.name && <p id="project-name-error" className="project-error" role="alert">{validation.name}</p>}
      <fieldset disabled={saving} aria-describedby={validation.mode ? 'project-mode-error' : undefined}>
        <legend>Choose a starting point</legend>
        {(Object.keys(modes) as Mode[]).map(option => <label className="project-mode" key={option}>
          <input ref={option === 'ongoing' ? firstMode : undefined} name="entry-mode" type="radio"
            required checked={mode === option} onChange={() => {
              setMode(option)
              setValidation(previous => ({ ...previous, mode: false }))
            }} />
          <span><strong>{modes[option][0]}</strong><small>{modes[option][1]}</small></span>
        </label>)}
      </fieldset>
      {validation.mode && <p id="project-mode-error" className="project-error" role="alert">Choose a starting point.</p>}
      <div className="project-actions">
        {projects.length > 0 && <button className="secondary" type="button" disabled={saving}
          onClick={event => openPicker(event.currentTarget)}>Open saved project</button>}
        <button type="submit" disabled={saving}>{saving ? 'Creating project…' : 'Create project'}</button>
      </div>
      <div aria-live="polite">{saving ? 'Creating project…' : saveError}</div>
      {!pickerOpen && listProblem}
    </form>
    </>}
    <dialog ref={picker} aria-labelledby="saved-title" onClose={() => {
      if (picker.current?.open) return
      setPickerOpen(false)
      pickerReturn.current?.focus()
      pickerReturn.current = null
    }}>
      <h2 id="saved-title">Open saved project</h2>
      {listLoading ? <p role="status">Loading saved projects…</p> : listProblem || <ul className="project-list">{projects.map(saved => <li key={saved.id}>
        <button className="secondary" aria-current={saved.id === id ? 'true' : undefined} onClick={() => open(saved)}>
          {saved.name}{saved.id === id && <span className="current-project">Current project</span>}
          <small>{modes[saved.entry_mode][0]}</small>
          <small><time dateTime={saved.created_at}>{new Date(saved.created_at).toLocaleString()}</time></small>
        </button>
      </li>)}</ul>}
      <button onClick={() => picker.current?.close()}>Close</button>
    </dialog>
  </Workspace>
}
