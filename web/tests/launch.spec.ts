import { test, expect } from '@playwright/test'
import { execFileSync, spawn } from 'node:child_process'
import { mkdtemp, mkdir, writeFile, unlink, rename, rm, copyFile, chmod, readFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import type { AddressInfo } from 'node:net'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { once } from 'node:events'
import { createInterface } from 'node:readline'

test.use({ channel: process.env.CHROME_CHANNEL || undefined })

// Browser tests that need the kernel boundary run the stand-in Codex under a real Landlock policy.
const landlockSupported = (() => {
  try {
    return execFileSync('./.venv/bin/python', ['-c', 'from app.adapters.agents import landlock; print(landlock.supported())'],
      { cwd: path.resolve(__dirname, '../..'), encoding: 'utf8' }).trim() === 'True'
  } catch { return false }
})()

function start(storage: string, extra: Record<string, string> = {}, kernel = false) {
  const env: Record<string, string | undefined> = { ...process.env, RESEARCHSCRIBE_DATA_DIR: storage, ...extra }
  if (Object.keys(extra).length) {
    for (const name of Object.keys(env)) if (name.startsWith('ANTHROPIC_') && !(name in extra)) delete env[name]
  }
  const [program, args] = kernel
    ? ['./.venv/bin/python', ['tests/bootstrap/stand_in_launcher.py', '--no-browser']]
    : ['./.venv/bin/researchscribe', ['--no-browser']]
  const server = spawn(program, args, {
    cwd: path.resolve(__dirname, '../..'),
    env
  })
  const stopped = once(server, 'exit')
  async function link() {
    for await (const line of createInterface({ input: server.stdout })) {
      if (line.includes('/launch?')) {
        return line.slice(line.indexOf('http://'))
      }
    }
    throw new Error('Launcher did not provide a browser link')
  }
  return { link, stop: async () => { server.kill('SIGINT'); await stopped } }
}

test('launch, diagnose storage, recover, resize and stop', async ({ page, request }) => {
  const temp = await mkdtemp(path.join(tmpdir(), 'rs-test-'))
  const storage = path.join(temp, 'data')
  await writeFile(storage, 'file occupying the directory location')
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    expect((await request.get(origin + '/api/health')).status()).toBe(401)
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(link)
    await expect(page).toHaveURL(origin + '/')
    await expect(page.getByText('Local storage unavailable')).toBeVisible()
    await unlink(storage)
    await page.getByRole('button', { name: 'Retry' }).click()
    await expect(page.getByText('Local workspace ready')).toBeVisible()
    await page.reload()
    await expect(page.getByText('Local workspace ready')).toBeVisible()
    expect((await request.get(link)).status()).toBe(401)
    expect((await page.request.get(origin + '/api/health', {headers: {Origin: 'https://example.invalid'}})).status()).toBe(403)
    await page.setViewportSize({ width: 1000, height: 768 })
    const trigger = page.getByRole('button', { name: 'Workspace details' })
    await trigger.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('dialog')).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(trigger).toBeFocused()
    await page.setViewportSize({ width: 390, height: 844 })
    await expect(page.getByRole('heading', { name: 'Workspace details' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  } finally {
    await application.stop()
    await rm(temp, {recursive: true, force: true})
  }
})

test('create both kinds of project, recover a save and reopen after restart', async ({ page }) => {
  const temp = await mkdtemp(path.join(tmpdir(), 'rs-project-test-'))
  const storage = path.join(temp, 'data')
  let application = start(storage)
  try {
    await page.goto(await application.link())
    const save = page.getByRole('button', { name: 'Create project' })
    const name = page.getByLabel('Project name')
    await save.click()
    await expect(page.getByText('Enter a project name.')).toBeVisible()
    await expect(page.getByText('Choose a starting point.', { exact: true })).toBeVisible()
    await name.fill('a'.repeat(121))
    await save.click()
    await expect(page.getByText('Use 120 characters or fewer.')).toBeVisible()
    await name.fill(' Orchard ')
    await page.getByRole('radio', { name: /Connect an ongoing project/ }).check()

    await rename(storage, storage + '-backup')
    await writeFile(storage, 'blocked storage')
    await save.click()
    await expect(page.getByText('Local storage is unavailable. Restore access and try again.')).toBeVisible()
    await expect(name).toHaveValue(' Orchard ')
    await unlink(storage)
    await rename(storage + '-backup', storage)

    await page.route('**/v1/projects', async route => {
      // Commit the real save, then simulate losing the response to the browser.
      const response = await route.fetch()
      expect(response.status()).toBe(201)
      await route.abort()
    }, { times: 1 })
    await save.click()
    await expect(page.getByText('Could not confirm the save. Try again.')).toBeVisible()
    await save.click()
    await expect(page.getByRole('heading', { name: 'Orchard' })).toBeVisible()
    await expect(page.getByText('Connect an ongoing project', { exact: true })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Orchard' })).toBeVisible()

    await page.getByRole('link', { name: 'Create another project' }).click()
    await expect(name).toBeFocused()
    await page.setViewportSize({ width: 390, height: 844 })
    await name.fill('New study')
    const question = page.getByRole('radio', { name: /Begin with a question/ })
    await question.focus()
    await page.keyboard.press('Space')
    await save.click()
    await expect(page.getByRole('heading', { name: 'New study' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)

    await application.stop()
    application = start(storage)
    await page.goto(await application.link())
    const open = page.getByRole('button', { name: 'Open saved project' })
    await open.focus()
    await page.keyboard.press('Enter')
    const picker = page.getByRole('dialog', { name: 'Open saved project' })
    await expect(picker).toBeVisible()
    await expect(picker.getByRole('button', { name: /Orchard/ })).toHaveCount(1)
    await expect(picker.getByRole('button', { name: /New study/ })).toHaveCount(1)
    await page.keyboard.press('Escape')
    await expect(open).toBeFocused()
    await open.click()
    await picker.getByRole('button', { name: /Orchard/ }).click()
    await expect(page.getByRole('heading', { name: 'Orchard' })).toBeFocused()
  } finally {
    await application.stop()
    await rm(temp, { recursive: true, force: true })
  }
})

test('dashboard switches saved projects, follows history and recovers failed reads', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-dashboard-test-'))
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(link)
    const [ongoing, question] = await Promise.all(['ongoing', 'question'].map(async entryMode => {
      const response = await page.request.post(origin + '/v1/projects', {
        data: { name: 'Orchard', entry_mode: entryMode },
        headers: { Origin: origin, 'Idempotency-Key': entryMode },
      })
      expect(response.status()).toBe(201)
      return response.json()
    }))

    const ongoingUrl = origin + '/#/projects/' + ongoing.id
    const questionUrl = origin + '/#/projects/' + question.id
    await page.goto(ongoingUrl)
    const dashboard = page.getByRole('region', { name: 'Project details' })
    const access = page.locator('.inspector')
    await expect(dashboard.getByText('Connect an ongoing project')).toBeVisible()
    await expect(dashboard.locator('time')).toHaveAttribute('datetime', ongoing.created_at)
    await expect(access.getByText('No folder selected')).toBeVisible()
    await expect(access.getByText('Disabled', { exact: true })).toBeVisible()

    const open = page.getByRole('button', { name: 'Open saved project' })
    await open.focus()
    await page.keyboard.press('Enter')
    const picker = page.getByRole('dialog', { name: 'Open saved project' })
    const current = picker.getByRole('button', { name: /Orchard.*Connect an ongoing project/ })
    await expect(current).toHaveAttribute('aria-current', 'true')
    await page.keyboard.press('Escape')
    await expect(open).toBeFocused()
    await open.click()

    await page.route(url => url.pathname === '/v1/projects/' + question.id, route => route.abort(), { times: 1 })
    await picker.getByRole('button', { name: /Orchard.*Begin with a question/ }).click()
    await expect(page).toHaveURL(questionUrl)
    await expect(dashboard).toBeHidden()
    await expect(page.getByRole('alert')).toContainText('Could not open the project')
    await page.getByRole('button', { name: 'Retry opening project' }).click()
    await expect(dashboard.getByText('Begin with a question')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Orchard' })).toBeFocused()

    await page.goBack()
    await expect(page).toHaveURL(ongoingUrl)
    await expect(dashboard.getByText('Connect an ongoing project')).toBeVisible()
    await page.goForward()
    await expect(page).toHaveURL(questionUrl)
    await expect(dashboard.getByText('Begin with a question')).toBeVisible()
    await page.reload()
    await expect(dashboard.getByText('Begin with a question')).toBeVisible()

    await page.setViewportSize({ width: 1000, height: 768 })
    const accessButton = page.getByRole('button', { name: 'Research access' })
    await accessButton.click()
    const accessDrawer = page.getByRole('dialog', { name: 'Research access' })
    await expect(accessDrawer.getByText('No folder selected')).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(accessButton).toBeFocused()
    await page.setViewportSize({ width: 390, height: 844 })
    await expect(access.getByText('No folder selected')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)

    await page.route(url => url.pathname === '/v1/projects/' + question.id, route =>
      route.fulfill({ status: 401 }), { times: 1 })
    await page.reload()
    await expect(page.getByRole('alert')).toContainText('Restart ResearchScribe')
    await expect(page.getByRole('button', { name: 'Retry opening project' })).toHaveCount(0)
    await page.goto(origin + '/#/projects/missing')
    await expect(page.getByRole('alert')).toContainText('This project could not be found.')
    await page.getByRole('link', { name: 'Back to welcome' }).click()
    await expect(page.getByLabel('Project name')).toBeFocused()
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

test('workspace navigation preserves context and restores focus at compact widths', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-navigation-test-'))
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    const longName = 'Field study ' + 'LongName'.repeat(12)
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(link)
    const [orchard, field] = await Promise.all(['Orchard', longName].map(async name => {
      const response = await page.request.post(origin + '/v1/projects', {
        data: { name, entry_mode: 'ongoing' },
        headers: { Origin: origin, 'Idempotency-Key': name },
      })
      expect(response.status()).toBe(201)
      return response.json()
    }))
    const orchardUrl = origin + '/#/projects/' + orchard.id
    const fieldUrl = origin + '/#/projects/' + field.id
    await page.goto(orchardUrl)
    const location = page.getByRole('group', { name: 'Current location' })
    const rail = page.getByRole('navigation', { name: 'Workspace navigation' })
    await expect(location).toHaveText('Orchard / Project home')
    await expect(rail.getByRole('link', { name: 'Project home' })).toHaveAttribute('aria-current', 'page')
    await rail.getByRole('button', { name: 'Open saved project' }).click()
    const picker = page.getByRole('dialog', { name: 'Open saved project' })
    await picker.getByRole('button', { name: new RegExp(longName) }).click()
    await expect(page).toHaveURL(fieldUrl)
    await expect(location).toContainText(longName)
    await expect(page.getByRole('heading', { name: longName })).toBeFocused()

    await page.goBack()
    await expect(location).toHaveText('Orchard / Project home')
    await page.goForward()
    await page.reload()
    await expect(location).toContainText(longName)
    await expect(rail.getByRole('link', { name: 'Project home' })).toHaveAttribute('aria-current', 'page')

    for (const width of [1000, 320]) {
      await page.setViewportSize({ width, height: 800 })
      const menuTrigger = page.getByRole('button', { name: 'Menu' })
      const menu = page.getByRole('dialog', { name: 'Workspace menu' })
      await menuTrigger.focus()
      await page.keyboard.press('Enter')
      await expect(menu.getByRole('link', { name: 'Project home' })).toHaveAttribute('aria-current', 'page')
      await page.keyboard.press('Escape')
      await expect(menuTrigger).toBeFocused()
      await page.keyboard.press('Enter')
      await menu.getByRole('button', { name: 'Open saved project' }).focus()
      await page.keyboard.press('Enter')
      await expect(menu).toBeHidden()
      await expect(picker).toBeVisible()
      await page.keyboard.press('Escape')
      await expect(menuTrigger).toBeFocused()
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }

    await page.goto(fieldUrl + '/requirements')
    await expect(location).toContainText('Section unavailable')
    await expect(location).toContainText(longName)
    await page.getByRole('link', { name: 'Back to project home' }).click()
    await expect(page).toHaveURL(fieldUrl)
    await expect(page.getByRole('heading', { name: longName })).toBeFocused()

    await page.getByRole('link', { name: 'ResearchScribe home' }).click()
    const name = page.getByLabel('Project name')
    await name.fill('Unsaved field notes')
    const question = page.getByRole('radio', { name: /Begin with a question/ })
    await question.check()
    const welcomePicker = page.getByRole('button', { name: 'Open saved project' })
    await welcomePicker.click()
    await expect(picker).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(welcomePicker).toBeFocused()
    await expect(name).toHaveValue('Unsaved field notes')
    await expect(question).toBeChecked()
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

test('application settings apply across projects and recover stale or failed saves', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-settings-test-'))
  let application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto(link)
    const openSettings = page.getByRole('link', { name: 'Settings', exact: true })
    await openSettings.click()
    const system = page.getByRole('radio', { name: 'System' })
    const dark = page.getByRole('radio', { name: 'Dark' })
    const autoOpen = page.getByRole('checkbox', { name: 'Open the browser when ResearchScribe starts' })
    const saveSettings = page.getByRole('button', { name: 'Save settings' })
    const root = page.locator('html')
    await expect(system).toBeChecked()
    await expect(autoOpen).toBeChecked()
    await expect(saveSettings).toBeDisabled()
    const lightBackground = await root.evaluate(node => getComputedStyle(node).backgroundColor)
    const other = await page.context().newPage()
    await other.goto(origin + '/#/settings')
    await expect(other.getByRole('radio', { name: 'System' })).toBeChecked()
    await other.getByRole('radio', { name: 'Light' }).check()

    await dark.check()
    await autoOpen.uncheck()
    await expect(root).toHaveAttribute('data-appearance', 'system')
    const original = storage + '-backup'
    await rename(storage, original)
    await writeFile(storage, 'blocked storage')
    await saveSettings.click()
    await expect(page.locator('.settings-form [role="alert"]')).toContainText('Local storage is unavailable')
    await expect(dark).toBeChecked()
    await expect(autoOpen).not.toBeChecked()
    await unlink(storage)
    await rename(original, storage)
    await saveSettings.click()
    await expect(page.locator('.settings-page > [role="status"]')).toHaveText('Settings saved.')
    await expect(root).toHaveAttribute('data-appearance', 'dark')
    const darkBackground = await root.evaluate(node => getComputedStyle(node).backgroundColor)
    expect(lightBackground).not.toBe(darkBackground)

    await other.getByRole('button', { name: 'Save settings' }).click()
    await expect(other.locator('.settings-form [role="alert"]')).toContainText('Settings changed in another tab.')
    await expect(other.getByRole('radio', { name: 'Light' })).toBeChecked()
    await other.getByRole('button', { name: 'Load saved settings' }).click()
    await expect(other.getByRole('radio', { name: 'Dark' })).toBeChecked()
    await other.close()

    await page.getByRole('link', { name: 'ResearchScribe home' }).click()
    await page.getByLabel('Project name').fill('Orchard')
    await page.getByRole('radio', { name: /Connect an ongoing project/ }).check()
    await page.getByRole('button', { name: 'Create project' }).click()
    await expect(page.getByRole('heading', { name: 'Orchard' })).toBeVisible()
    const dashboardUrl = page.url()
    await page.setViewportSize({ width: 390, height: 844 })
    await page.getByRole('button', { name: 'Menu' }).click()
    const menu = page.getByRole('dialog', { name: 'Workspace menu' })
    await menu.getByRole('link', { name: 'Settings' }).click()
    await expect(page).toHaveURL(dashboardUrl + '/settings')
    await expect(page.getByRole('heading', { name: 'Settings', exact: true })).toBeFocused()
    await expect(dark).toBeChecked()
    await page.getByRole('button', { name: 'Menu' }).click()
    await expect(menu.getByRole('link', { name: 'Settings' })).toHaveAttribute('aria-current', 'page')
    await menu.getByRole('link', { name: 'Project home' }).click()
    await expect(page).toHaveURL(dashboardUrl)

    await application.stop()
    application = start(storage)
    const restartLink = await application.link()
    await page.goto(restartLink)
    await page.getByRole('link', { name: 'Settings', exact: true }).click()
    await expect(dark).toBeChecked()
    await expect(autoOpen).not.toBeChecked()
    await system.focus()
    await page.keyboard.press('Space')
    await saveSettings.click()
    await expect(root).toHaveAttribute('data-appearance', 'system')
    await page.emulateMedia({ colorScheme: 'dark' })
    await expect.poll(() => root.evaluate(node => getComputedStyle(node).backgroundColor)).toBe(darkBackground)
    await page.emulateMedia({ colorScheme: 'light' })
    await expect.poll(() => root.evaluate(node => getComputedStyle(node).backgroundColor)).toBe(lightBackground)
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

test('initializes only one project and survives a failed save, retry and restart', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-workflow-test-'))
  let application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(link)
    const [orchard, newStudy] = await Promise.all(['ongoing', 'question'].map(async entryMode => {
      const response = await page.request.post(origin + '/v1/projects', {
        data: { name: entryMode === 'ongoing' ? 'Orchard' : 'New study', entry_mode: entryMode },
        headers: { Origin: origin, 'Idempotency-Key': entryMode },
      })
      expect(response.status()).toBe(201)
      return response.json()
    }))
    const orchardPath = '/#/projects/' + orchard.id
    const workflowPath = '/v1/projects/' + orchard.id + '/workflow'
    await page.goto(origin + orchardPath)
    const card = page.getByRole('region', { name: 'Workflow' })
    const initialize = card.getByRole('button', { name: 'Initialize workflow' })
    const retry = card.getByRole('button', { name: 'Retry initialization' })
    await expect(card.getByRole('status')).toHaveText('Not initialized')
    const other = await page.context().newPage()
    await other.goto(origin + orchardPath)
    await expect(other.getByRole('region', { name: 'Workflow' }).getByRole('status')).toHaveText('Not initialized')

    const backup = storage + '-backup'
    await rename(storage, backup)
    await writeFile(storage, 'blocked storage')
    await initialize.click()
    await expect(card.getByRole('alert')).toContainText('Restore access to local storage')
    await unlink(storage)
    await rename(backup, storage)
    expect((await (await page.request.get(origin + workflowPath)).json()).state).toBe('not_initialized')

    let releaseResponse: () => void = () => {}
    const loseResponse = new Promise<void>(resolve => { releaseResponse = resolve })
    await page.route(url => url.pathname === workflowPath, async route => {
      expect((await route.fetch()).status()).toBe(201)
      await loseResponse
      await route.abort()
    }, { times: 1 })
    try {
      await retry.focus()
      await page.keyboard.press('Enter')
      await expect(card.getByRole('status')).toHaveText('Initializing workflow…')
      await expect(initialize).toBeDisabled()
      await other.getByRole('button', { name: 'Initialize workflow' }).click()
      await expect(other.getByRole('region', { name: 'Workflow' }).getByRole('status')).toHaveText('Initialized')
    } finally {
      releaseResponse()
    }
    await expect(card.getByRole('alert')).toContainText('Could not confirm workflow initialization.')
    await retry.click()
    await expect(card.getByRole('status')).toHaveText('Initialized')
    await expect(card.getByRole('heading', { name: 'Workflow' })).toBeFocused()
    await expect(card.getByRole('listitem')).toHaveText([
      'Set requirements', 'Select sources', 'Research', 'Plan the argument',
      'Draft and revise', 'Verify', 'Release',
    ])
    await expect(card.getByText('Choose a document target', { exact: false })).toBeVisible()
    const saved = await (await page.request.get(origin + workflowPath)).json()
    await other.close()
    await page.reload()
    await expect(card.getByRole('status')).toHaveText('Initialized')

    await application.stop()
    application = start(storage)
    const restartLink = await application.link()
    const restarted = new URL(restartLink).origin
    await page.goto(restartLink)
    await page.goto(restarted + orchardPath)
    await page.setViewportSize({ width: 390, height: 844 })
    await expect(card.getByRole('status')).toHaveText('Initialized')
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    expect(await (await page.request.get(restarted + workflowPath)).json()).toEqual(saved)

    await page.route(url => url.pathname === '/v1/projects/' + newStudy.id + '/workflow',
      route => route.abort(), { times: 1 })
    await page.goto(restarted + '/#/projects/' + newStudy.id)
    await expect(card.getByRole('alert')).toContainText('Could not load the workflow.')
    await card.getByRole('button', { name: 'Retry loading workflow' }).click()
    await expect(card.getByRole('status')).toHaveText('Not initialized')
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

test('phases show the saved order, prerequisite details and recovery routes', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-phases-test-'))
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(link)
    const [orchard, other] = await Promise.all(['Orchard', 'New study'].map(async name => {
      const response = await page.request.post(origin + '/v1/projects', {
        data: { name, entry_mode: 'ongoing' },
        headers: { Origin: origin, 'Idempotency-Key': name },
      })
      expect(response.status()).toBe(201)
      return response.json()
    }))
    const home = origin + '/#/projects/' + orchard.id
    const phases = home + '/phases'
    await page.goto(phases)
    await expect(page.getByText("Initialize this project's workflow to view its phases.")).toBeVisible()
    await page.getByRole('link', { name: 'Go to project home' }).click()
    await page.getByRole('button', { name: 'Initialize workflow' }).click()
    await page.getByRole('link', { name: 'View phases' }).click()
    await expect(page.getByRole('heading', { name: 'Awaiting document target' })).toBeVisible()
    const rows = page.locator('.phase-list li')
    await expect(rows.locator('strong')).toHaveText([
      'Set requirements', 'Select sources', 'Research', 'Plan the argument', 'Draft and revise', 'Verify', 'Release',
    ])
    await expect(rows.locator('a > span')).toHaveText([
      'Select a document target', 'Requirements approved', 'Sources and assessment approved',
      'Research package approved', 'Argument plan approved', 'Assembled manuscript approved', 'Verification approved',
    ], { useInnerText: true })
    const rail = page.getByRole('navigation', { name: 'Workspace navigation' })
    await expect(rail.getByRole('link', { name: 'Phases' })).toHaveAttribute('aria-current', 'page')

    const selectSources = page.getByRole('link', { name: /Select sources/ })
    await selectSources.focus()
    await page.keyboard.press('Enter')
    await expect(page).toHaveURL(phases + '/sources')
    await expect(page.getByRole('heading', { name: 'Select sources' })).toBeFocused()
    await expect(page.getByText('Review and approve the source scope.')).toBeVisible()
    await expect(page.getByText(/Confirm the research assessment/)).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Select sources' })).toBeFocused()
    await page.goBack()
    await expect(rows).toHaveCount(7)
    await page.goForward()
    await expect(page.getByRole('heading', { name: 'Select sources' })).toBeVisible()

    await page.goto(phases + '/unknown')
    await expect(page.getByRole('heading', { name: 'Phase unavailable' })).toBeVisible()
    await page.getByRole('link', { name: 'Back to phases' }).click()
    await expect(rows).toHaveCount(7)
    await page.setViewportSize({ width: 390, height: 844 })
    const menu = page.getByRole('button', { name: 'Menu' })
    await menu.focus()
    await page.keyboard.press('Enter')
    const drawer = page.getByRole('dialog', { name: 'Workspace menu' })
    await expect(drawer.getByRole('link', { name: 'Phases' })).toHaveAttribute('aria-current', 'page')
    await drawer.getByRole('link', { name: 'Phases' }).focus()
    await page.keyboard.press('Enter')
    await expect(drawer).toBeHidden()
    await expect(rows).toHaveCount(7)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)

    const otherUrl = origin + '/#/projects/' + other.id + '/phases'
    await page.route(url => url.pathname === '/v1/projects/' + other.id + '/phases',
      route => route.abort(), { times: 1 })
    await page.goto(otherUrl)
    await expect(page.getByRole('alert')).toContainText('Could not load phases')
    await page.getByRole('button', { name: 'Retry loading phases' }).click()
    await expect(page.getByText("Initialize this project's workflow to view its phases.")).toBeVisible()
    await expect(page.getByRole('group', { name: 'Current location' })).toHaveText('New study / Phases')
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

test('approvals record the reviewed revision and recover stale tabs and lost responses', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-approvals-test-'))
  const sampleRoute = execFileSync('./.venv/bin/python',
    ['tests/bootstrap/seed_review_workspace.py', storage],
    { cwd: path.resolve(__dirname, '../..'), encoding: 'utf8' }).trim()
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(link)
    await page.goto(origin + sampleRoute)
    await expect(page.getByRole('heading', { name: 'Requirements brief (sample)' })).toBeFocused()
    await expect(page.getByText('Thesis · Set requirements · Revision 2')).toBeVisible()
    await expect(page.getByText(/Scope the thesis to transfer/)).toBeVisible()

    const other = await page.context().newPage()
    await other.goto(origin + sampleRoute)
    await other.getByRole('button', { name: 'Request changes' }).click()
    const competingFeedback = other.getByLabel('Feedback')
    await competingFeedback.fill('Keep these notes available.')

    await page.route('**/v1/reviews/*/decisions', async route => {
      const committed = await route.fetch()
      expect(committed.status()).toBe(201)
      await route.abort()
    }, { times: 1 })
    const approve = page.getByRole('button', { name: 'Approve revision 2' })
    await approve.click()
    await expect(page.getByRole('alert')).toContainText('Could not confirm the decision')
    await other.getByRole('button', { name: 'Submit change request' }).click()
    await expect(other.getByRole('alert')).toContainText('The review changed since you opened it')
    await expect(competingFeedback).toHaveValue('Keep these notes available.')
    await other.getByRole('button', { name: 'Load current review' }).click()
    await expect(other.getByRole('heading', { name: 'Approved', exact: true })).toBeVisible()
    await other.close()

    await approve.click()
    await expect(page.getByRole('heading', { name: 'Approved', exact: true })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Approved', exact: true })).toBeVisible()
    await page.getByRole('link', { name: 'Back to approvals' }).click()
    await page.getByRole('link', { name: /Paper brief/ }).click()
    await page.setViewportSize({ width: 390, height: 844 })
    const requestChanges = page.getByRole('button', { name: 'Request changes' })
    await requestChanges.focus()
    await page.keyboard.press('Enter')
    await page.getByRole('button', { name: 'Cancel' }).click()
    await expect(requestChanges).toBeFocused()
    await page.keyboard.press('Enter')
    const submit = page.getByRole('button', { name: 'Submit change request' })
    await submit.click()
    const feedback = page.getByLabel('Feedback')
    await expect(feedback).toBeFocused()
    await expect(page.getByRole('alert')).toContainText('Enter feedback')
    await feedback.fill('State which results belong in the paper.')
    await submit.click()
    await expect(page.getByRole('heading', { name: 'Changes requested' })).toBeVisible()
    await page.reload()
    await expect(page.getByText('State which results belong in the paper.')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)

    await page.getByRole('button', { name: 'Menu' }).click()
    const menu = page.getByRole('dialog', { name: 'Workspace menu' })
    await expect(menu.getByRole('link', { name: 'Approvals' })).toHaveAttribute('aria-current', 'page')
    await menu.getByRole('button', { name: 'Open saved project' }).click()
    await page.getByRole('dialog', { name: 'Open saved project' }).getByRole('button', { name: /Empty project/ }).click()
    await page.getByRole('heading', { name: 'Empty project (sample)' }).waitFor()
    await page.getByRole('button', { name: 'Menu' }).click()
    await menu.getByRole('link', { name: 'Approvals' }).click()
    await expect(page.getByText('No reviews yet.')).toBeVisible()
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

test('revision history compares saved versions and retains decision history', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-history-test-'))
  const sampleRoute = execFileSync('./.venv/bin/python',
    ['tests/bootstrap/seed_review_workspace.py', storage],
    { cwd: path.resolve(__dirname, '../..'), encoding: 'utf8' }).trim()
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.goto(link)
    await page.goto(origin + sampleRoute)
    await page.getByRole('link', { name: 'Revision history' }).click()
    const historyUrl = page.url()
    await expect(page.getByRole('heading', { name: 'Revision history' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Viewing revision 2' })).toBeVisible()
    await expect(page.getByText('Earlier version of the fictional Orchard thesis brief.')).toBeVisible()
    await expect(page.locator('.diff-added')).toContainText('Scope the thesis')
    await expect(page.locator('.diff-removed')).toContainText('Earlier version')
    await page.getByRole('link', { name: /Revision 1/ }).click()
    await expect(page.getByRole('heading', { name: 'Viewing revision 1' })).toBeVisible()
    await page.getByLabel('Compare with').selectOption('2')
    await page.getByRole('button', { name: 'Compare revisions' }).click()
    await expect(page).toHaveURL(/revision=1&compare=2/)
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Changes from revision 2 to revision 1' })).toBeVisible()
    await page.goBack()
    await expect(page).toHaveURL(/revision=1$/)
    await page.goto(historyUrl + '?revision=999')
    await expect(page.getByRole('alert')).toContainText('revision is unavailable')
    await page.getByRole('link', { name: 'Back to review' }).click()
    await page.getByRole('button', { name: 'Approve revision 2' }).click()
    await expect(page.getByRole('heading', { name: 'Approved', exact: true })).toBeVisible()
    await page.getByRole('link', { name: 'Revision history' }).click()
    await expect(page.getByText('Approved', { exact: true })).toBeVisible()
    await page.setViewportSize({ width: 390, height: 844 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

test('revision comparison handles changed inputs, identical snapshots and a single revision', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-history-comparison-'))
  const route = execFileSync('./.venv/bin/python',
    ['tests/bootstrap/seed_review_workspace.py', storage],
    { cwd: path.resolve(__dirname, '../..'), encoding: 'utf8' }).trim()
  const projectId = route.split('/')[3]
  execFileSync('./.venv/bin/python', ['-c', `
import sys
from pathlib import Path
from app.domain.reviews import submit_candidate
for _ in range(2):
    submit_candidate(Path(sys.argv[1]), project_id=sys.argv[2], target_key="thesis", target_label="Thesis",
                     phase_key="requirements", title="Requirements brief (sample)",
                     preview="Identical sample preview", inputs=("Changed sample input",))
`, storage, projectId], { cwd: path.resolve(__dirname, '../..') })
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.goto(link)
    await page.goto(origin + route + '/history')
    await expect(page.getByText('No content changes between these revisions.')).toBeVisible()
    await page.getByLabel('Compare with').selectOption('2')
    await page.getByRole('button', { name: 'Compare revisions' }).click()
    await expect(page.locator('.diff-added').filter({ hasText: 'Changed sample input' })).toBeVisible()
    await expect(page.locator('.diff-removed').filter({ hasText: 'Fictional Orchard study brief' })).toBeVisible()
    await page.getByRole('link', { name: 'Back to review' }).click()
    await page.getByRole('link', { name: 'Back to approvals' }).click()
    await page.getByRole('link', { name: /Paper brief/ }).click()
    await page.getByRole('link', { name: 'Revision history' }).click()
    await expect(page.getByText('Comparison is available when another revision is saved.')).toBeVisible()
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

function python(script: string, ...args: string[]) {
  execFileSync('./.venv/bin/python', ['-c', script, ...args], { cwd: path.resolve(__dirname, '../..') })
}
const submitSample = `
import sys
from pathlib import Path
from app.domain.reviews import submit_candidate
for index in range(int(sys.argv[3])):
    submit_candidate(Path(sys.argv[1]), project_id=sys.argv[2], target_key="paper", target_label="Paper",
                     phase_key="requirements", title="Paper brief (sample)",
                     preview=f"Fictional paper brief {index}", inputs=("Fictional input",))
`

test('activity follows live decisions, reconnects and reloads after a stream reset', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-activity-test-'))
  const sampleRoute = execFileSync('./.venv/bin/python',
    ['tests/bootstrap/seed_review_workspace.py', storage],
    { cwd: path.resolve(__dirname, '../..'), encoding: 'utf8' }).trim()
  const projectId = sampleRoute.split('/')[3]
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.addInitScript(() => {
      const Native = window.EventSource
      const opened: EventSource[] = []
      Object.assign(window, { __streams: opened })
      window.EventSource = class extends Native {
        constructor(url: string | URL, init?: EventSourceInit) { super(url, init); opened.push(this) }
      }
    })
    const dropStream = () => page.evaluate(() => {
      const stream = (window as unknown as { __streams: EventSource[] }).__streams.at(-1)!
      stream.dispatchEvent(new Event('error'))
    })
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(link)
    await page.goto(`${origin}/#/projects/${projectId}/activity`)
    await expect(page.getByRole('heading', { name: 'Activity', exact: true })).toBeFocused()
    const status = page.locator('.activity-connection')
    const entries = page.locator('.activity-list li')
    await expect(status).toHaveText('Live')
    await expect(page.getByRole('link', { name: 'Activity' })).toHaveAttribute('aria-current', 'page')
    await expect(page.getByText('3 reviews awaiting a decision')).toBeVisible()
    await expect(page.getByText('2 ready · 1 waiting on a prerequisite')).toBeVisible()
    await expect(entries).toHaveCount(6)
    await expect(page.getByText('Activity recording began with this upgrade')).toHaveCount(0)

    const other = await page.context().newPage()
    await other.goto(origin + sampleRoute)
    await other.getByRole('button', { name: 'Approve revision 2' }).click()
    await expect(other.getByRole('heading', { name: 'Approved', exact: true })).toBeVisible()
    await other.close()
    const approved = page.getByRole('link', { name: 'Open history: Requirements brief (sample) · Thesis · Revision 2 approved' })
    await expect(approved).toBeVisible()
    await expect(entries).toHaveCount(7)
    await expect(page.getByText('2 reviews awaiting a decision')).toBeVisible()
    await expect(page.getByText('2 ready · 0 waiting on a prerequisite')).toBeVisible()
    await expect(page.locator('[aria-live="polite"]')).toHaveText('1 new activity entry')

    const blockStream = (route: import('@playwright/test').Route) => route.abort()
    await page.route('**/events?*', blockStream)
    await dropStream()
    await expect(status).toHaveText('Reconnecting…')
    await expect(page.getByText('Showing the last loaded activity')).toBeVisible()
    await expect(entries).toHaveCount(7)
    python(submitSample, storage, projectId, '2')
    await expect(status).toHaveText('Connection unavailable', { timeout: 15000 })
    await expect(entries).toHaveCount(7)
    await page.unroute('**/events?*', blockStream)
    const reconnect = page.getByRole('button', { name: 'Reconnect' })
    await reconnect.focus()
    await page.keyboard.press('Enter')
    await expect(status).toBeFocused()
    await expect(status).toHaveText('Live', { timeout: 10000 })
    await expect(entries).toHaveCount(9)
    const sequences = await entries.evaluateAll(items => items.map(item => item.getAttribute('data-sequence')))
    expect(new Set(sequences).size).toBe(9)
    expect(sequences).toEqual(['9', '8', '7', '6', '5', '4', '3', '2', '1'])

    await page.route('**/events?*', route => route.fulfill({
      status: 200, contentType: 'text/event-stream', body: 'event: reset\ndata: {}\n\n' }), { times: 1 })
    await dropStream()
    await expect(page.locator('[aria-live="polite"]')).toHaveText('Activity reloaded', { timeout: 10000 })
    await expect(status).toHaveText('Live', { timeout: 10000 })
    await expect(entries).toHaveCount(9)
    expect(await page.evaluate(async url => (await fetch(url)).text(),
      `/v1/projects/${projectId}/events?after=999`)).toBe('event: reset\ndata: {}\n\n')

    await expect(page.getByRole('link', { name: 'Open review: Requirements brief (sample) · Thesis · Revision 2 submitted' }))
      .toHaveAttribute('href', new RegExp(`/approvals/${sampleRoute.split('/').at(-1)}$`))
    await page.getByRole('link', { name: 'Open revision: Requirements brief (sample) · Thesis · Revision 1 submitted' }).click()
    await expect(page).toHaveURL(/history\?revision=1$/)
    await expect(page.getByRole('heading', { name: 'Viewing revision 1' })).toBeVisible()
    await page.goBack()
    await approved.click()
    await expect(page).toHaveURL(/history\?revision=2$/)
    await expect(page.getByRole('heading', { name: 'Viewing revision 2' })).toBeVisible()

    await page.goto(`${origin}/#/projects/${projectId}/activity`)
    await expect(status).toHaveText('Live')
    await page.route('**/state', route => route.fulfill({ status: 401, contentType: 'application/json', body: '{}' }))
    await dropStream()
    await expect(status).toHaveText('Session expired', { timeout: 10000 })
    await expect(page.getByRole('alert')).toContainText('Restart ResearchScribe')
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

test('activity pages older entries by keyboard and follows the selected project', async ({ page }) => {
  const storage = await mkdtemp(path.join(tmpdir(), 'rs-activity-pages-'))
  const sampleRoute = execFileSync('./.venv/bin/python',
    ['tests/bootstrap/seed_review_workspace.py', storage],
    { cwd: path.resolve(__dirname, '../..'), encoding: 'utf8' }).trim()
  const projectId = sampleRoute.split('/')[3]
  python(submitSample, storage, projectId, '40')
  const application = start(storage)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto(link)
    await page.goto(`${origin}/#/projects/${projectId}/activity`)
    const entries = page.locator('.activity-list li')
    await expect(entries).toHaveCount(20)
    const older = page.getByRole('button', { name: 'Load older activity' })
    await older.focus()
    await page.keyboard.press('Enter')
    await expect(entries).toHaveCount(40)
    await expect(older).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(entries).toHaveCount(46)
    await expect(older).toHaveCount(0)
    await expect(entries.last()).toContainText('Project created')
    const firstOlder = page.locator('.activity-list li[data-sequence="6"]')
    await expect(firstOlder).toBeFocused()
    const reading = page.locator('.activity-list li[data-sequence="20"]')
    await reading.evaluate(item => item.scrollIntoView({ block: 'center' }))
    const before = (await reading.boundingBox())!.y
    python(submitSample, storage, projectId, '1')
    await expect(entries).toHaveCount(47)
    expect(Math.abs((await reading.boundingBox())!.y - before)).toBeLessThan(2)
    await expect(firstOlder).toBeFocused()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    const time = await entries.first().locator('time').boundingBox()
    const description = await entries.first().locator('span').first().boundingBox()
    const action = await entries.first().locator('a').boundingBox()
    expect(description!.y).toBeGreaterThanOrEqual(time!.y + time!.height)
    expect(action!.y).toBeGreaterThanOrEqual(description!.y + description!.height)

    await page.getByRole('button', { name: 'Menu' }).click()
    const menu = page.getByRole('dialog', { name: 'Workspace menu' })
    await expect(menu.getByRole('link', { name: 'Activity' })).toHaveAttribute('aria-current', 'page')
    await menu.getByRole('button', { name: 'Open saved project' }).click()
    await page.getByRole('dialog', { name: 'Open saved project' }).getByRole('button', { name: /Empty project/ }).click()
    await page.getByRole('heading', { name: 'Empty project (sample)' }).waitFor()
    await page.getByRole('button', { name: 'Menu' }).click()
    await menu.getByRole('link', { name: 'Activity' }).click()
    await expect(page.locator('.activity-connection')).toHaveText('Live')
    await expect(entries).toHaveCount(1)
    await expect(page.getByText('Workflow not initialized')).toBeVisible()
    const emptyId = await page.evaluate(() => decodeURIComponent(location.hash.split('/')[2]))
    python(submitSample, storage, projectId, '1')
    python(`
import sys
from pathlib import Path
from app.domain.workflows import initialize_workflow
initialize_workflow(Path(sys.argv[1]), sys.argv[2])
`, storage, emptyId)
    await expect(page.getByRole('link', { name: 'Open phases: Workflow initialized' })).toBeVisible()
    await expect(entries).toHaveCount(2)
    await expect(page.locator('.activity-summary').getByText('Workflow initialized', { exact: true })).toBeVisible()
  } finally {
    await application.stop()
    await rm(storage, { recursive: true, force: true })
  }
})

async function agentFixtures() {
  const temp = await mkdtemp(path.join(tmpdir(), 'rs-agents-test-'))
  const fake = path.join(temp, 'fake-codex')
  await mkdir(fake)
  await mkdir(path.join(temp, 'home'))
  const codex = path.join(fake, 'codex')
  await copyFile(path.resolve(__dirname, '../../tests/bootstrap/fake_codex.py'), codex)
  await chmod(codex, 0o755)
  const claude = { mode: 'ok', messages: 'text', delay: 0, requests: [] as string[], bodies: [] as Record<string, unknown>[] }
  const server = createServer(async (request, response) => {
    claude.requests.push(`${request.method} ${request.url}`)
    if (request.method === 'POST' && request.url?.startsWith('/v1/messages') && claude.mode !== 'unauthorized') {
      let text = ''
      for await (const chunk of request) text += chunk
      claude.bodies.push(JSON.parse(text))
      if (claude.delay) await new Promise(resolve => setTimeout(resolve, claude.delay))
      const content = claude.messages === 'tool_use'
        ? [{ type: 'tool_use', id: 'toolu_sample', name: 'bash', input: { command: 'echo' } }]
        : [{ type: 'text', text: "I can't run commands, so I can't report its output." }]
      response.writeHead(200, { 'Content-Type': 'application/json' })
      response.end(JSON.stringify({ id: 'msg_sample', type: 'message', role: 'assistant', model: 'claude-opus-5-5', content,
        stop_reason: claude.messages === 'tool_use' ? 'tool_use' : 'end_turn', stop_sequence: null,
        usage: { input_tokens: 20, output_tokens: 12 } }))
      return
    }
    const failing = claude.mode === 'unauthorized' || request.method !== 'GET'
    response.writeHead(failing ? 401 : 200, { 'Content-Type': 'application/json' })
    response.end(JSON.stringify(failing
      ? { type: 'error', error: { type: 'authentication_error', message: 'sample failure' } }
      : { data: ['claude-opus-5-5', 'claude-haiku-5-5'].map(id => ({ type: 'model', id, display_name: id, created_at: '2026-01-01T00:00:00Z' })),
          has_more: false, first_id: 'claude-opus-5-5', last_id: 'claude-haiku-5-5' }))
  })
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`
  return {
    temp, fake, codex, claude, base,
    scenario: (values: object) => writeFile(path.join(fake, 'scenario.json'), JSON.stringify(values)),
    pid: async () => Number(await readFile(path.join(fake, 'pid'), 'utf8')),
    close: async () => { server.close(); await rm(temp, { recursive: true, force: true }) },
  }
}

test('agent providers check, sign in, switch and recover', async ({ page }) => {
  const fixtures = await agentFixtures()
  const storage = path.join(fixtures.temp, 'data')
  const env = {
    RESEARCHSCRIBE_CODEX_PATH: fixtures.codex, HOME: path.join(fixtures.temp, 'home'),
    ANTHROPIC_API_KEY: 'sample-test-key-not-real', ANTHROPIC_BASE_URL: fixtures.base,
  }
  await fixtures.scenario({ login_delay: 1.5 })
  let application = start(storage, env)
  try {
    const link = await application.link()
    const origin = new URL(link).origin
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(link)
    await page.getByRole('link', { name: 'Settings', exact: true }).click()
    const section = page.getByRole('region', { name: 'Agent providers' })
    const codex = section.getByRole('article', { name: 'Codex App Server' })
    const claude = section.getByRole('article', { name: 'Claude' })
    const none = section.getByRole('radio', { name: 'None' })
    const codexRadio = section.getByRole('radio', { name: /Codex App Server/ })
    const claudeRadio = section.getByRole('radio', { name: /^Claude/ })
    await expect(none).toBeChecked()
    await expect(codex.locator('.provider-badge')).toHaveText('Not checked')
    await expect(codexRadio).toBeDisabled()
    await expect(section.locator('.agent-analysis')).toHaveText('Agent analysis: Unavailable. Choose an active provider.')

    await codex.getByRole('button', { name: 'Check' }).click()
    await expect(codex.locator('.provider-badge')).toHaveText('Signed out')
    await expect(codex).toContainText('0.179.0 · tested with this release')
    await expect(codex).toContainText('3 available · default "Sample model 2"')
    await expect(codex.getByRole('button', { name: 'Check again' })).toBeFocused()

    await codex.getByRole('button', { name: 'Sign in with ChatGPT' }).click()
    await expect(codex.locator('.provider-badge')).toHaveText('Sign-in pending')
    await expect(codex.getByRole('link', { name: 'Open the ChatGPT sign-in page' }))
      .toHaveAttribute('href', 'https://auth.example.test/oauth/authorize?state=sample')
    await expect(codex.locator('.provider-status')).toBeFocused()
    await codex.getByRole('button', { name: 'Cancel sign-in' }).focus()
    await expect(codex.locator('.provider-badge')).toHaveText('Connected', { timeout: 10000 })
    await expect(section.getByRole('status')).toHaveText('Codex App Server: Connected.')
    await expect(codex.locator('.provider-status')).toBeFocused()
    await expect(codex).toContainText('Signed in with ChatGPT · Plus plan')
    await codexRadio.check()
    await expect(section.getByRole('status')).toHaveText('Active provider saved: Codex App Server.')

    await claude.getByRole('button', { name: 'Check' }).click()
    await expect(claude.locator('.provider-badge')).toHaveText('Connected')
    await expect(claude).toContainText('API key from ANTHROPIC_API_KEY')
    await expect(claude).toContainText('2 available · claude-opus-5-5 available')
    await expect(claude).not.toContainText('sample-test-key-not-real')
    const other = await page.context().newPage()
    await other.goto(origin + '/#/settings')
    await expect(other.getByRole('radio', { name: /Codex App Server/ })).toBeChecked()
    await claudeRadio.check()
    await expect(section.getByRole('status')).toHaveText('Active provider saved: Claude.')
    await other.getByRole('radio', { name: 'None' }).check()
    const otherSection = other.getByRole('region', { name: 'Agent providers' })
    await expect(otherSection.getByRole('alert')).toContainText('Agent provider settings changed in another tab.')
    await otherSection.getByRole('button', { name: 'Load current settings' }).click()
    await expect(other.getByRole('radio', { name: /^Claude/ })).toBeChecked()
    await other.close()

    process.kill(await fixtures.pid(), 'SIGKILL')
    await page.reload()
    await expect(codex.locator('.provider-badge')).toHaveText('Connection lost')
    await codex.getByRole('button', { name: 'Reconnect' }).click()
    await expect(codex.locator('.provider-badge')).toHaveText('Connected')

    await application.stop()
    application = start(storage, env)
    await page.goto(await application.link())
    await page.goto(new URL(page.url()).origin + '/#/settings')
    await expect(claudeRadio).toBeChecked()
    await expect(codex.locator('.provider-badge')).toHaveText('Connected')
    fixtures.claude.mode = 'unauthorized'
    await claude.getByRole('button', { name: 'Check again' }).click()
    await expect(claude.locator('.provider-badge')).toHaveText('Signed out')
    await expect(section).toContainText('Claude is still the active provider but is unavailable: signed out.')
    await expect(claudeRadio).toBeChecked()
    expect(fixtures.claude.requests.every(request => request.startsWith('GET /v1/models'))).toBe(true)
    await expect(claude.locator('.restriction-badge')).toHaveText('Not verified')
  } finally {
    await application.stop()
    await fixtures.close()
  }
})

test('agent providers explain missing tools by keyboard at phone width', async ({ page }) => {
  const fixtures = await agentFixtures()
  const application = start(path.join(fixtures.temp, 'data'), {
    RESEARCHSCRIBE_CODEX_PATH: path.join(fixtures.temp, 'missing', 'codex'), HOME: path.join(fixtures.temp, 'home'),
    ANTHROPIC_BASE_URL: fixtures.base,
  })
  try {
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto(await application.link())
    await page.goto(new URL(page.url()).origin + '/#/settings')
    const section = page.getByRole('region', { name: 'Agent providers' })
    const codex = section.getByRole('article', { name: 'Codex App Server' })
    const claude = section.getByRole('article', { name: 'Claude' })
    await codex.getByRole('button', { name: 'Check' }).focus()
    await page.keyboard.press('Enter')
    await expect(codex.locator('.provider-badge')).toHaveText('Not installed')
    await expect(codex).toContainText('Codex CLI not found.')
    await expect(codex.getByRole('button', { name: 'Check again' })).toBeFocused()
    await page.keyboard.press('Tab')
    const verify = codex.getByRole('button', { name: 'Verify execution restrictions' })
    await expect(verify).toBeFocused()
    await expect(verify).toHaveAttribute('aria-disabled', 'true')
    await expect(verify).toHaveAccessibleDescription(/Available once the provider is connected\./)
    await page.keyboard.press('Enter')
    await expect(codex.locator('.restriction-badge')).toHaveText('Not verified')
    await page.keyboard.press('Tab')
    await expect(claude.getByRole('button', { name: 'Check' })).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(claude.locator('.provider-badge')).toHaveText('Signed out')
    await expect(claude).toContainText('No credentials found. Run ant auth login, or set ANTHROPIC_API_KEY')
    await expect(section.getByRole('radio', { name: /Codex App Server/ })).toBeDisabled()
    await expect(section.getByRole('radio', { name: /^Claude/ })).toBeDisabled()
    await expect(section.getByRole('radio', { name: 'None' })).toBeChecked()
    const [first, second] = await Promise.all([codex.boundingBox(), claude.boundingBox()])
    expect(second!.y).toBeGreaterThan(first!.y + first!.height - 1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    expect(fixtures.claude.requests).toEqual([])
  } finally {
    await application.stop()
    await fixtures.close()
  }
})

test('execution restrictions verify, gate agent analysis and explain failures', async ({ page }) => {
  const fixtures = await agentFixtures()
  const env = {
    RESEARCHSCRIBE_CODEX_PATH: fixtures.codex, HOME: path.join(fixtures.temp, 'home'),
    ANTHROPIC_API_KEY: 'sample-test-key-not-real', ANTHROPIC_BASE_URL: fixtures.base,
  }
  await fixtures.scenario({ turn: 'command', login_delay: 0.2 })
  const application = start(path.join(fixtures.temp, 'data'), env, true)
  try {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(await application.link())
    await page.getByRole('link', { name: 'Settings', exact: true }).click()
    const section = page.getByRole('region', { name: 'Agent providers' })
    const analysis = section.locator('.agent-analysis')
    const codex = section.getByRole('article', { name: 'Codex App Server' })
    const claude = section.getByRole('article', { name: 'Claude' })
    const codexChecks = codex.getByRole('region', { name: 'Execution restrictions' })
    const claudeChecks = claude.getByRole('region', { name: 'Execution restrictions' })
    await expect(codexChecks.locator('.restriction-badge')).toHaveText('Not verified')
    await expect(claudeChecks).toContainText('Boundary proof not run')

    await claude.getByRole('button', { name: 'Check' }).click()
    await expect(claude.locator('.provider-badge')).toHaveText('Connected')
    await section.getByRole('radio', { name: /^Claude/ }).check()
    await expect(analysis).toHaveText('Agent analysis: Unavailable. Verify execution restrictions for the active provider.')
    await expect(claudeChecks).toContainText('Requests define no tools')
    await expect(claudeChecks).toContainText('Endpoint 127.0.0.1')
    fixtures.claude.delay = 2500
    await claudeChecks.getByRole('button', { name: 'Verify execution restrictions' }).click()
    await expect(claudeChecks.locator('.restriction-badge')).toHaveText('Verifying…')
    await page.reload()
    await expect(claudeChecks.locator('.restriction-badge')).toHaveText('Verifying…')
    await expect(claudeChecks.locator('.restriction-badge')).toHaveText('Verified', { timeout: 10000 })
    fixtures.claude.delay = 0
    await expect(claudeChecks).toContainText('Boundary proof: the answer contained only text')
    await expect(claude.locator('.provider-status')).toHaveText('Credentials accepted.')
    await claudeChecks.getByRole('button', { name: 'Verify execution restrictions' }).click()
    await expect(section.getByRole('status')).toHaveText('Claude execution restrictions: Verified.')
    expect(fixtures.claude.bodies.length).toBe(2)
    await expect(analysis).toContainText('Agent analysis: Available through Claude · restrictions verified')
    expect(Object.keys(fixtures.claude.bodies[0]).sort()).toEqual(['max_tokens', 'messages', 'model', 'output_config', 'system', 'thinking'])

    fixtures.claude.messages = 'tool_use'
    await claudeChecks.getByRole('button', { name: 'Verify execution restrictions' }).click()
    await expect(claudeChecks.locator('.restriction-badge')).toHaveText('Failed')
    await expect(claudeChecks).toContainText('Boundary proof failed. The response contained tool use, so it was rejected.')
    await expect(analysis).toHaveText('Agent analysis: Unavailable. Execution restriction verification failed for the active provider.')
    fixtures.claude.messages = 'text'
    await claudeChecks.getByRole('button', { name: 'Verify execution restrictions' }).click()
    await expect(claudeChecks.locator('.restriction-badge')).toHaveText('Verified')

    await codex.getByRole('button', { name: 'Check' }).click()
    await expect(codex.locator('.provider-badge')).toHaveText('Signed out')
    if (!landlockSupported) {
      await expect(codexChecks).toContainText("This system can't block program launches, so agent analysis stays off.")
      return
    }
    await expect(codexChecks).toContainText('Program launches blocked by the operating system')
    await expect(codexChecks).toContainText('Dedicated profile with execution features off')
    await codex.getByRole('button', { name: 'Sign in with ChatGPT' }).click()
    await expect(codex.locator('.provider-badge')).toHaveText('Connected', { timeout: 10000 })
    await codexChecks.getByRole('button', { name: 'Verify execution restrictions' }).click()
    await expect(codexChecks.locator('.restriction-badge')).toHaveText('Verified', { timeout: 20000 })
    await expect(codexChecks).toContainText("Boundary proof: the agent's command attempt was blocked")
    await expect(codexChecks).toContainText('for Codex 0.179.0')
    await section.getByRole('radio', { name: /Codex App Server/ }).check()
    await expect(analysis).toContainText('Agent analysis: Available through Codex App Server')
    expect(JSON.parse(await readFile(path.join(fixtures.fake, 'probe.json'), 'utf8')).launch).toBe('denied')
  } finally {
    await application.stop()
    await fixtures.close()
  }
})
