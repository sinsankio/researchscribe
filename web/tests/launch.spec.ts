import { test, expect } from '@playwright/test'
import { spawn } from 'node:child_process'
import { mkdtemp, writeFile, unlink, rename, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { once } from 'node:events'
import { createInterface } from 'node:readline'

test.use({ channel: process.env.CHROME_CHANNEL || undefined })

function start(storage: string) {
  const server = spawn('./.venv/bin/researchscribe', ['--no-browser'], {
    cwd: path.resolve(__dirname, '../..'),
    env: { ...process.env, RESEARCHSCRIBE_DATA_DIR: storage }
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

    await page.getByRole('link', { name: 'Back to project home' }).click()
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
