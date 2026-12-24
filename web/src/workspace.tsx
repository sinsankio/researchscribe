import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'

type ProjectNavigation = { name: string; home: string; section: 'home' | 'settings' | 'phases' | 'approvals' | 'activity' | 'unavailable' }
const sectionLabels = { home: 'Project home', settings: 'Settings', phases: 'Phases', approvals: 'Approvals', activity: 'Activity', unavailable: 'Section unavailable' }

export function Workspace({ children, storage, project, openPicker, settings }: {
  children: ReactNode
  storage: 'Ready' | 'Unavailable' | 'Unconfirmed'
  project?: ProjectNavigation
  openPicker?: (trigger: HTMLElement) => void
  settings?: 'available' | 'current'
}) {
  const access = useRef<HTMLDialogElement>(null)
  const menu = useRef<HTMLDialogElement>(null)
  const menuTrigger = useRef<HTMLButtonElement>(null)
  const detailsLabel = project ? 'Research access' : 'Workspace details'
  const folderStatus = 'No folder selected'
  const activeHome = project?.home

  useEffect(() => {
    menu.current?.close()
    access.current?.close()
  }, [activeHome])

  const details = <><h2>{detailsLabel}</h2>
    <dl>
      {!project && <><dt>Local storage</dt><dd>{storage}</dd></>}
      <dt>Research folder</dt><dd>{folderStatus}</dd>
      {project && <><dt>Project execution</dt><dd>Disabled</dd></>}
    </dl>
  </>

  function projectLinks(compact: boolean) {
    if (!project || !openPicker) return null
    return <nav className="workspace-nav" aria-label="Workspace navigation">
      <a href={project.home} aria-current={project.section === 'home' ? 'page' : undefined}
        onClick={() => { if (compact) menu.current?.close() }}>Project home</a>
      <a href={project.home + '/phases'} aria-current={project.section === 'phases' ? 'page' : undefined}
        onClick={() => { if (compact) menu.current?.close() }}>Phases</a>
      <a href={project.home + '/approvals'} aria-current={project.section === 'approvals' ? 'page' : undefined}
        onClick={() => { if (compact) menu.current?.close() }}>Approvals</a>
      <a href={project.home + '/activity'} aria-current={project.section === 'activity' ? 'page' : undefined}
        onClick={() => { if (compact) menu.current?.close() }}>Activity</a>
      <a href={project.home + '/settings'} aria-current={project.section === 'settings' ? 'page' : undefined}
        onClick={() => { if (compact) menu.current?.close() }}>Settings</a>
      <button className="secondary" onClick={event => {
        const trigger = compact ? menuTrigger.current : event.currentTarget
        if (compact) menu.current?.close()
        if (trigger) openPicker(trigger)
      }}>Open saved project</button>
    </nav>
  }

  return <div className="shell">
    <header>
      <a className="brand" href="#/" aria-label="ResearchScribe home"><b>RS</b><strong>ResearchScribe</strong></a>
      <div className="breadcrumb" role="group" aria-label="Current location">
        {project
          ? <><span>{project.name}</span><span aria-hidden="true"> / </span><span>{sectionLabels[project.section]}</span></>
          : 'ResearchScribe workspace'}
      </div>
      <small>{folderStatus}</small>
      {!project && settings && <a href="#/settings" className="workspace-settings"
        aria-current={settings === 'current' ? 'page' : undefined}>Settings</a>}
      {project && <button className="workspace-menu-toggle secondary" ref={menuTrigger} aria-haspopup="dialog"
        onClick={() => menu.current?.showModal()}>Menu</button>}
    </header>
    <aside>{project ? projectLinks(false) : <small>Project execution<br/>Disabled</small>}</aside>
    <main>
      {children}
      <button className="details" onClick={() => access.current?.showModal()}>{detailsLabel}</button>
    </main>
    <section className="inspector">{details}</section>
    <dialog ref={access} aria-label={detailsLabel}>{details}<button onClick={() => access.current?.close()}>Close</button></dialog>
    {project && <dialog ref={menu} className="workspace-menu" aria-labelledby="workspace-menu-title">
      <h2 id="workspace-menu-title">Workspace menu</h2>
      {projectLinks(true)}
      <button onClick={() => menu.current?.close()}>Close</button>
    </dialog>}
  </div>
}
