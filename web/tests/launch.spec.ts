import { test, expect } from '@playwright/test'
import { spawn } from 'node:child_process'
import { mkdtemp, writeFile, unlink, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { once } from 'node:events'
import { createInterface } from 'node:readline'

test.use({ channel: process.env.CHROME_CHANNEL || undefined })

test('launch, diagnose storage, recover, resize and stop', async ({ page, request }) => {
  const temp = await mkdtemp(path.join(tmpdir(), 'rs-test-'))
  const storage = path.join(temp, 'data')
  await writeFile(storage, 'file occupying the directory location')
  const server = spawn('./.venv/bin/researchscribe', ['--no-browser'], {
    cwd: path.resolve(__dirname, '../..'),
    env: { ...process.env, RESEARCHSCRIBE_DATA_DIR: storage }
  })
  const stopped = once(server, 'exit')
  try {
    let link = ''
    for await (const line of createInterface({ input: server.stdout })) {
      if (line.includes('/launch?')) {
        link = line.slice(line.indexOf('http://'))
        break
      }
    }
    expect(link).toBeTruthy()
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
    server.kill('SIGINT')
    await stopped
    await rm(temp, {recursive: true, force: true})
  }
})
