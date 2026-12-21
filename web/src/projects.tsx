import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'

const modes = {
  ongoing: ['Connect an ongoing project', 'I have notes, results, or a draft.'],
  question: ['Begin with a question', 'I’ll add evidence as the study develops.']
} as const
type Mode = keyof typeof modes
type Project = { id: string; name: string; entry_mode: Mode; created_at: string }
const endpoint = '/v1/projects'

function projectId() {
  return /^#\/projects\/([^/]+)$/.exec(location.hash)?.[1] ?? ''
}

function errorMessage(status: number, fallback: string) {
  if (status === 401) return 'Restart ResearchScribe to open a new session.'
  if (status === 503) return 'Local storage is unavailable. Restore access and try again.'
  if (status === 404) return 'This project could not be found.'
  if (status === 409) return 'This save conflicts with an earlier request. Submit again to start a new save.'
  if (status === 422) return 'Check the project name and starting point.'
  return fallback
}

export function Projects({ children }: { children: ReactNode }) {
  const [id, setId] = useState(projectId)
  const [project, setProject] = useState<Project>()
  const [projects, setProjects] = useState<Project[]>([])
  const [name, setName] = useState('')
  const [mode, setMode] = useState<Mode>()
  const [validation, setValidation] = useState({ name: '', mode: false })
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [openError, setOpenError] = useState('')
  const [listError, setListError] = useState('')
  const [listAttempt, setListAttempt] = useState(0)
  const [openAttempt, setOpenAttempt] = useState(0)
  const picker = useRef<HTMLDialogElement>(null)
  const nameField = useRef<HTMLInputElement>(null)
  const firstMode = useRef<HTMLInputElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const pending = useRef<{ payload: string; key: string }>(null)

  useEffect(() => {
    const onNavigate = () => setId(projectId())
    window.addEventListener('hashchange', onNavigate)
    return () => window.removeEventListener('hashchange', onNavigate)
  }, [])

  useEffect(() => {
    if (id) return
    const controller = new AbortController()
    setListError('')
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
    return () => controller.abort()
  }, [id, listAttempt])

  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    setOpenError('')
    fetch(`${endpoint}/${encodeURIComponent(id)}`, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) {
          if (!controller.signal.aborted) setOpenError(errorMessage(response.status, 'Could not open the project.'))
          return
        }
        const saved: Project = await response.json()
        if (!controller.signal.aborted) setProject(saved)
      })
      .catch(() => {
        if (!controller.signal.aborted) setOpenError('Could not open the project.')
      })
    return () => controller.abort()
  }, [id, openAttempt])

  useEffect(() => {
    if (id && project?.id === id) heading.current?.focus()
  }, [id, project])

  function open(saved: Project) {
    picker.current?.close()
    setOpenError('')
    setProject(saved)
    location.hash = `/projects/${saved.id}`
    setId(saved.id)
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

  if (id) {
    const current = project?.id === id ? project : undefined
    return <div className="project-content">
      {openError ? <><p role="alert">{openError}</p><button onClick={() => setOpenAttempt(openAttempt + 1)}>Retry opening project</button></> :
        current ? <><h1 ref={heading} tabIndex={-1}>{current.name}</h1>
          <dl><dt>Starting point</dt><dd>{modes[current.entry_mode][0]}</dd>
            <dt>Research folder</dt><dd>No folder selected</dd></dl></> :
          <p role="status">Opening project…</p>}
      <a className="project-back" href="#">Back to project home</a>
    </div>
  }

  return <>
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
          onClick={() => picker.current?.showModal()}>Open saved project</button>}
        <button type="submit" disabled={saving}>{saving ? 'Creating project…' : 'Create project'}</button>
      </div>
      <div aria-live="polite">{saving ? 'Creating project…' : saveError}</div>
      {listError && <p role="alert">{listError} <button className="secondary" type="button"
        onClick={() => setListAttempt(listAttempt + 1)}>Retry listing projects</button></p>}
    </form>
    <dialog ref={picker} aria-labelledby="saved-title">
      <h2 id="saved-title">Open saved project</h2>
      <ul className="project-list">{projects.map(saved => <li key={saved.id}>
        <button className="secondary" onClick={() => open(saved)}>{saved.name}
          <small>{new Date(saved.created_at).toLocaleDateString()}</small></button>
      </li>)}</ul>
      <button onClick={() => picker.current?.close()}>Close</button>
    </dialog>
  </>
}
