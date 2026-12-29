/** File-only exercise of the small script, both video windows and the clock. */
import { chromium, expect } from '@playwright/test'
import assert from 'node:assert/strict'
import { existsSync, statSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const filename = resolve(process.argv[2] ?? 'release/Sightline-pairs.html')
const bytes = statSync(filename).size
assert.ok(bytes < 4_000_000)
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
const page = await browser.newPage({ offline: true, viewport: { width: 1366, height: 720 } })
page.setDefaultTimeout(12000)
const opened = pathToFileURL(filename).href
const errors = []
page.on('pageerror', (e) => errors.push(e.message))
page.on('request', (r) => {
  if (r.url() !== opened) errors.push('Unexpected request ' + r.url().slice(0, 60))
})
page.on('console', (msg) => {
  if (msg.type() === 'error') errors.push(msg.text().slice(0, 100))
})
const $ = (selector) => page.locator(selector)
const range = $('input')
const cues = $('.cues button')
const number = [12, 55, 68, 100, 162]
const selected = $('.switch button[aria-pressed=true]')
let checked = 0
async function confirm(row, frame) {
  await expect(range).toHaveValue(String(frame))
  await page.waitForFunction((n) => {
    const v = document.querySelector('video')
    return (
      v.paused &&
      !v.seeking &&
      Math.min(167, Math.floor(v.currentTime * 24)) === n &&
      document.querySelector('output').textContent === (n / 24).toFixed(2) + ' / 7 s'
    )
  }, frame)
  const snapshots = await page.evaluate((row) => {
    const v = document.querySelector('video')
    const ref = document.createElement('canvas')
    ref.width = 704
    ref.height = 396
    const ctx = ref.getContext('2d', { alpha: false, willReadFrequently: true })
    return [...document.querySelectorAll('canvas')].map((tile, i) => {
      ctx.drawImage(v, i * 704, row * 396, 704, 396, 0, 0, 704, 396)
      const expected = ctx.getImageData(0, 0, 704, 396).data
      const actual = tile.getContext('2d').getImageData(0, 0, 704, 396).data
      let delta = 0,
        nonzero = 0
      for (let j = 0; j < expected.length; j += 4) {
        nonzero += actual[j]
        delta +=
          Math.abs(expected[j] - actual[j]) +
          Math.abs(expected[j + 1] - actual[j + 1]) +
          Math.abs(expected[j + 2] - actual[j + 2])
      }
      return { delta: delta / (704 * 396 * 3), brightness: nonzero / (704 * 396) }
    })
  }, row)
  for (const item of snapshots) {
    assert.ok(item.delta < 0.05, 'Stale or incorrect frame ' + JSON.stringify({ row, frame, item }))
    assert.ok(item.brightness > 20, 'Empty view')
    checked++
  }
  await expect(selected).toHaveText(row ? 'Apple first' : 'Berry first')
  const names = await $('.diagram button[aria-pressed=true]').allTextContents()
  assert.deepEqual(
    names,
    row ? ['Apple', 'Apple', 'Berry', 'Apple'] : ['Berry', 'Berry', 'Berry', 'Apple'],
  )
}
try {
  await page.goto(opened)
  await expect(cues.nth(3)).toHaveAttribute('aria-pressed', 'true')
  await confirm(0, 100)
  await expect($('.total strong')).toHaveText(['2/2', '0/2'])
  assert.ok(await page.evaluate(() => document.body.scrollHeight <= innerHeight))
  await $('.label').last().click()
  await page.waitForFunction(
    () => !document.querySelector('video').paused && document.querySelector('video').currentTime < 2,
  )
  await expect($('#play')).toHaveText('Pause')
  await page.waitForFunction(() => document.querySelector('video').currentTime >= 1)
  await $('#explain').click()
  await expect($('dialog')).toBeVisible()
  assert.ok(await page.evaluate(() => document.querySelector('video').paused))
  await expect($('#answers code')).toHaveText(['A', 'AR', 'B', 'BR'])
  await page.keyboard.press('Escape')
  await expect($('#explain')).toBeFocused()
  await $('#outline').click()
  await expect($('.guide rect')).toHaveCount(0)
  await cues.first().click()
  await confirm(0, 12)
  await expect($('.guide rect')).toHaveCount(0)
  await $('#outline').click()
  await expect($('.guide circle')).toHaveCount(4)
  for (const n of [3, 1, 0, 4, 2]) {
    await cues.nth(n).click()
    await expect(cues.nth(n)).toHaveAttribute('aria-pressed', 'true')
    await confirm(0, number[n])
    await $('.switch button').last().click()
    await confirm(1, number[n])
    await expect($('.guide rect')).toHaveCount(2)
    await expect($('.guide circle')).toHaveCount(n === 0 ? 4 : 0)
    await $('.diagram')
      .last()
      .getByRole('button', { name: /^Reached for Apple/ })
      .click()
    await confirm(0, number[n])
  }
  await range.focus()
  await page.keyboard.press('ArrowLeft')
  await confirm(0, 67)
  await expect($('.guide rect')).toHaveCount(0)
  await page.evaluate(() => {
    const s = document.querySelector('input')
    for (const n of [0, 129, 7, 100, 54, 103, 167, 38, 12, 55, 20, 1]) {
      s.value = String(n)
      s.dispatchEvent(new Event('input', { bubbles: true }))
    }
    document.querySelectorAll('.switch button')[1].click()
  })
  await confirm(1, 1)
  await $('#play').click()
  await page.waitForFunction(() => Number(document.querySelector('input').value) >= 52)
  await $('.switch button').first().click()
  await page.waitForFunction(() => document.querySelector('video').ended)
  await expect($('#play')).toHaveText('Replay')
  await confirm(0, 167)
  await $('#play').click()
  await page.waitForFunction(() => Number(document.querySelector('input').value) < 36)
  await $('.label').first().click()
  await expect($('#play')).toHaveText('Play both')
  const widths = [1920, 1440, 1280, 1051, 1050, 960, 881, 880, 768, 651, 650, 480, 390, 360, 320]
  for (const width of widths) {
    await page.setViewportSize({ width, height: width < 400 ? 650 : 768 })
    const layout = await page.evaluate(() => {
      const selectors = ['body', 'article', '.receipt', '.diagram', '.deck', '.cues']
      return [...document.querySelectorAll(selectors.join(','))].map(
        (el) => el.scrollWidth - el.clientWidth,
      )
    })
    assert.ok(
      layout.every((n) => n <= 1),
      'Horizontal overflow at ' + width + ' ' + JSON.stringify(layout),
    )
    await $('#read').click()
    await $('summary').click()
    assert.ok(
      await page.evaluate(() =>
        [document.querySelector('dialog'), document.querySelector('.body')].every(
          (el) => el.scrollWidth <= el.clientWidth + 1,
        ),
      ),
    )
    await $('#close').click()
  }
  await cues.nth(1).click()
  await confirm(0, 55)
  await $('.switch button').last().click()
  await confirm(1, 55)
  assert.deepEqual(errors, [])
  console.log(JSON.stringify({ bytes, checked, widths: widths.length, requests: 0 }))
} finally {
  await browser.close()
}
