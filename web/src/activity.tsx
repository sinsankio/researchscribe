import { useEffect, useRef, useState } from 'react'

type Kind = 'recording_started' | 'project_created' | 'workflow_initialized' | 'candidate_submitted' | 'review_approved' | 'changes_requested'
type ActivityEvent = {
  sequence: number
  kind: Kind
  occurred_at: string
  target: string | null
  review_id: string | null
  revision: number | null
  summary: string
}
type Snapshot = {
  workflow: { state: 'initialized' | 'not_initialized' }
  reviews: { awaiting: number; ready: number; blocked: number }
  recording_started_at: string | null
  cursor: number
}
type Connection = 'connecting' | 'live' | 'reconnecting' | 'unavailable' | 'session' | 'missing'
type Result<T> = { status: number; data?: T }

const RETRY_DELAYS = [1000, 2000, 4000]
const connectionText: Record<Connection, string> = {
  connecting: 'Connecting…', live: 'Live', reconnecting: 'Reconnecting…',
  unavailable: 'Connection unavailable', session: 'Session expired', missing: 'Project unavailable',
}

async function getJSON<T>(url: string, signal?: AbortSignal): Promise<Result<T>> {
  try {
    const response = await fetch(url, { signal })
    return { status: response.status, data: response.ok ? await response.json() : undefined }
  } catch {
    return { status: 0 }
  }
}

function loadMessage(status: number) {
  if (status === 401) return 'Restart ResearchScribe to open a new session.'
  if (status === 404) return 'This project could not be found.'
  if (status === 503) return 'Local storage is unavailable. Restore access and retry.'
  return 'Could not load activity. Check that ResearchScribe is running and retry.'
}

function merge(current: ActivityEvent[], incoming: ActivityEvent[]) {
  const bySequence = new Map(current.map(event => [event.sequence, event]))
  for (const event of incoming) bySequence.set(event.sequence, event)
  return [...bySequence.values()].sort((a, b) => b.sequence - a.sequence)
}

function when(value: string) {
  const date = new Date(value)
  return date.toDateString() === new Date().toDateString()
    ? date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : date.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}

function reviewsAwaiting(count: number) {
  if (count === 0) return 'No reviews awaiting a decision'
  return `${count} ${count === 1 ? 'review' : 'reviews'} awaiting a decision`
}

export function ActivityPage({ id, home }: { id: string; home: string }) {
  const base = `/v1/projects/${encodeURIComponent(id)}`
  const heading = useRef<HTMLHeadingElement>(null)
  const source = useRef<EventSource>(null)
  const cursor = useRef(0)
  const attempts = useRef(0)
  const timer = useRef<number>(undefined)
  const batch = useRef<{ count: number; timer?: number }>({ count: 0 })
  const disposed = useRef(false)
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const [events, setEvents] = useState<ActivityEvent[]>([])
  const [nextBefore, setNextBefore] = useState<number | null>(null)
  const [loadError, setLoadError] = useState<{ message: string; retryable: boolean }>()
  const [loading, setLoading] = useState(true)
  const [olderLoading, setOlderLoading] = useState(false)
  const [olderError, setOlderError] = useState('')
  const [connection, setConnection] = useState<Connection>('connecting')
  const [stale, setStale] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const [focusSequence, setFocusSequence] = useState<number>()
  const list = useRef<HTMLOListElement>(null)
  const statusLine = useRef<HTMLParagraphElement>(null)

  function link(event: ActivityEvent, latestSubmission: boolean) {
    const review = event.review_id && `${home}/approvals/${encodeURIComponent(event.review_id)}`
    if (review && (event.kind === 'review_approved' || event.kind === 'changes_requested'))
      return [`${review}/history?revision=${event.revision}`, 'Open history'] as const
    // Only the newest submission is the review's current revision; earlier ones open their saved revision.
    if (review && event.kind === 'candidate_submitted')
      return latestSubmission ? [review, 'Open review'] as const : [`${review}/history?revision=${event.revision}`, 'Open revision'] as const
    if (event.kind === 'workflow_initialized') return [`${home}/phases`, 'Open phases'] as const
    return undefined
  }

  async function refreshSummary() {
    const result = await getJSON<Snapshot>(base + '/state')
    if (!disposed.current && result.data) setSnapshot(result.data)
    return result.status
  }

  function connect() {
    source.current?.close()
    window.clearTimeout(timer.current)
    if (disposed.current) return
    const stream = new EventSource(`${base}/events?after=${cursor.current}`)
    source.current = stream
    stream.onopen = () => {
      attempts.current = 0
      setConnection('live')
      setStale(false)
      void refreshSummary()
    }
    stream.addEventListener('activity', message => {
      const event: ActivityEvent = JSON.parse((message as MessageEvent).data)
      if (event.sequence <= cursor.current) return
      cursor.current = event.sequence
      setEvents(previous => merge(previous, [event]))
      batch.current.count += 1
      window.clearTimeout(batch.current.timer)
      batch.current.timer = window.setTimeout(() => {
        const count = batch.current.count
        batch.current.count = 0
        if (disposed.current) return
        setAnnouncement(`${count} new activity ${count === 1 ? 'entry' : 'entries'}`)
        void refreshSummary()
      }, 300)
    })
    stream.addEventListener('reset', () => {
      stream.close()
      void reset()
    })
    stream.onerror = () => {
      stream.close()
      void recover()
    }
  }

  async function recover() {
    if (disposed.current) return
    setConnection('reconnecting')
    setStale(true)
    const status = await refreshSummary()
    if (disposed.current) return
    if (status === 401) return setConnection('session')
    if (status === 404) return setConnection('missing')
    attempts.current += 1
    if (attempts.current > RETRY_DELAYS.length) return setConnection('unavailable')
    timer.current = window.setTimeout(connect, RETRY_DELAYS[attempts.current - 1])
  }

  async function loadTimeline(signal?: AbortSignal) {
    const state = await getJSON<Snapshot>(base + '/state', signal)
    if (!state.data) return state.status
    const page = await getJSON<{ events: ActivityEvent[]; next_before: number | null }>(base + '/activity', signal)
    if (!page.data) return page.status
    if (signal?.aborted || disposed.current) return 0
    cursor.current = Math.max(state.data.cursor, ...page.data.events.map(event => event.sequence))
    setSnapshot(state.data)
    setEvents(page.data.events)
    setNextBefore(page.data.next_before)
    setOlderError('')
    return 200
  }

  async function reset() {
    if (disposed.current) return
    setConnection('reconnecting')
    setStale(true)
    const status = await loadTimeline()
    if (disposed.current) return
    if (status === 200) {
      setAnnouncement('Activity reloaded')
      connect()
    } else {
      void recover()
    }
  }

  async function start(signal?: AbortSignal) {
    setLoading(true)
    setLoadError(undefined)
    const status = await loadTimeline(signal)
    if (signal?.aborted || disposed.current) return
    setLoading(false)
    if (status !== 200) {
      setLoadError({ message: loadMessage(status), retryable: status !== 401 && status !== 404 })
      return
    }
    connect()
  }

  useEffect(() => {
    disposed.current = false
    const controller = new AbortController()
    heading.current?.focus()
    void start(controller.signal)
    return () => {
      disposed.current = true
      controller.abort()
      source.current?.close()
      window.clearTimeout(timer.current)
      window.clearTimeout(batch.current.timer)
    }
  }, [base])

  useEffect(() => {
    if (focusSequence === undefined) return
    list.current?.querySelector<HTMLElement>(`[data-sequence="${focusSequence}"]`)?.focus()
    setFocusSequence(undefined)
  }, [focusSequence])

  async function loadOlder() {
    if (nextBefore === null || olderLoading) return
    setOlderLoading(true)
    setOlderError('')
    const page = await getJSON<{ events: ActivityEvent[]; next_before: number | null }>(`${base}/activity?before=${nextBefore}`)
    if (disposed.current) return
    setOlderLoading(false)
    if (!page.data) return setOlderError(page.status === 401 ? loadMessage(401) : 'Could not load older activity. Retry when ResearchScribe is available.')
    setEvents(previous => merge(previous, page.data!.events))
    setNextBefore(page.data.next_before)
    if (page.data.next_before === null && page.data.events.length) setFocusSequence(page.data.events[0].sequence)
    setAnnouncement(`${page.data.events.length} older activity ${page.data.events.length === 1 ? 'entry' : 'entries'} loaded`)
  }

  function reconnect() {
    attempts.current = 0
    setConnection('reconnecting')
    statusLine.current?.focus()  // The button leaves the page once reconnecting starts.
    connect()
  }

  const initialized = snapshot?.workflow.state === 'initialized'
  const submitted = new Set<string>()  // Events are newest first, so the first submission seen per review is its latest.
  return <div className="project-content activity-page">
    <div className="activity-heading">
      <h1 ref={heading} tabIndex={-1}>Activity</h1>
      {!loadError && !loading && <p ref={statusLine} tabIndex={-1} className={'activity-connection activity-' + connection} role="status">{connectionText[connection]}</p>}
    </div>
    {loading && <p role="status">Loading activity…</p>}
    {loadError && <div>
      <p className="project-error" role="alert">{loadError.message}</p>
      {loadError.retryable && <button onClick={() => void start()}>Retry loading activity</button>}
    </div>}
    {connection === 'session' && <p className="project-error" role="alert">Session expired. Restart ResearchScribe and open the new launch link.</p>}
    {connection === 'missing' && <p className="project-error" role="alert">This project could not be found.</p>}
    {connection === 'unavailable' && <div className="activity-reconnect">
      <p>Live updates stopped. Check that ResearchScribe is running, then reconnect.</p>
      <button onClick={reconnect}>Reconnect</button>
    </div>}
    {snapshot && <section className="project-summary activity-summary" aria-labelledby="activity-status">
      <h2 id="activity-status">Project status</h2>
      <p>{initialized ? 'Workflow initialized' : 'Workflow not initialized'}</p>
      <p>{reviewsAwaiting(snapshot.reviews.awaiting)} <a className="project-back" href={home + '/approvals'}>Open approvals</a></p>
      {snapshot.reviews.awaiting > 0 && <p className="activity-muted">
        {snapshot.reviews.ready} ready · {snapshot.reviews.blocked} waiting on a prerequisite</p>}
      <p><strong>Next setup step</strong> · {initialized ? 'Choose a document target' : 'Initialize the workflow from project home'}</p>
      {snapshot.recording_started_at && <p className="activity-muted">
        Activity recording began with this upgrade. Earlier decisions remain in Approvals and Revision history.</p>}
    </section>}
    {snapshot && <section aria-labelledby="recent-activity">
      <h2 id="recent-activity">Recent activity</h2>
      {stale && <p className="activity-muted">Showing the last loaded activity. It will refresh when the connection returns.</p>}
      <ol className="activity-list" ref={list} aria-busy={stale}>
        {events.map(event => {
          const latest = event.kind === 'candidate_submitted' && !submitted.has(event.review_id!)
          if (event.kind === 'candidate_submitted') submitted.add(event.review_id!)
          const action = link(event, latest)
          return <li key={event.sequence} data-sequence={event.sequence} tabIndex={-1}>
            <time dateTime={event.occurred_at}>{when(event.occurred_at)}</time>
            <span>{event.summary}</span>
            {action ? <a className="project-back" href={action[0]} aria-label={`${action[1]}: ${event.summary}`}>{action[1]}</a> : <span />}
          </li>
        })}
      </ol>
      {olderError && <p className="project-error" role="alert">{olderError}</p>}
      {nextBefore !== null && <button className="secondary" aria-disabled={olderLoading} onClick={() => void loadOlder()}>
        {olderLoading ? 'Loading older activity…' : 'Load older activity'}</button>}
    </section>}
    <p className="visually-hidden" aria-live="polite">{announcement}</p>
  </div>
}
