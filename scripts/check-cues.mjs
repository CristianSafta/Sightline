// Run from the repository root. Only the no-human rehearsal produces a reference.
import { chromium } from '@playwright/test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

mkdirSync('.local', { recursive: true })
const out = mkdtempSync(resolve('.local/cues-check-'))
const venv = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const files = {}
for (const name of ['practice', 'development', 'held-out']) {
  const file = resolve(out, name + '.html')
  execFileSync(process.env.SIGHTLINE_TEST_PYTHON ?? (existsSync(venv) ? venv : 'python'), [
    '-m',
    'scripts.cues',
    '--cohort',
    name,
    '--output',
    file,
  ])
  files[name] = pathToFileURL(file).href
}
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
const errors = []
const open = async () => {
  const page = await browser.newPage({
    offline: true,
    acceptDownloads: true,
    viewport: { width: 1366, height: 768 },
  })
  page.setDefaultTimeout(7000)
  page.on('pageerror', (err) => errors.push(err.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(msg.text())
  })
  page.on('request', (req) => {
    if (!req.url().startsWith('file:')) errors.push(req.url())
  })
  return page
}
async function size(page, width, height, name) {
  await page.setViewportSize({ width, height })
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth), 'Overflow at ' + width)
  if (await page.isVisible('#live')) {
    assert.ok(
      await page.evaluate(
        () => document.getElementById('stop').getBoundingClientRect().bottom <= innerHeight,
      ),
      'Stop below viewport at ' + width,
    )
  }
  if (name) await page.screenshot({ path: resolve(out, name + '.png'), fullPage: true })
}

async function clockChecks() {
  const page = await open()
  await page.clock.install({ time: new Date('2026-01-01T00:00:00Z') })
  await page.clock.pauseAt(new Date('2026-01-01T00:01:00Z'))
  // Stub speech for the voice path only. Never play sound or use a remote service.
  await page.addInitScript(() => {
    const calls = []
    const voices = [{ lang: 'en-US', localService: false }]
    const stub = Object.assign(new EventTarget(), {
      calls,
      voices,
      getVoices: () => voices,
      cancel() {},
      speak(message) {
        if (!message.voice.localService) throw Error('Remote voice')
        calls.push(message.text)
        message.onend()
      },
    })
    Object.defineProperty(window, 'speechSynthesis', { value: stub })
    window.SpeechSynthesisUtterance = class {
      constructor(text) {
        this.text = text
      }
    }
  })
  for (const [cohort, count] of [
    ['development', 6],
    ['held-out', 30],
  ]) {
    await page.goto(files[cohort])
    assert.equal(await page.locator('#person option').count(), count)
    assert.equal(await page.isVisible('#audio'), false)
    assert.ok(await page.isDisabled('#start'))
    await page.check('#consent')
    assert.ok(await page.isDisabled('#start'))
    await page.check('#sync')
    assert.ok(await page.isEnabled('#start'))
    await page.selectOption('#person', { index: count - 1 })
    assert.ok(await page.isDisabled('#start'))
    await page.check('#consent')
    await page.check('#sync')
    await page.selectOption('#clip', { index: 1 })
    assert.ok(await page.isDisabled('#start'))
    await size(page, 320, 568)
    await page.check('#consent')
    await page.check('#sync')
    await page.click('#start')
    await page.clock.runFor(3400)
    await page.evaluate(() => {
      Object.defineProperty(document, 'hidden', { value: true, configurable: true })
      document.dispatchEvent(new Event('visibilitychange'))
      delete document.hidden
    })
    assert.match(await page.innerText('#alert'), /Tab hidden/)
    assert.ok(await page.isDisabled('#start'))
    assert.ok(await page.isHidden('#review'))
  }
  await page.goto(files.practice)
  await page.focus('#start')
  await page.keyboard.press('Enter')
  assert.equal(await page.innerText('#call'), '3')
  await page.keyboard.press('Escape')
  assert.match(await page.innerText('#alert'), /discarded/)
  await page.click('#start')
  await page.clock.runFor(3800)
  await page.clock.fastForward(260)
  assert.match(await page.innerText('#alert'), /stalled/)
  assert.ok(await page.isHidden('#review'))
  await page.evaluate(() => {
    speechSynthesis.voices.push({ lang: 'en-US', localService: true })
    speechSynthesis.dispatchEvent(new Event('voiceschanged'))
  })
  assert.equal(await page.isChecked('#voice'), false)
  await page.check('#voice')
  await page.selectOption('#clip', { index: 2 })
  const targets = await page.evaluate(
    () => JSON.parse(document.getElementById('plan').textContent).schedule.practice[2].targets,
  )
  await page.click('#start')
  await page.clock.runFor(3050)
  for (const [i, zone] of targets.entries()) {
    const target = zone === 'off' ? 'Away' : zone
    assert.equal(await page.innerText('#call'), target)
    assert.equal(await page.locator('#screen .active').count(), 1)
    assert.ok((await page.innerText('#screen .active')).includes(target))
    assert.equal(
      await page.innerText('#phase'),
      i === 0 ? 'Start · Move' : i === 3 ? 'Step · Move' : 'Move',
    )
    if (!i) await size(page, 320, 568, 'mobile-start')
    if (i === targets.indexOf('off')) {
      for (const [w, h] of [
        [320, 568],
        [390, 844],
        [640, 360],
        [720, 520],
        [1366, 768],
      ])
        await size(page, w, h)
    }
    await page.clock.runFor(500)
    assert.equal(await page.innerText('#phase'), i === 3 ? 'Hold · Cover' : 'Hold')
    if (i === 3) await size(page, 1366, 768, 'hold')
    await page.clock.runFor(2000)
  }
  const calls = await page.evaluate(() => speechSynthesis.calls)
  assert.equal(calls.length, 8)
  assert.match(calls[3], /^Step/)
  assert.equal(calls.filter((s) => s === 'Away').length, 2)
  assert.ok(await page.isVisible('#review'))
  const onsets = await page.locator('.onsets').allTextContents()
  for (const held of await page.getByRole('button', { name: /^Held for cue/ }).all()) await held.click()
  await page.check('#attest')
  const download = page.waitForEvent('download')
  await page.click('#save')
  assert.match((await download).suggestedFilename(), /practice-occlusion/)
  page.once('dialog', (d) => d.accept())
  await page.click('#again')
  assert.deepEqual(await page.locator('.onsets').allTextContents(), onsets)
  assert.equal(await page.locator('.windows button[data-state]').count(), 0)
  assert.ok(await page.isDisabled('#attest'))
  assert.ok(await page.isDisabled('#save'))
  page.once('dialog', (d) => d.accept())
  await page.click('#discard')
  assert.equal(await page.locator('#rows .row').count(), 0)
  await page.evaluate(() => {
    speechSynthesis.speak = () => {}
  })
  await page.click('#start')
  await page.clock.runFor(5800)
  assert.match(await page.innerText('#alert'), /voice failed or ran late/)
  assert.equal(await page.isChecked('#voice'), false)
  await page.close()
}

async function realTimePractice() {
  const page = await open()
  await page.goto(files.practice)
  for (const width of [320, 360, 390, 700, 711, 820, 1024]) await size(page, width, 740)
  await size(page, 1366, 768, 'practice')
  assert.ok(await page.isHidden('#checks'))
  await page.focus('#start')
  const started = performance.now()
  await page.keyboard.press('Enter')
  await page.waitForFunction(
    () => !document.getElementById('review').hidden || !document.getElementById('alert').hidden,
    undefined,
    { timeout: 30000 },
  )
  assert.ok(await page.isVisible('#review'), await page.textContent('#alert'))
  assert.ok(performance.now() - started >= 23000)
  assert.match(await page.innerText('#end'), /^End · 20\./)
  assert.equal(await page.locator('.windows button').count(), 32)
  assert.ok(await page.isDisabled('#attest'))
  assert.ok(await page.isDisabled('#save'))
  for (let i = 1; i <= 8; i++) {
    const name = (i === 2 ? 'Unknown' : 'Held') + ' for cue ' + i
    const row = page.getByRole('button', { name, exact: true })
    await row.focus()
    await page.keyboard.press('Space')
    if (i < 8) assert.ok(await page.isDisabled('#attest'))
  }
  await page.check('#attest')
  assert.ok(await page.isEnabled('#save'))
  await page.locator('.windows button').first().click()
  assert.ok(await page.isDisabled('#save'))
  assert.equal(await page.isChecked('#attest'), false)
  assert.match(await page.innerText('#count'), /40 of 40 reviewed · 13 unknown/)
  await size(page, 320, 568, 'mobile-review')
  await size(page, 1280, 920, 'review')
  await page.check('#attest')
  const pending = page.waitForEvent('download')
  await page.click('#save')
  const download = await pending
  assert.equal(download.suggestedFilename(), 'sightline-practice-turn-reference.json')
  const path = resolve(out, download.suggestedFilename())
  await download.saveAs(path)
  const data = JSON.parse(readFileSync(path, 'utf8'))
  const targets = ['A2', 'A3', 'off', 'A2', 'off', 'A2', 'B1', 'A1']
  const { cue_ms, hold_ms, end_ms } = data
  assert.equal(cue_ms[0], 0)
  for (const [values, offset] of [
    [cue_ms, 0],
    [hold_ms, 500],
    [[end_ms], 20000],
  ]) {
    assert.equal(values.length, offset === 20000 ? 1 : 8)
    values.forEach((ms, i) => {
      const lag = ms - i * 2500 - offset
      assert.ok(Number.isInteger(ms) && lag >= 0 && lag <= 125)
    })
  }
  const reference = Array.from({ length: 40 }, (_, i) =>
    i % 5 === 0 || i === 1 || (i >= 6 && i < 10) ? 'unknown' : targets[Math.floor(i / 5)],
  )
  assert.deepEqual(data, {
    schema: 'sightline-cues/1',
    cohort: 'practice',
    participant: 'practice',
    condition: 'turn',
    order: 1,
    seed: 261225,
    rows: 2,
    cols: 3,
    duration_ms: 20000,
    step_ms: 500,
    reviewed: true,
    targets,
    cue_ms,
    hold_ms,
    end_ms,
    reference,
  })
  await page.click('#continue')
  assert.match(await page.innerText('#position'), /Clip 2 of 3/)
  assert.equal(await page.locator('#rows .row').count(), 0)
  await page.close()
}
try {
  await clockChecks()
  await realTimePractice()
  assert.deepEqual(errors, [])
  console.log(
    'Verified offline consent gates, discard paths, local voice selection, keyboard, mobile, a 20-second rehearsal and its 40-window review in',
    out,
  )
} finally {
  await browser.close()
}
