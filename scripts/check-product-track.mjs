// pnpm exec node scripts/check-product-track.mjs
// Offline integration check using only the public rendered examples. The three
// boxes below are manual selections in the FIRST frame of each example.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { chromium } from '@playwright/test'
import ts from 'typescript'

const { outputText } = ts.transpileModule(readFileSync('ui/productTrack.ts', 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
})
const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL ?? 'chrome' })
try {
  const page = await browser.newPage({ offline: true, serviceWorkers: 'block' })
  const remote = []
  page.on('request', (q) => {
    if (/^https?:/.test(q.url())) remote.push(q.url())
  })
  await page.goto(pathToFileURL('scripts/action-sampler.html').href)
  await page.locator('input').evaluate((input) => {
    input.multiple = true
  })
  await page.addScriptTag({
    content: 'globalThis.track = {}; ((exports) => {' + outputText + '})(track)',
  })

  for (const route of ['AA', 'AB', 'BA', 'BB', 'A', 'B']) {
    const crop = route.length === 1
    // The two image sequences only contain the visible outward poses. Play
    // forward and back to exercise reacquisition with matching endpoints.
    const files = crop
      ? Array.from({ length: 113 }, (_, i) => {
          const j = Math.min(i, 112 - i)
          return 'demo/path/' + String(route === 'A' ? j : 132 - j).padStart(3, '0') + '.webp'
        })
      : ['demo/transfer/route-' + route + '.mp4']
    await page.setInputFiles('input', files)
    const first = route.startsWith('B') ? 380 : 216
    const boxes = crop
      ? [
          [248, first - 132, 48, 44],
          [248, first - 76, 48, 44],
          [300, 224, 60, 52],
        ]
      : [
          [760, first, 48, 44],
          [760, first + 56, 48, 44],
          [812, 356, 60, 52],
        ]
    const result = await page.evaluate(async (boxes) => {
      const files = document.querySelector('input').files
      const movie = files.length === 1
      const w = movie ? 1280 : 480,
        h = movie ? 720 : 480
      const video = document.createElement('video')
      const canvas = new OffscreenCanvas(320, (320 * h) / w)
      const context = canvas.getContext('2d', { alpha: false, willReadFrequently: true })
      context.imageSmoothingQuality = 'high'
      const tests = boxes.map(([x, y, width, height]) => ({
        tracker: new track.ProductTracker({ x: x / w, y: y / h, width: width / w, height: height / h }),
        samples: [],
      }))
      let elapsed = 0
      function measure(source) {
        context.drawImage(source, 0, 0, canvas.width, canvas.height)
        const frame = context.getImageData(0, 0, canvas.width, canvas.height)
        const start = performance.now()
        for (const { tracker, samples } of tests) samples.push(tracker.observe(frame))
        elapsed += performance.now() - start
      }
      function wait(event, start) {
        return new Promise((resolve, reject) => {
          video.onerror = () => reject(Error('Cannot decode example.'))
          video['on' + event] = resolve
          start()
        })
      }
      if (movie) {
        video.muted = true
        const url = URL.createObjectURL(files[0])
        try {
          await wait('loadeddata', () => {
            video.src = url
          })
          // 12 Hz from 24 fps. Check every actual timestamp against the requested source index.
          for (let i = 0; i <= 132; i += 2) {
            for (let attempt = 0; attempt < 3; attempt++) {
              await wait('seeked', () => {
                video.currentTime = (i + 0.1 + attempt * 0.2) / 24
              })
              const frame = new VideoFrame(video)
              try {
                if (Math.round((frame.timestamp * 24) / 1e6) === i) {
                  measure(frame)
                  break
                }
                if (attempt === 2) throw Error('Unexpected decoded frame at source ' + i)
              } finally {
                frame.close()
              }
            }
          }
        } finally {
          video.removeAttribute('src')
          video.load()
          URL.revokeObjectURL(url)
        }
      } else {
        for (const file of files) {
          const bitmap = await createImageBitmap(file)
          measure(bitmap)
          bitmap.close()
        }
      }
      return {
        ms: elapsed / (tests.length * tests[0].samples.length),
        tests: tests.map(({ samples }) => ({ samples, selected: track.selectProductFrames(samples) })),
      }
    }, boxes)
    const [print, lower, stationary] = result.tests
    const count = print.samples.length
    const valid = ({ samples }) => samples.filter((s) => s.status === 'observed')
    const span = (test) => Math.max(...valid(test).map((s) => Math.hypot(s.dx, s.dy)))
    console.log(route, {
      count,
      observed: result.tests.map((t) => valid(t).length),
      meanTrackerMs: result.ms.toFixed(2),
      selected: print.selected.map((i) => i * (crop ? 1 : 2)),
      maxDisplacements: result.tests.map((t) => span(t).toFixed(3)),
      end: print.samples.at(-1),
      lowerMidpoint: lower.samples[Math.floor(count / 2)].status,
    })
    assert.equal(count, crop ? 113 : 67)
    assert.deepEqual(
      [print.selected[0], print.selected.at(-1), new Set(print.selected).size],
      [0, count - 1, 5],
    )
    assert.ok(valid(print).length >= count * 0.85)
    assert.ok(span(print) > (crop ? 0.13 : 0.05))
    assert.equal(span({ samples: print.selected.map((i) => print.samples[i]) }), span(print))
    assert.ok(print.samples.at(-1).status === 'observed')
    assert.ok(Math.abs(print.samples.at(-1).dx) < 0.02)
    if (crop || route === 'AA' || route === 'BB') assert.ok(Math.abs(print.samples.at(-1).dy) < 0.02)
    else assert.ok(print.samples.at(-1).dy * (route === 'BA' ? -1 : 1) > 0.15)
    assert.equal(lower.samples[0].status, 'observed')
    assert.notEqual(lower.samples[Math.floor(count / 2)].status, 'observed')
    assert.ok(valid(stationary).length >= count * 0.85 && span(stationary) < 0.02)
  }
  assert.deepEqual(remote, [])
} finally {
  await browser.close()
}
