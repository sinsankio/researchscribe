import { useEffect, useRef, useState } from 'react'

type Action = 'approve' | 'request_changes'
type Status = 'ready' | 'approved' | 'changes_requested'
type Review = {
  id: string
  target: string
  phase: string
  revision: number
  title: string
  status: Status
  blocker: string | null
}
type Decision = { action: Action; feedback: string; reviewer: string; decided_at: string }
type Detail = Review & { preview: string; inputs: string[]; decision: Decision | null }
const statusText = { ready: 'Ready for review', approved: 'Approved', changes_requested: 'Changes requested' }

function readError(code: number, detail: boolean) {
  if (code === 404) return detail ? 'This review is unavailable for this project.' : 'This project could not be found.'
  if (code === 401) return 'Restart ResearchScribe to open a new session.'
  if (code === 503) return 'Local storage is unavailable. Restore access and retry.'
  return 'Could not load reviews. Check that ResearchScribe is running and retry.'
}

export function ApprovalsPage({ id, home, reviewId }: { id: string; home: string; reviewId?: string }) {
  const base = home + '/approvals'
  const endpoint = `/v1/projects/${encodeURIComponent(id)}/reviews`
  const heading = useRef<HTMLHeadingElement>(null)
  const feedbackField = useRef<HTMLTextAreaElement>(null)
  const requestChanges = useRef<HTMLButtonElement>(null)
  const returnToRequest = useRef(false)
  const pending = useRef<{ signature: string; key: string }>(null)
  const [reviews, setReviews] = useState<Review[]>()
  const [detail, setDetail] = useState<Detail>()
  const [etag, setEtag] = useState('')
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<{ message: string; retryable: boolean }>()
  const [writingFeedback, setWritingFeedback] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [feedbackError, setFeedbackError] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [needsReload, setNeedsReload] = useState(false)
  const [announcement, setAnnouncement] = useState('')

  async function load(signal?: AbortSignal) {
    setLoading(true)
    setLoadError(undefined)
    try {
      const response = await fetch(reviewId ? endpoint + '/' + encodeURIComponent(reviewId) : endpoint, { signal })
      if (!response.ok) {
        if (!signal?.aborted) setLoadError({
          message: readError(response.status, Boolean(reviewId)),
          retryable: response.status !== 404 && response.status !== 401,
        })
        return
      }
      const result = await response.json()
      if (signal?.aborted) return
      if (reviewId) {
        const revision = response.headers.get('ETag')
        if (!revision) throw new Error('Missing review version')
        setDetail(result)
        setEtag(revision)
        setFeedback('')
        setFeedbackError(false)
        setWritingFeedback(false)
        setNeedsReload(false)
        setSaveError('')
        pending.current = null
        heading.current?.focus()
      } else {
        setReviews(result)
      }
    } catch {
      if (!signal?.aborted) setLoadError({ message: readError(0, Boolean(reviewId)), retryable: true })
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [endpoint, reviewId])

  useEffect(() => { heading.current?.focus() }, [detail?.title, detail?.revision])
  useEffect(() => {
    if (writingFeedback) feedbackField.current?.focus()
    else if (returnToRequest.current) {
      requestChanges.current?.focus()
      returnToRequest.current = false
    }
  }, [writingFeedback])

  async function decide(action: Action) {
    if (!detail || !etag || !reviewId || saving || loading || needsReload) return
    const comment = action === 'request_changes' ? feedback.trim() : ''
    if (action === 'request_changes' && !comment) {
      setFeedbackError(true)
      feedbackField.current?.focus()
      return
    }
    const body = JSON.stringify({ action, feedback: comment })
    const signature = etag + body
    if (pending.current?.signature !== signature) pending.current = { signature, key: crypto.randomUUID() }
    setSaving(true)
    setSaveError('')
    setAnnouncement('')
    try {
      const response = await fetch(`/v1/reviews/${encodeURIComponent(reviewId)}/decisions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'If-Match': etag, 'Idempotency-Key': pending.current.key },
        body,
      })
      if (response.status === 412 || response.status === 409) {
        setNeedsReload(true)
        setSaveError(response.status === 412
          ? 'The review changed since you opened it. Load the current review before deciding.'
          : 'A prerequisite or review state changed. Load the current review before trying again.')
        return
      }
      if (!response.ok) {
        setSaveError(response.status === 503
          ? 'Could not save the decision. Restore access to local storage and retry.'
          : response.status === 401 ? 'Restart ResearchScribe to open a new session.'
            : 'Could not confirm the decision. Check the review and retry.')
        return
      }
      const { decision }: { decision: Decision } = await response.json()
      setDetail({ ...detail, status: action === 'approve' ? 'approved' : 'changes_requested', decision })
      setWritingFeedback(false)
      setFeedback('')
      setAnnouncement('Decision saved.')
      pending.current = null
      heading.current?.focus()
    } catch {
      setSaveError('Could not confirm the decision. Retry to recover the saved outcome.')
    } finally {
      setSaving(false)
    }
  }

  const controlsDisabled = loading || saving || needsReload || Boolean(detail?.blocker)
  return <div className="project-content approvals-page">
    <h1 ref={heading} tabIndex={-1}>{detail?.title ?? 'Approvals'}</h1>
    {loading && <p role="status">Loading {reviewId ? 'review' : 'approvals'}…</p>}
    {loadError && <div>
      <p className="project-error" role="alert">{loadError.message}</p>
      {loadError.retryable && !needsReload && <button onClick={() => void load()}>Retry loading {reviewId ? 'review' : 'approvals'}</button>}
    </div>}
    {reviews && (reviews.length === 0 ? <p>No reviews yet.</p> : <ul className="approval-list">
      {reviews.map(review => <li key={review.id}>
        <a className="phase-row" href={base + '/' + encodeURIComponent(review.id)}>
          <strong>{review.title}</strong>
          <span>{review.target} · {review.phase} · Revision {review.revision}<br />{statusText[review.status]}</span>
        </a>
      </li>)}
    </ul>)}
    {detail && <>
      <p>{detail.target} · {detail.phase} · Revision {detail.revision}</p>
      <h2>{statusText[detail.status]}</h2>
      <a className="project-back" href={base + '/' + encodeURIComponent(detail.id) + '/history'}>Revision history</a>
      <section aria-labelledby="review-material">
        <h2 id="review-material">Review material</h2>
        <p className="review-preview">{detail.preview}</p>
        {detail.inputs.length > 0 && <>
          <h3>Supporting inputs</h3>
          <ul>{detail.inputs.map((input, index) => <li key={index}>{input}</li>)}</ul>
        </>}
      </section>
      {detail.decision ? <section aria-labelledby="saved-decision">
        <h2 id="saved-decision">Saved decision</h2>
        <p>Local researcher · <time dateTime={detail.decision.decided_at}>{new Date(detail.decision.decided_at).toLocaleString()}</time></p>
        {detail.decision.feedback && <p className="review-preview">{detail.decision.feedback}</p>}
      </section> : <>
        {detail.blocker && <p><strong>Prerequisite</strong> · {detail.blocker}</p>}
        {writingFeedback ? <form onSubmit={event => { event.preventDefault(); void decide('request_changes') }} noValidate>
          <label className="project-label" htmlFor="review-feedback">Feedback</label>
          <textarea id="review-feedback" ref={feedbackField} value={feedback} required maxLength={4000}
            readOnly={saving} aria-invalid={feedbackError} aria-describedby={feedbackError ? 'review-feedback-error' : undefined}
            onChange={event => { setFeedback(event.target.value); setFeedbackError(false) }} />
          {feedbackError && <p id="review-feedback-error" className="project-error" role="alert">Enter feedback to request changes.</p>}
          <div className="project-actions">
            <button type="button" className="secondary" disabled={saving} onClick={() => {
              returnToRequest.current = true
              setWritingFeedback(false)
            }}>Cancel</button>
            <button type="submit" disabled={controlsDisabled}>Submit change request</button>
          </div>
        </form> : <div className="project-actions">
          <button ref={requestChanges} className="secondary" disabled={controlsDisabled} onClick={() => setWritingFeedback(true)}>Request changes</button>
          <button disabled={controlsDisabled} onClick={() => void decide('approve')}>Approve revision {detail.revision}</button>
        </div>}
        {saveError && <p className="project-error" role="alert">{saveError}</p>}
        {needsReload && <button className="secondary" disabled={loading} onClick={() => void load()}>Load current review</button>}
      </>}
      <p role="status">{saving ? 'Saving decision…' : announcement}</p>
    </>}
    {reviewId && <a className="project-back" href={base}>Back to approvals</a>}
  </div>
}
