/** Exercise the eight-photo entry and its video links in a standalone file, offline. */
import { chromium, expect } from '@playwright/test'
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const url = pathToFileURL(resolve(process.argv[2] ?? 'release/Sightline.html')).href
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
try {
  const page = await browser.newPage({ offline: true, viewport: { width: 390, height: 844 } })
  page.setDefaultTimeout(10000)
  const issues = []
  page.on('pageerror', (e) => issues.push(e.message))
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) issues.push(r.url())
  })
  const button = (name) => page.getByRole('button', { name, exact: true })
  const moment = page.locator('.replay-moment')
  const transfer = page.getByRole('link', { name: /Should staff check slot B/ })
  const visit = page.getByRole('link', { name: 'After a look' })
  const readings = page.getByRole('link', { name: 'Attention shifts' })
  const video = page.locator('video')
  const picked = page.locator('.overlay.tracking .zone-tag.chosen')
  await page.goto(url + '#/photos/sample')
  await expect(button('Survey tools')).toHaveAttribute('aria-expanded', 'false')
  await button('Survey tools').click()
  await expect(button('Replay Astra QR batch')).toBeVisible()
  await button('Survey tools').click()
  for (const [width, height] of [
    [320, 650],
    [390, 844],
    [1366, 768],
  ]) {
    await page.setViewportSize({ width, height })
    await expect(moment).toBeInViewport({ ratio: 1 })
    await expect(visit).toBeInViewport({ ratio: 1 })
    await expect(readings).toBeInViewport({ ratio: 1 })
    await expect(page.locator('.example-frame')).toBeInViewport({ ratio: 1 })
    const bounds = await moment.boundingBox()
    assert.ok(bounds.y + bounds.height <= (await page.locator('.example-frame').boundingBox()).y)
  }
  await readings.click()
  await expect(page.locator('.se-results')).toContainText('265')
  await button('Six cells').click()
  await expect(page.locator('.se-results')).toContainText('124')
  await button('Shuffle answers').click()
  await expect(page.locator('.se-results')).toContainText('Shuffle 1')
  await page.goBack()
  await visit.click()
  await expect(page).toHaveURL(/#\/shopper$/)
  await expect(page.locator('.sh-stage')).toBeVisible()
  await page.goBack()
  await page.locator('.replay-trace').click()
  await expect(moment).toContainText('Target Lower · Astra withheld')
  await expect(moment).toContainText('Astra video · Lower (B3)')
  await page.getByRole('button', { name: /Reference marks Upper row/ }).click()
  await expect(moment).toContainText('Target Lower · Astra chose Upper')
  await expect(page.locator('.replay-grid b')).toHaveText(['5', '0'])
  const watch = moment.getByRole('link')
  await watch.click()
  await expect(picked).toHaveText('B3')
  await page.reload()
  await expect(picked).toHaveText('B3')
  await page.goBack()
  await expect(moment).toContainText('Target Lower · Astra chose Upper')
  await page.goForward()
  await expect(picked).toHaveText('B3')
  await page.goBack()
  await button('Astra · QR + detector').click()

  // Unknown and off-shelf readings have no chosen shelf cell.
  const zones = ['A3', 'A2', 'Withheld', 'B3', 'Outside', 'A2', 'A1', 'Withheld']
  for (const [index, zone] of zones.entries()) {
    await page.setViewportSize({ width: [320, 390, 450, 1366][index % 4], height: 768 })
    await button('Open photo ' + (index + 1)).click()
    const time = 0.25 + index * 2.5
    const previous = page.url()
    await expect(moment.locator('.replay-video')).toContainText(zone)
    await watch.click()
    await expect(page.locator('.overlay.tracking')).toBeVisible()
    await expect.poll(() => video.evaluate((v) => v.currentTime)).toBe(time)
    const clock = '00:' + time.toFixed(2).padStart(5, '0')
    await expect(page.locator('.player-toolbar .time')).toContainText(clock)
    assert.ok(
      await page.locator('.player-toolbar').evaluate((bar) => bar.scrollWidth <= bar.clientWidth),
    )
    if (zone.length === 2) await expect(picked).toHaveText(zone)
    else {
      await expect(picked).toHaveCount(0)
      await expect(page.locator('.now-playing')).toContainText(
        zone === 'Outside' ? 'Off shelf' : 'Unknown',
      )
    }
    await page.goBack()
    await expect(page).toHaveURL(previous)
    await expect(button('Open photo ' + (index + 1))).toHaveAttribute('aria-pressed', 'true')
  }
  await transfer.click()
  await expect(page).toHaveURL(/#\/actions\?study=transfer$/)
  await button('Research tools').click()
  await page.getByRole('link', { name: 'Workspace', exact: true }).click()
  await expect(page.locator('.overlay.heatmap')).toBeVisible()
  assert.deepEqual(issues, [])
  console.log('All eight video links matched. History, photo guides and the default heatmap passed.')
} finally {
  await browser.close()
}
