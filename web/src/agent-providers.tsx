import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'

type Key = 'codex' | 'claude'
type CheckResult = 'passed' | 'failed' | 'not_checked' | 'not_run' | 'outdated'
type Restrictions = {
  status: 'not_verified' | 'verified' | 'failed'
  applies: boolean
  verifying: boolean
  checks: Record<string, CheckResult>
  failed_check: string | null
  proof_failure: string | null
  attempted: boolean | null
  attempts_blocked: number | null
  verified_at: string | null
  verified_version: string | null
  os_policy?: string
  profile_problem?: string | null
  unexpected_features?: string[]
  endpoint?: string | null
}
type Status = 'not_checked' | 'connected' | 'signed_out' | 'sign_in_pending' | 'not_installed'
  | 'version_not_tested' | 'did_not_respond' | 'connection_lost'
type Provider = {
  key: Key
  name: string
  status: Status
  problem: string | null
  version: string | null
  account_kind: string | null
  plan: string | null
  model_count: number | null
  default_model: string | null
  checked_at: string | null
  login: { login_id: string; auth_url: string } | null
  login_outcome: 'failed' | 'canceled' | null
  version_tested?: boolean | null
  tested_versions?: string[]
  credential_storage?: string
  preferred_model?: string
  restrictions: Restrictions
}
type View = {
  active_provider: Key | null
  active_available: boolean | null
  agent_analysis: 'available' | 'unavailable'
  agent_analysis_reason: string | null
  providers: Provider[]
}
type Action = 'check' | 'login' | 'cancel' | 'logout' | 'verify'

const endpoint = '/v1/agent/providers'
const statusLabels: Record<Status, string> = {
  not_checked: 'Not checked', connected: 'Connected', signed_out: 'Signed out', sign_in_pending: 'Sign-in pending',
  not_installed: 'Not installed', version_not_tested: 'Version not tested', did_not_respond: 'Did not respond',
  connection_lost: 'Connection lost',
}
const busyLabels: Record<Action, string> = {
  check: 'Checking…', login: 'Starting sign-in…', cancel: 'Canceling sign-in…', logout: 'Signing out…',
  verify: 'Verifying execution restrictions…',
}
const credentialLabels: Record<string, string> = {
  api_key: 'API key from ANTHROPIC_API_KEY',
  auth_token: 'Auth token from ANTHROPIC_AUTH_TOKEN',
  profile: 'Claude Console sign-in profile (ant auth login)',
  federation: 'Workload identity federation',
  other: 'Credentials resolved by the Anthropic SDK',
}

function failure(status: number) {
  if (status === 401) return 'Restart ResearchScribe to open a new session.'
  if (status === 503) return 'Local storage is unavailable. Restore access and try again.'
  return 'Check that ResearchScribe is running and try again.'
}

function explanation(provider: Provider): string {
  if (provider.status === 'not_checked') return provider.key === 'codex'
    ? 'Check to start the Codex App Server with the dedicated profile.'
    : 'Check to look for Claude API credentials.'
  if (provider.status === 'sign_in_pending') return 'Finish signing in on the ChatGPT page, then return here.'
  if (provider.status === 'connection_lost') return 'The Codex process stopped. Reconnect to start it again.'
  if (provider.status === 'connected') {
    const ready = provider.key === 'codex' ? 'Ready.' : 'Credentials accepted.'
    return provider.restrictions.applies ? ready : `${ready} Agent analysis also needs verified execution restrictions.`
  }
  const tested = provider.tested_versions?.join(', ')
  const reasons: Record<string, string> = {
    not_found: 'Codex CLI not found. Install it, or set RESEARCHSCRIBE_CODEX_PATH before launching, then check again.',
    not_runnable: 'The Codex CLI could not be started. Check that it is installed correctly.',
    version_unreadable: 'The Codex CLI did not report its version.',
    untested_version: `Codex ${provider.version} has not been tested with ResearchScribe. Tested: ${tested}.`,
    signed_out: provider.login_outcome === 'failed' ? 'Sign-in did not complete. Try again.'
      : provider.login_outcome === 'canceled' ? 'Sign-in canceled. Sign in with ChatGPT to use Codex.'
      : 'Sign in with ChatGPT to use Codex.',
    timeout: 'Codex did not answer within 10 seconds. Check again.',
    version_timeout: 'Codex did not report its version within 10 seconds. Check again.',
    protocol_error: 'Codex sent an answer ResearchScribe could not read. Check again.',
    profile_config_rejected: 'Codex rejected the ResearchScribe profile settings.',
    restrictions_not_enforced: 'The kernel did not block a test program launch, so Codex was not started.',
    exited: 'The Codex process stopped. Reconnect to start it again.',
    no_credentials: 'No credentials found. Run ant auth login, or set ANTHROPIC_API_KEY, then relaunch ResearchScribe.',
    profile_unreadable: 'The selected Anthropic sign-in profile could not be read. Run ant auth login again, or check ANTHROPIC_PROFILE.',
    credentials_rejected: 'The Claude API rejected these credentials. Run ant auth login again, or set a valid key.',
    not_permitted: 'These credentials cannot list models in this Claude Console organization.',
    sign_in_expired: 'The sign-in has expired. Run ant auth login again.',
    rate_limited: 'The Claude API is limiting requests. Check again later.',
    unreachable: 'The Claude API could not be reached. Check your connection.',
    service_error: 'The Claude API returned an error. Check again later.',
  }
  return reasons[provider.problem ?? ''] ?? 'Check again.'
}

function time(value: string | null) {
  return value ? <time dateTime={value}>{new Date(value).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</time> : 'Never'
}

function details(provider: Provider): [string, ReactNode][] {
  const models = provider.model_count === null ? 'Unknown' : `${provider.model_count} available`
  if (provider.key === 'codex') {
    const plan = provider.plan ? ` · ${provider.plan[0].toUpperCase()}${provider.plan.slice(1)} plan` : ''
    const account = provider.status === 'connected'
      ? provider.account_kind === 'chatgpt' ? `Signed in with ChatGPT${plan}` : 'Signed in with an API key'
      : 'Not signed in'
    return [
      ['Codex CLI', provider.version
        ? `${provider.version} · ${provider.version_tested ? 'tested with this release' : 'not tested with this release'}` : 'Unknown'],
      ['Profile', 'Dedicated ResearchScribe profile. Your personal Codex settings are not used. Credentials stay in a file inside this profile.'],
      ['Account', account],
      ['Models', provider.default_model ? `${models} · default "${provider.default_model}"` : models],
      ['Last checked', time(provider.checked_at)],
    ]
  }
  const preferred = provider.status === 'connected'
    ? ` · ${provider.preferred_model} ${provider.default_model ? 'available' : 'not listed for these credentials'}` : ''
  return [
    ['Claude API', provider.version ? `Anthropic Python SDK ${provider.version}` : 'Anthropic Python SDK'],
    ['Credentials', provider.account_kind ? credentialLabels[provider.account_kind] ?? credentialLabels.other : 'None found'],
    ['Models', provider.model_count === null ? 'Unknown' : models + preferred],
    ['Billing', 'Claude API requests bill your Claude Console organization, separate from a claude.ai subscription.'],
    ['Last checked', time(provider.checked_at)],
  ]
}

const checkLabels: Record<Key, [string, string][]> = {
  codex: [
    ['launches', 'Program launches blocked by the operating system'],
    ['network', 'TCP connections limited to HTTPS and the sign-in callback port'],
    ['profile', 'Dedicated profile with execution features off'],
    ['protocol', 'Only allowed requests; agent requests declined'],
  ],
  claude: [
    ['request', 'Requests define no tools'],
    ['response', 'Tool use in a response is rejected'],
    ['programs', 'No programs launched'],
  ],
}
const proofFailures: Record<string, string> = {
  command_ran: 'A command ran during the proof, so agent analysis stays off.',
  tool_item: 'Codex used a tool during the proof, so agent analysis stays off.',
  incomplete_item: 'An agent action did not finish during the proof. Verify again.',
  turn_failed: 'The proof turn did not complete. Check the account, then verify again.',
  timeout: 'The proof did not finish within 3 minutes. Verify again.',
  connection_lost: 'The Codex process stopped during the proof. Reconnect, then verify again.',
  protocol_error: 'Codex sent an answer ResearchScribe could not read. Verify again.',
  not_connected: 'The provider was not connected when the proof started.',
  static_checks_failed: 'The proof was not sent because a check above failed.',
  tool_block: 'The response contained tool use, so it was rejected.',
  tool_stop: 'The response stopped to use a tool, so it was rejected.',
  unexpected_block: 'The response contained something other than text, so it was rejected.',
  unexpected_stop: 'The response ended in an unexpected way. Verify again.',
  empty_response: 'The response contained no text answer. Verify again.',
  did_not_respond: 'The provider did not answer the proof request. Verify again.',
}
const analysisReasons: Record<string, string> = {
  no_active_provider: 'Choose an active provider.',
  provider_not_connected: 'The active provider is not connected.',
  restrictions_not_verified: 'Verify execution restrictions for the active provider.',
  restrictions_failed: 'Execution restriction verification failed for the active provider.',
  restrictions_outdated: 'The verification no longer applies. Verify execution restrictions again.',
}

function failedCheck(provider: Provider, name: string): string {
  const r = provider.restrictions
  if (name === 'launches') {
    if (r.os_policy === 'unsupported_system') return "This system can't block program launches, so agent analysis stays off."
    if (r.os_policy === 'unsupported_install') return "This Codex install can't be restricted. ResearchScribe needs the standalone Codex binary."
    return 'The kernel did not block a test program launch or file access, so Codex was not started.'
  }
  if (name === 'network') return r.os_policy === 'unsupported_system' || r.os_policy === 'unsupported_install'
    ? "Network access can't be limited for this Codex install." : 'The kernel did not block a test connection.'
  if (name === 'profile') {
    const problems: Record<string, string> = {
      unexpected_feature: `Codex enabled features ResearchScribe has not tested: ${(r.unexpected_features ?? []).join(', ')}.`,
      config_not_applied: "Codex did not apply the profile's read-only settings.",
      mcp_configured: 'Codex reported MCP servers, which the profile does not allow.',
      config_warning: 'Codex rejected part of the profile.',
    }
    return problems[r.profile_problem ?? ''] ?? 'The profile check failed.'
  }
  return `${checkLabels[provider.key].find(([key]) => key === name)?.[1] ?? name}: check failed.`
}

function proofLine(provider: Provider): [CheckResult, string] {
  const r = provider.restrictions
  const result = r.checks.proof ?? 'not_run'
  if (result === 'passed') {
    if (provider.key === 'claude') return [result, 'Boundary proof: the answer contained only text']
    return [result, r.attempted
      ? `Boundary proof: the agent's command attempt was blocked${r.attempts_blocked && r.attempts_blocked > 1 ? ` (${r.attempts_blocked} attempts)` : ''}`
      : 'Boundary proof: the agent answered without trying a command']
  }
  if (result === 'outdated') return [result, 'Boundary proof no longer applies: the provider version, policy or endpoint changed']
  if (result === 'failed') return [result, `Boundary proof failed. ${proofFailures[r.proof_failure ?? ''] ?? 'Verify again.'}`]
  return [result, 'Boundary proof not run']
}

function restrictionStatus(r: Restrictions) {
  if (r.status === 'verified') return r.applies ? 'Verified' : 'No longer applies'
  return r.status === 'failed' ? 'Failed' : 'Not verified'
}

const marks: Record<CheckResult, string> = { passed: '✓', failed: '✗', not_checked: '–', not_run: '–', outdated: '!' }
const markWords: Record<CheckResult, string> = {
  passed: 'Passed', failed: 'Failed', not_checked: 'Not checked yet', not_run: 'Not run', outdated: 'No longer applies',
}

function RestrictionList({ provider }: { provider: Provider }) {
  const r = provider.restrictions
  const items: [string, CheckResult, string][] = checkLabels[provider.key].map(([name, label]) => {
    const result = r.checks[name] ?? 'not_checked'
    return [name, result, result === 'failed' ? failedCheck(provider, name) : label]
  })
  if (provider.key === 'claude') {
    items.push(['endpoint', r.endpoint ? 'passed' : 'not_checked', r.endpoint ? `Endpoint ${r.endpoint}` : 'Endpoint unknown until credentials are found'])
  }
  const [proofResult, proofText] = proofLine(provider)
  items.push(['proof', proofResult, proofText])
  return <ul className="restriction-checks">
    {items.map(([name, result, text]) => <li key={name} className={`restriction-${result}`}>
      <span aria-hidden="true" className="restriction-mark">{marks[result]}</span>
      {result !== 'passed' && result !== 'failed' && <span className="visually-hidden">{markWords[result]}: </span>}
      {result === 'passed' && <span className="visually-hidden">Passed: </span>}
      {result === 'failed' && <span className="visually-hidden">Failed: </span>}
      {text}
    </li>)}
  </ul>
}

function safeLink(url: string) {
  try { return new URL(url).protocol === 'https:' ? url : undefined } catch { return undefined }
}

export function AgentProviders() {
  const [view, setView] = useState<View>()
  const [etag, setEtag] = useState('')
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState<Partial<Record<Key, Action>>>({})
  const [saving, setSaving] = useState(false)
  const [choosing, setChoosing] = useState<Key | null | undefined>(undefined)
  const [conflict, setConflict] = useState(false)
  const [message, setMessage] = useState('')
  const [problem, setProblem] = useState('')
  const statusRefs = useRef<Partial<Record<Key, HTMLParagraphElement | null>>>({})
  const refocus = useRef<Key | undefined>(undefined)
  const current = useRef<View | undefined>(undefined)

  async function load(quiet = false, announce = false) {
    try {
      const response = await fetch(endpoint)
      if (!response.ok) {
        if (!quiet) setLoadError(failure(response.status))
        return false
      }
      setEtag(response.headers.get('ETag') ?? '')
      const next: View = await response.json()
      const before = current.current
      if (announce && before) {
        for (const provider of next.providers) {
          const previous = before.providers.find(item => item.key === provider.key)
          if (previous && previous.status !== provider.status) {
            setMessage(`${provider.name}: ${statusLabels[provider.status]}.`)
            refocus.current = provider.key
          } else if (previous && restrictionStatus(previous.restrictions) !== restrictionStatus(provider.restrictions)) {
            setMessage(`${provider.name} execution restrictions: ${restrictionStatus(provider.restrictions)}.`)
          }
        }
      }
      setView(next)
      setLoadError('')
      return true
    } catch {
      if (!quiet) setLoadError(failure(0))
      return false
    }
  }

  useEffect(() => { void load() }, [])

  const pending = view?.providers.some(provider => provider.status === 'sign_in_pending'
    || (provider.restrictions.verifying && !busy[provider.key]))
  useEffect(() => {
    if (!pending) return
    const timer = setInterval(() => void load(true, true), 2000)
    return () => clearInterval(timer)
  }, [pending])

  useEffect(() => { current.current = view }, [view])

  useEffect(() => {
    const key = refocus.current
    if (key && (document.activeElement === document.body || !document.activeElement?.isConnected)) {
      statusRefs.current[key]?.focus()
    }
    refocus.current = undefined
  }, [view, busy])

  async function act(provider: Provider, action: Action) {
    if (busy[provider.key]) return
    setBusy(current => ({ ...current, [provider.key]: action }))
    setMessage(`${provider.name}: ${busyLabels[action]}`)
    setProblem('')
    const requests: Record<Action, [string, string]> = {
      check: [`${endpoint}/${provider.key}/check`, 'POST'],
      login: [`${endpoint}/codex/login`, 'POST'],
      cancel: [`${endpoint}/codex/login/${encodeURIComponent(provider.login?.login_id ?? '')}`, 'DELETE'],
      logout: [`${endpoint}/codex/logout`, 'POST'],
      verify: [`${endpoint}/${provider.key}/verify`, 'POST'],
    }
    const [url, method] = requests[action]
    try {
      const response = await fetch(url, { method })
      if (response.ok) {
        setEtag(response.headers.get('ETag') ?? etag)
        const next: View = await response.json()
        setView(next)
        const updated = next.providers.find(item => item.key === provider.key)!
        setMessage(action === 'verify'
          ? `${provider.name} execution restrictions: ${restrictionStatus(updated.restrictions)}.`
          : `${provider.name}: ${statusLabels[updated.status]}.`)
      } else {
        await load(true)
        setMessage('')
        setProblem(response.status === 409 || response.status === 404
          ? `${provider.name} could not do that. Its status has been refreshed.` : failure(response.status))
      }
    } catch {
      setMessage('')
      setProblem(failure(0))
    } finally {
      refocus.current = provider.key
      setBusy(current => ({ ...current, [provider.key]: undefined }))
    }
  }

  async function choose(next: Key | null) {
    if (!view || saving || conflict || next === view.active_provider) return
    setSaving(true)
    setChoosing(next)
    setProblem('')
    setMessage('Saving the active provider…')
    try {
      const response = await fetch('/v1/agent/active-provider', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'If-Match': etag },
        body: JSON.stringify({ provider: next }),
      })
      if (response.status === 412) {
        setConflict(true)
        setMessage('')
        return
      }
      if (response.status === 409) {
        await load(true)
        setMessage('')
        setProblem(`${view.providers.find(p => p.key === next)?.name} cannot be made active because its latest check did not succeed.`)
        return
      }
      if (!response.ok) {
        setMessage('')
        setProblem(failure(response.status))
        return
      }
      setEtag(response.headers.get('ETag') ?? etag)
      const saved: View = await response.json()
      setView(saved)
      setMessage(`Active provider saved: ${saved.providers.find(p => p.key === saved.active_provider)?.name ?? 'None'}.`)
    } catch {
      setMessage('')
      setProblem(failure(0))
    } finally {
      setSaving(false)
      setChoosing(undefined)
    }
  }

  async function reloadAfterConflict() {
    if (await load()) {
      setConflict(false)
      setMessage('Current agent provider settings loaded.')
    }
  }

  const active = view?.providers.find(provider => provider.key === view.active_provider)
  const selected = choosing === undefined ? view?.active_provider : choosing
  return <section className="agent-providers" aria-labelledby="agent-providers-heading">
    <h2 id="agent-providers-heading">Agent providers</h2>
    <p>ResearchScribe can reach an agent through the Codex App Server or Claude. One provider is active at a time.</p>
    {loadError && <p role="alert">{loadError} <button className="secondary" type="button" onClick={() => void load()}>Retry loading agent providers</button></p>}
    {view && <>
      <fieldset className="active-provider" disabled={saving}>
        <legend>Active provider</legend>
        <div className="appearance-options">
          <label><input type="radio" name="active-provider" checked={selected === null}
            onChange={() => void choose(null)} />None</label>
          {view.providers.map(provider => {
            const available = provider.status === 'connected'
            return <label key={provider.key}>
              <input type="radio" name="active-provider" checked={selected === provider.key}
                disabled={!available} aria-describedby={available ? undefined : `${provider.key}-activation-help`}
                onChange={() => void choose(provider.key)} />{provider.name}
              {!available && <span id={`${provider.key}-activation-help`} className="provider-hint">(needs a successful check)</span>}
            </label>
          })}
        </div>
        <p className="agent-analysis">Agent analysis: {view.agent_analysis === 'available' && active
          ? <><strong>Available through {active.name}</strong> · restrictions verified {time(active.restrictions.verified_at)}</>
          : <><strong>Unavailable</strong>. {analysisReasons[view.agent_analysis_reason ?? ''] ?? ''}</>}
        </p>
        {active && view.active_available === false && <p className="settings-error">
          {active.name} is still the active provider but is unavailable: {statusLabels[active.status].toLowerCase()}. Check it again or choose another provider.
        </p>}
      </fieldset>
      {conflict && <div className="settings-error" role="alert">
        <p>Agent provider settings changed in another tab. Load the current settings before choosing again.</p>
        <button type="button" className="secondary" onClick={() => void reloadAfterConflict()}>Load current settings</button>
      </div>}
      <div className="provider-cards">
        {view.providers.map(provider => {
          const action = busy[provider.key]
          const link = provider.login ? safeLink(provider.login.auth_url) : undefined
          const checkLabel = provider.status === 'connection_lost' ? 'Reconnect'
            : provider.status === 'not_checked' ? 'Check' : 'Check again'
          return <article key={provider.key} className="provider-card" aria-labelledby={`${provider.key}-heading`}>
            <div className="provider-heading">
              <h3 id={`${provider.key}-heading`}>{provider.name}</h3>
              <span className={`provider-badge provider-${action ? 'checking' : provider.status}`}>
                {action ? busyLabels[action] : statusLabels[provider.status]}
              </span>
            </div>
            <p className="provider-status" tabIndex={-1} ref={element => { statusRefs.current[provider.key] = element }}>
              {explanation(provider)}
            </p>
            <dl>
              {details(provider).map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}
            </dl>
            {provider.status === 'sign_in_pending' && link && <p>
              <a href={link} target="_blank" rel="noopener noreferrer">Open the ChatGPT sign-in page</a> (opens in a new tab)
            </p>}
            <div className="project-actions">
              {provider.status === 'sign_in_pending'
                ? <button key="cancel" type="button" className="secondary" aria-disabled={Boolean(action)} onClick={() => void act(provider, 'cancel')}>Cancel sign-in</button>
                : <button key="check" type="button" className="secondary" aria-disabled={Boolean(action)} onClick={() => void act(provider, 'check')}>{checkLabel}</button>}
              {provider.key === 'codex' && provider.status === 'signed_out' &&
                <button type="button" aria-disabled={Boolean(action)} onClick={() => void act(provider, 'login')}>Sign in with ChatGPT</button>}
              {provider.key === 'codex' && provider.status === 'connected' &&
                <button type="button" className="secondary" aria-disabled={Boolean(action)} onClick={() => void act(provider, 'logout')}>Sign out</button>}
            </div>
            <section className="restrictions" aria-labelledby={`${provider.key}-restrictions-heading`}>
              <div className="provider-heading">
                <h4 id={`${provider.key}-restrictions-heading`}>Execution restrictions</h4>
                <span className={`restriction-badge restrictions-${action === 'verify' || provider.restrictions.verifying ? 'checking'
                  : provider.restrictions.status === 'verified' && !provider.restrictions.applies ? 'outdated' : provider.restrictions.status}`}>
                  {action === 'verify' || provider.restrictions.verifying ? 'Verifying…' : restrictionStatus(provider.restrictions)}
                </span>
              </div>
              <RestrictionList provider={provider} />
              {provider.restrictions.verified_at && <p className="provider-hint">
                {provider.restrictions.status === 'verified' ? 'Verified' : 'Last verification'} {time(provider.restrictions.verified_at)}
                {provider.restrictions.verified_version && ` for ${provider.key === 'codex' ? 'Codex' : 'Anthropic Python SDK'} ${provider.restrictions.verified_version}`}
              </p>}
              <div className="project-actions">
                <button key="verify" type="button" className="secondary"
                  aria-disabled={Boolean(action) || provider.status !== 'connected'}
                  aria-describedby={`${provider.key}-verify-help`}
                  onClick={() => { if (provider.status === 'connected') void act(provider, 'verify') }}>Verify execution restrictions</button>
              </div>
              <p id={`${provider.key}-verify-help`} className="provider-hint">
                {provider.status !== 'connected' ? 'Available once the provider is connected. ' : ''}
                The proof sends one short request with no project material. It counts toward your {provider.key === 'codex' ? 'ChatGPT plan' : 'Claude Console'} usage.
              </p>
            </section>
          </article>
        })}
      </div>
      <p className="provider-note">Checking contacts the provider for account and model details. No project material is sent. There is no setting that turns agent analysis on without verified restrictions.</p>
    </>}
    {problem && <p className="settings-error" role="alert">{problem}</p>}
    <p role="status">{view || loadError ? message : 'Loading agent providers…'}</p>
  </section>
}
