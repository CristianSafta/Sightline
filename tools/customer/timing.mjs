// Feed only a silent, unlabelled movie to the same browser decoder and picker as the UI.
import { build } from 'vite'
import { chromium } from '@playwright/test'
import { createHash } from 'node:crypto'
import { readFileSync, existsSync, writeFileSync, mkdirSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import assert from 'node:assert/strict'

const target = process.argv.slice(2).find((s) => s !== '--poses') ?? '.local/customer/pose-picks.json'
const root = resolve('demo/customer')
const hash = (x) => createHash('sha256').update(x).digest('hex')
const stamp = (path) => hash(readFileSync(path, 'utf8').replace(/\r\n/g, '\n'))
const picker = stamp('ui/visitMoments.ts')
assert.equal(picker, '17e4b7061a6ce0750aab880a0da6572754fb85203cdcec9b06bb15db6af392e2')
const manifest = JSON.parse(readFileSync(resolve(root, 'films.json'), 'utf8'))
assert.equal(Object.keys(manifest).length, 14)
const lib = await build({
  logLevel: 'error',
  configFile: false,
  build: {
    write: false,
    lib: { entry: 'tools/customer/measure.mjs', name: 'Study', formats: ['iife'] },
  },
})
const code = (Array.isArray(lib) ? lib[0] : lib).output.find((x) => x.type === 'chunk').code
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
const report = {
  picker,
  protocol: stamp('docs/visit-timing-protocol.md'),
  selection: stamp('ui/visitSelection.ts'),
  browser: browser.version(),
  trials: [],
}
try {
  const page = await browser.newPage({ offline: true })
  const errors = []
  page.on('request', (r) => {
    if (!r.url().startsWith('blob:')) errors.push('Unexpected request')
  })
  page.on('pageerror', (e) => errors.push(e.message))
  await page.setContent('<input type="file">')
  await page.addScriptTag({ content: code })
  for (const [id, item] of Object.entries(manifest)) {
    assert.match(item.file, /^visit-[AB]-(?:reach[AB]|grip[AB]|approach[AB]|idle)\.mp4$/)
    const file = resolve(root, item.file)
    assert.equal(hash(readFileSync(file)), item.sha256)
    await page
      .locator('input')
      .setInputFiles({ name: 'visit.mp4', mimeType: 'video/mp4', buffer: readFileSync(file) })
    const result = await page.evaluate(async () => {
      const { scanVisit, spaced, VisitSelection } = window.Study
      const file = document.querySelector('input').files[0]
      const {
        proposal,
        motion: original,
        samples,
        width,
        height,
      } = await scanVisit(file, new AbortController().signal)
      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = height
      const ctx = canvas.getContext('2d', { willReadFrequently: true, alpha: false })
      const motion = [],
        frames = []
      for (const { actualSeconds, png } of samples) {
        const pic = await createImageBitmap(png)
        ctx.drawImage(pic, 0, 0)
        pic.close()
        motion.push(ctx.getImageData(0, 0, width, height))
        frames.push(Math.round(actualSeconds * 24))
      }
      const variants = []
      for (const [before, after] of [
        [0, 0],
        [36, 0],
        [0, 36],
        [36, 36],
      ]) {
        const indices = [
          ...new Array(before).fill(0),
          ...samples.map((_, i) => i),
          ...new Array(after).fill(samples.length - 1),
        ]
        const detect = new VisitSelection()
        const last = samples.at(-1).actualSeconds
        for (const [j, i] of indices.entries()) {
          const s =
            j < before
              ? j / 12
              : j >= before + samples.length
                ? before / 12 + last + (j - before - samples.length + 1) / 12
                : before / 12 + samples[i].actualSeconds
          detect.observe(motion[i], s)
        }
        const { motion: selected, proposal: revised } = detect.finish()
        if (
          !before &&
          !after &&
          (JSON.stringify(original) !== JSON.stringify(selected) ||
            JSON.stringify(proposal) !== JSON.stringify(revised))
        )
          throw Error('Replay mismatch')
        variants.push({
          before,
          after,
          even: spaced(indices.length),
          motion: selected.indices,
          warning: selected.warning,
          poses: revised.indices,
        })
      }
      return { frames, variants }
    })
    if (!id.includes('reach')) result.variants = result.variants.slice(0, 1)
    report.trials.push({ id, sha256: item.sha256, ...result })
    console.log(id, result.variants[0].poses.map((i) => result.frames[i]).join(' '))
  }
  assert.deepEqual(errors, [])
  mkdirSync(dirname(target), { recursive: true })
  if (existsSync(target)) assert.deepEqual(JSON.parse(readFileSync(target, 'utf8')), report)
  else writeFileSync(target, JSON.stringify(report, null, 2) + '\n', { flag: 'wx' })
} finally {
  await browser.close()
}
