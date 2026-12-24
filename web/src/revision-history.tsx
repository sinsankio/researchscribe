import { useEffect, useRef, useState } from 'react'

type Decision = { action: 'approve' | 'request_changes'; feedback: string; reviewer: string; decided_at: string }
type Revision = { revision: number; title: string; preview: string; inputs: string[]; current: boolean; decision: Decision | null }
type History = { target: string; phase: string; revisions: Revision[] }

function decisionLabel(decision: Decision | null, current: boolean) {
  if (!decision) return current ? 'Ready for review' : 'No decision recorded'
  return decision.action === 'approve' ? 'Approved' : 'Changes requested'
}

function Changes({ before, after }: { before: string; after: string }) {
  if (before === after) return <p>No changes.</p>
  const oldLines = before.split('\n')
  const newLines = after.split('\n')
  // Limit memory for unusually large previews while retaining all text.
  if (oldLines.length * newLines.length > 250000) return <div>
    <p>Removed</p><pre>{before}</pre><p>Added</p><pre>{after}</pre>
  </div>
  const lengths = Array.from({ length: oldLines.length + 1 }, () => new Uint32Array(newLines.length + 1))
  for (let i = oldLines.length - 1; i >= 0; i--) {
    for (let j = newLines.length - 1; j >= 0; j--) {
      lengths[i][j] = oldLines[i] === newLines[j] ? lengths[i + 1][j + 1] + 1 :
        Math.max(lengths[i + 1][j], lengths[i][j + 1])
    }
  }
  const lines: { kind: string; text: string }[] = []
  let i = 0, j = 0
  while (i < oldLines.length || j < newLines.length) {
    if (i < oldLines.length && j < newLines.length && oldLines[i] === newLines[j]) {
      lines.push({ kind: 'Unchanged', text: oldLines[i] }); i++; j++
    } else if (j < newLines.length && (i === oldLines.length || lengths[i][j + 1] > lengths[i + 1][j])) {
      lines.push({ kind: 'Added', text: newLines[j++] })
    } else {
      lines.push({ kind: 'Removed', text: oldLines[i++] })
    }
  }
  return <div className="revision-diff">{lines.map((line, index) =>
    <div key={index} className={'diff-' + line.kind.toLowerCase()}>
      <strong>{line.kind}</strong><span>{line.text || ' '}</span>
    </div>)}</div>
}

export function RevisionHistory({ id, home, reviewId, revision, compare }: {
  id: string; home: string; reviewId: string; revision?: string; compare?: string
}) {
  const base = home + '/approvals/' + encodeURIComponent(reviewId)
  const endpoint = `/v1/projects/${encodeURIComponent(id)}/reviews/${encodeURIComponent(reviewId)}/revisions`
  const [history, setHistory] = useState<History>()
  const [attempt, setAttempt] = useState(0)
  const [error, setError] = useState<{ message: string; retry: boolean }>()
  const heading = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    setHistory(undefined)
    setError(undefined)
    fetch(endpoint, { signal: controller.signal }).then(async response => {
      if (!response.ok) {
        if (!controller.signal.aborted) setError({
          message: response.status === 401 ? 'Restart ResearchScribe to open a new session.' :
            response.status === 404 ? 'This review is unavailable for this project.' :
              'Could not load revision history. Restore access and retry.',
          retry: response.status !== 401 && response.status !== 404,
        })
        return
      }
      const data: History = await response.json()
      if (!controller.signal.aborted) setHistory(data)
    }).catch(() => {
      if (!controller.signal.aborted) setError({ message: 'Could not load revision history. Check that ResearchScribe is running and retry.', retry: true })
    })
    return () => controller.abort()
  }, [endpoint, attempt])

  useEffect(() => { heading.current?.focus() }, [revision, compare])

  const selected = history?.revisions.find(item => String(item.revision) === (revision ?? String(history.revisions[0]?.revision)))
  const preceding = history?.revisions.find(item => selected && item.revision < selected.revision)
  const comparison = compare ? history?.revisions.find(item => String(item.revision) === compare) : preceding
  const invalid = history && (!selected || (compare && !comparison))
  function link(revisionNumber: number, comparisonNumber?: number) {
    const params = new URLSearchParams({ revision: String(revisionNumber) })
    if (comparisonNumber !== undefined) params.set('compare', String(comparisonNumber))
    return base + '/history?' + params.toString()
  }

  return <div className="project-content">
    <h1 ref={heading} tabIndex={-1}>Revision history</h1>
    {!history && !error && <p role="status">Loading revision history…</p>}
    {error && <><p className="project-error" role="alert">{error.message}</p>
      {error.retry && <button onClick={() => setAttempt(value => value + 1)}>Retry loading history</button>}</>}
    {invalid && <p role="alert">This revision is unavailable for this review.</p>}
    {history && selected && !invalid && <>
      <p>{selected.title} · {history.target} · {history.phase}</p>
      <ol className="revision-list">
        {history.revisions.map(item => <li key={item.revision}>
          <a href={link(item.revision)} aria-current={item.revision === selected.revision ? 'true' : undefined}>
            Revision {item.revision}{item.current ? ' · Current revision' : ''} · {decisionLabel(item.decision, item.current)}
          </a>
        </li>)}
      </ol>
      <h2>Viewing revision {selected.revision}</h2>
      <p>{decisionLabel(selected.decision, selected.current)}</p>
      {selected.decision && <p className="review-preview">Local researcher · <time dateTime={selected.decision.decided_at}>{new Date(selected.decision.decided_at).toLocaleString()}</time>{selected.decision.feedback && '\n' + selected.decision.feedback}</p>}
      {history.revisions.length > 1 ? <form onSubmit={event => {
        event.preventDefault()
        const form = new FormData(event.currentTarget)
        location.hash = link(selected.revision, Number(form.get('compare')))
      }}>
        <label htmlFor="compare-revision">Compare with</label>{' '}
        <select key={comparison?.revision ?? 'none'} id="compare-revision" name="compare" defaultValue={comparison?.revision ?? ''} required>
          <option value="" disabled>Select revision</option>
          {history.revisions.filter(item => item.revision !== selected.revision).map(item =>
            <option key={item.revision} value={item.revision}>Revision {item.revision}</option>)}
        </select>{' '}
        <button type="submit" className="secondary">Compare revisions</button>
      </form> : <p>Comparison is available when another revision is saved.</p>}
      {comparison && <>
        <section aria-labelledby="comparison-title">
          <h2 id="comparison-title">Changes from revision {comparison.revision} to revision {selected.revision}</h2>
          <h3>Title</h3><Changes before={comparison.title} after={selected.title} />
          <h3>Preview</h3><Changes before={comparison.preview} after={selected.preview} />
          <h3>Supporting inputs</h3><Changes before={JSON.stringify(comparison.inputs, null, 2)} after={JSON.stringify(selected.inputs, null, 2)} />
        </section>
        {comparison.title === selected.title && comparison.preview === selected.preview &&
          JSON.stringify(comparison.inputs) === JSON.stringify(selected.inputs) && <p>No content changes between these revisions.</p>}
      </>}
      <section aria-labelledby="saved-revision">
        <h2 id="saved-revision">Saved revision {selected.revision}</h2>
        <h3>Title</h3><p>{selected.title}</p>
        <h3>Preview</h3><p className="review-preview">{selected.preview}</p>
        <h3>Supporting inputs</h3>
        {selected.inputs.length ? <ul>{selected.inputs.map((input, index) => <li key={index}>{input}</li>)}</ul> : <p>No supporting inputs.</p>}
      </section>
    </>}
    <a className="project-back" href={base}>Back to review</a>
  </div>
}
