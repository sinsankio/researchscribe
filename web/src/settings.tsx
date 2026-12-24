import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { AgentProviders } from './agent-providers'

const appearances = { system: 'System', light: 'Light', dark: 'Dark' } as const
type Appearance = keyof typeof appearances
type Preferences = { appearance: Appearance; open_browser: boolean }
type Snapshot = { values: Preferences; etag: string }
const endpoint = '/v1/settings'

function failure(status: number) {
  if (status === 401) return 'Restart ResearchScribe to open a new session.'
  if (status === 503) return 'Local storage is unavailable. Restore access and try again.'
  return 'Check that ResearchScribe is running and try again.'
}

async function snapshot(response: Response): Promise<Snapshot> {
  const etag = response.headers.get('ETag')
  if (!etag) throw new Error('Settings revision missing')
  return { values: await response.json(), etag }
}

export function useApplicationSettings() {
  const [saved, setSaved] = useState<Snapshot>()
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')

  async function reload(signal?: AbortSignal) {
    setLoading(true)
    setLoadError('')
    try {
      const response = await fetch(endpoint, { signal })
      if (!response.ok) {
        if (!signal?.aborted) setLoadError(failure(response.status))
        return false
      }
      const latest = await snapshot(response)
      if (signal?.aborted) return false
      setSaved(latest)
      return true
    } catch {
      if (!signal?.aborted) setLoadError(failure(0))
      return false
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }

  useEffect(() => {
    const request = new AbortController()
    void reload(request.signal)
    return () => request.abort()
  }, [])

  const appearance = saved?.values.appearance ?? 'system'
  useEffect(() => {
    document.documentElement.dataset.appearance = appearance
    return () => { delete document.documentElement.dataset.appearance }
  }, [appearance])

  return { saved, setSaved, reload, loading, loadError }
}

export function SettingsPage({ settings }: { settings: ReturnType<typeof useApplicationSettings> }) {
  const { saved, setSaved, reload, loading, loadError } = settings
  const [draft, setDraft] = useState<Preferences>()
  const [saving, setSaving] = useState(false)
  const [conflict, setConflict] = useState(false)
  const [message, setMessage] = useState('')
  const [saveError, setSaveError] = useState('')
  const heading = useRef<HTMLHeadingElement>(null)
  const values = draft ?? saved?.values
  const changed = saved && values &&
    (values.appearance !== saved.values.appearance || values.open_browser !== saved.values.open_browser)

  useEffect(() => { heading.current?.focus() }, [])

  function edit(next: Preferences) {
    setDraft(next)
    setMessage('')
    setSaveError('')
  }

  async function loadSaved() {
    if (await reload()) {
      setDraft(undefined)
      setConflict(false)
      setSaveError('')
      setMessage('Saved settings loaded.')
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!saved || !values || !changed || saving || conflict || loading) return
    setSaving(true)
    setMessage('')
    setSaveError('')
    try {
      const response = await fetch(endpoint, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'If-Match': saved.etag },
        body: JSON.stringify(values),
      })
      if (response.status === 412) {
        setConflict(true)
        return
      }
      if (!response.ok) {
        setSaveError(failure(response.status))
        return
      }
      setSaved(await snapshot(response))
      setDraft(undefined)
      setMessage('Settings saved.')
    } catch {
      setSaveError(failure(0))
    } finally {
      setSaving(false)
    }
  }

  return <div className="project-content settings-page">
    <h1 ref={heading} tabIndex={-1}>Settings</h1>
    <p>Applies to this local ResearchScribe workspace.</p>
    {loadError && <p role="alert">{loadError} {!conflict && <button className="secondary" type="button" onClick={() => void loadSaved()}>Retry loading settings</button>}</p>}
    {values && <form className="settings-form" onSubmit={save}>
      <fieldset disabled={saving || loading}>
        <legend>Appearance</legend>
        <div className="appearance-options">
          {(Object.keys(appearances) as Appearance[]).map(appearance => <label key={appearance}>
            <input type="radio" name="appearance" value={appearance} checked={values.appearance === appearance}
              onChange={() => edit({ ...values, appearance })} />{appearances[appearance]}
          </label>)}
        </div>
      </fieldset>
      <fieldset disabled={saving || loading}>
        <legend>Startup</legend>
        <label>
          <input type="checkbox" checked={values.open_browser} aria-describedby="startup-help"
            onChange={event => edit({ ...values, open_browser: event.target.checked })} />
          Open the browser when ResearchScribe starts
        </label>
        <p id="startup-help">When off, the launcher prints a one-time link.</p>
      </fieldset>
      <div className="project-actions">
        <button type="submit" disabled={!changed || saving || loading || conflict}>
          {saving ? 'Saving settings…' : 'Save settings'}
        </button>
      </div>
      {conflict && <div className="settings-error" role="alert">
        <p>Settings changed in another tab. Your edits are still here. Load the saved settings before trying again.</p>
        <button type="button" className="secondary" disabled={loading} onClick={() => void loadSaved()}>Load saved settings</button>
      </div>}
      {saveError && <p className="settings-error" role="alert">{saveError}</p>}
    </form>}
    <p role="status">{loading ? 'Loading settings…' : saving ? 'Saving settings…' : message}</p>
    <AgentProviders />
  </div>
}
