import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'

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
  | { kind: 'loading' }
  | { kind: 'ready'; project: Project }
  | { kind: 'error'; message: string; retryable: boolean }

function ProjectDashboard({ id, openPicker, focusForm }: {
  id: string
  openPicker: () => void
  focusForm: () => void
}) {
  const [state, setState] = useState<DashboardState>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    const controller = new AbortController()
    const fallback = 'Could not open the project. Check that ResearchScribe is running.'
    async function load() {
      try {
        const response = await fetch(`${endpoint}/${encodeURIComponent(id)}`, { signal: controller.signal })
        const result: DashboardState = response.ok
          ? { kind: 'ready', project: await response.json() }
          : { kind: 'error', message: errorMessage(response.status, fallback),
            retryable: response.status !== 401 && response.status !== 404 }
        if (!controller.signal.aborted) setState(result)
      } catch {
        if (!controller.signal.aborted) setState({ kind: 'error', message: fallback, retryable: true })
      }
    }
    void load()
    return () => controller.abort()
  }, [id, attempt])

  useEffect(() => {
    if (state.kind === 'ready') heading.current?.focus()
  }, [state])

  if (state.kind === 'loading') return <p role="status">Opening project…</p>
  if (state.kind === 'error') return <div className="project-content">
    <h1>Project unavailable</h1>
    <p role="alert">{state.message}</p>
    <div className="project-actions">
      <a className="project-back" href="#" onClick={focusForm}>Back to project home</a>
      {state.retryable && <button onClick={() => {
        setState({ kind: 'loading' })
        setAttempt(previous => previous + 1)
      }}>Retry opening project</button>}
    </div>
  </div>

  const { project } = state
  return <div className="project-content dashboard">
    <h1 ref={heading} tabIndex={-1}>{project.name}</h1>
    <section className="project-summary" aria-labelledby="project-details">
      <h2 id="project-details">Project details</h2>
      <dl>
        <dt>Starting point</dt><dd>{modes[project.entry_mode][0]}</dd>
        <dt>Created</dt><dd><time dateTime={project.created_at}>{new Date(project.created_at).toLocaleDateString()}</time></dd>
      </dl>
    </section>
    <div className="project-actions">
      <a className="project-back" href="#" onClick={focusForm}>Create another project</a>
      <button onClick={openPicker}>Open saved project</button>
    </div>
  </div>
}

export function Projects({ id, children }: { id: string; children: ReactNode }) {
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
  const nameField = useRef<HTMLInputElement>(null)
  const firstMode = useRef<HTMLInputElement>(null)
  const focusName = useRef(false)
  const pending = useRef<{ payload: string; key: string }>(null)

  useEffect(() => {
    if (!id && focusName.current) {
      nameField.current?.focus()
      focusName.current = false
    }
  }, [id])

  useEffect(() => {
    if (id && !pickerOpen) return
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
  }, [id, listAttempt, pickerOpen])

  function open(saved: Project) {
    picker.current?.close()
    location.hash = `/projects/${saved.id}`
  }

  function openPicker() {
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
  return <>
    {id ? <ProjectDashboard key={id} id={id} openPicker={openPicker} focusForm={() => { focusName.current = true }} /> : <>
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
          onClick={openPicker}>Open saved project</button>}
        <button type="submit" disabled={saving}>{saving ? 'Creating project…' : 'Create project'}</button>
      </div>
      <div aria-live="polite">{saving ? 'Creating project…' : saveError}</div>
      {!pickerOpen && listProblem}
    </form>
    </>}
    <dialog ref={picker} aria-labelledby="saved-title" onClose={() => setPickerOpen(false)}>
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
  </>
}
