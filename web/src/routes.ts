export type WorkspaceRoute =
  | { kind: 'welcome' }
  | { kind: 'project'; id: string; home: string; atHome: boolean }
  | { kind: 'unavailable' }

export function projectHome(id: string) {
  return `#/projects/${encodeURIComponent(id)}`
}

export function readWorkspaceRoute(): WorkspaceRoute {
  const hash = window.location.hash
  if (hash === '' || hash === '#' || hash === '#/') return { kind: 'welcome' }

  const match = /^#\/projects\/([^/]+)(\/.*)?$/.exec(hash)
  if (!match) return { kind: 'unavailable' }
  try {
    const id = decodeURIComponent(match[1])
    return { kind: 'project', id, home: projectHome(id), atHome: !match[2] || match[2] === '/' }
  } catch {
    return { kind: 'unavailable' }
  }
}
