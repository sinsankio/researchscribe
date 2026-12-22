export type WorkspaceRoute =
  | { kind: 'welcome' }
  | { kind: 'settings' }
  | { kind: 'project'; id: string; home: string; section: 'home' | 'settings' | 'unavailable' }
  | { kind: 'unavailable' }

export function projectHome(id: string) {
  return `#/projects/${encodeURIComponent(id)}`
}

export function readWorkspaceRoute(): WorkspaceRoute {
  const hash = window.location.hash
  if (hash === '' || hash === '#' || hash === '#/') return { kind: 'welcome' }
  if (hash === '#/settings' || hash === '#/settings/') return { kind: 'settings' }

  const match = /^#\/projects\/([^/]+)(\/.*)?$/.exec(hash)
  if (!match) return { kind: 'unavailable' }
  try {
    const id = decodeURIComponent(match[1])
    const path = match[2]?.replace(/\/$/, '')
    const section = !path ? 'home' : path === '/settings' ? 'settings' : 'unavailable'
    return { kind: 'project', id, home: projectHome(id), section }
  } catch {
    return { kind: 'unavailable' }
  }
}
