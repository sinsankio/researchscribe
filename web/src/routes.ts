export type WorkspaceRoute =
  | { kind: 'welcome' }
  | { kind: 'settings' }
  | { kind: 'project'; id: string; home: string; section: 'home' | 'settings' | 'phases' | 'approvals' | 'activity' | 'unavailable'; phaseKey?: string; reviewId?: string; history?: boolean; revision?: string; compare?: string }
  | { kind: 'unavailable' }

export function projectHome(id: string) {
  return `#/projects/${encodeURIComponent(id)}`
}

export function readWorkspaceRoute(): WorkspaceRoute {
  const hash = window.location.hash
  if (hash === '' || hash === '#' || hash === '#/') return { kind: 'welcome' }
  if (hash === '#/settings' || hash === '#/settings/') return { kind: 'settings' }

  const [pathHash, query = ''] = hash.split('?')
  const match = /^#\/projects\/([^/]+)(\/.*)?$/.exec(pathHash)
  if (!match) return { kind: 'unavailable' }
  try {
    const id = decodeURIComponent(match[1])
    const path = match[2]?.replace(/\/$/, '')
    const approvalsPath = path?.match(/^\/approvals(?:\/([^/]+)(\/history)?)?$/)
    if (approvalsPath) {
      const reviewId = approvalsPath[1] ? decodeURIComponent(approvalsPath[1]) : undefined
      const params = new URLSearchParams(query)
      return { kind: 'project', id, home: projectHome(id), section: 'approvals', reviewId,
        history: Boolean(approvalsPath[2]), revision: params.get('revision') ?? undefined,
        compare: params.get('compare') ?? undefined }
    }
    const phasePath = path?.match(/^\/phases(?:\/([^/]+))?$/)
    if (phasePath) {
      const phaseKey = phasePath[1] ? decodeURIComponent(phasePath[1]) : undefined
      return { kind: 'project', id, home: projectHome(id), section: 'phases', phaseKey }
    }
    const section = !path ? 'home' : path === '/settings' ? 'settings' : path === '/activity' ? 'activity' : 'unavailable'
    return { kind: 'project', id, home: projectHome(id), section }
  } catch {
    return { kind: 'unavailable' }
  }
}
