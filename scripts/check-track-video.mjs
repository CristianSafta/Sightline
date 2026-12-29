// pnpm exec node scripts/check-track-video.mjs
// Run the production sampler on an isolated page without a dev server or build.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { chromium } from '@playwright/test'
import ts from 'typescript'

const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL ?? 'chrome' })
try {
  const page = await browser.newPage({ offline: true, serviceWorkers: 'block' })
  const remote = []
  page.on('request', (request) => {
    if (/^https?:/.test(request.url())) remote.push(request.url())
  })
  await page.goto(pathToFileURL('scripts/action-sampler.html').href)
  await page.addScriptTag({ content: 'globalThis.modules = {}' })
  for (const name of ['actionSampler', 'productTrack', 'trackVideo']) {
    const { outputText } = ts.transpileModule(readFileSync('ui/' + name + '.ts', 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    })
    await page.addScriptTag({
      content:
        '((exports,require) => {' +
        outputText +
        '})(modules["./' +
        name +
        '"] = {}, key => modules[key])',
    })
  }
  // Share the existing in-memory VP8/WebM test fixture without running its suite.
  const fixture = ts.createSourceFile(
    'sampler.js',
    readFileSync('scripts/check-action-sampler.mjs', 'utf8'),
    ts.ScriptTarget.ES2022,
  )
  const factory = fixture.statements.find(
    (s) => ts.isFunctionDeclaration(s) && s.name?.text === 'makeClip',
  )
  assert.ok(factory)
  await page.addScriptTag({ content: factory.getText(fixture) })
  await page.evaluate(() => {
    Object.assign(globalThis, modules['./trackVideo'])
    const urls = new Set(),
      videos = []
    const create = URL.createObjectURL.bind(URL),
      revoke = URL.revokeObjectURL.bind(URL)
    URL.createObjectURL = (blob) => {
      const url = create(blob)
      urls.add(url)
      return url
    }
    URL.revokeObjectURL = (url) => {
      if (!urls.delete(url)) throw Error('Unexpected revoke')
      revoke(url)
    }
    const element = document.createElement.bind(document)
    document.createElement = (tag, ...args) => {
      const node = element(tag, ...args)
      if (tag === 'video') videos.push(node)
      return node
    }
    globalThis.checkCleanup = () => {
      if (
        urls.size ||
        videos.some((v) => v.hasAttribute('src') || !v.paused || !v.muted || v.isConnected)
      )
        throw Error('Decoder or object URL survived')
      videos.length = 0
    }
    globalThis.sample = async (file, patch) => {
      const { signal } = new AbortController()
      const preview = await inspectTrackVideo(file, signal)
      checkCleanup()
      const progress = []
      const { samples, selected, width, height, durationSeconds } = await trackVideo(
        file,
        patch,
        signal,
        (done, total) => progress.push([done, total]),
      )
      checkCleanup()
      if (
        width !== preview.width ||
        height !== preview.height ||
        preview.durationSeconds !== durationSeconds
      )
        throw Error('Preview and measurement dimensions or durations disagree')
      const a = new Uint8Array(await preview.png.arrayBuffer()),
        b = new Uint8Array(await samples[0].png.arrayBuffer())
      if (a.length !== b.length || a.some((v, i) => v !== b[i]))
        throw Error('Preview differs from first image')
      let bytes = 0
      const levels = []
      const ctx = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true })
      for (const [i, s] of samples.entries()) {
        if (progress[i][0] !== i + 1 || progress[i][1] !== samples.length)
          throw Error('Incorrect progress')
        if (s.png.type !== 'image/png' || !s.png.size) throw Error('Invalid PNG blob')
        if (i && s.actualSeconds <= samples[i - 1].actualSeconds)
          throw Error('Unordered presentation times')
        bytes += s.png.size
        const image = await createImageBitmap(s.png)
        if (image.width !== width || image.height !== height) throw Error('Incorrect PNG size')
        ctx.drawImage(image, 0, 0)
        levels.push(ctx.getImageData(0, 0, 1, 1).data[0])
        image.close()
      }
      if (bytes > TRACK_VIDEO_LIMITS.maxPngBytes) throw Error('PNG budget exceeded')
      return {
        width,
        height,
        durationSeconds,
        selected,
        bytes,
        levels,
        observed: samples.filter((s) => s.observation.status === 'observed').length,
        times: samples.map((s) => s.actualSeconds),
        end: samples.at(-1).observation,
      }
    }
  })

  for (const fps of [24, 30, 60]) {
    const check = await page.evaluate(async (fps) => {
      const file = makeClip({ fps, width: 640, height: 360, print: true })
      const patch = { x: 170 / 640, y: 80 / 360, width: 42 / 640, height: 42 / 360 }
      const actual = globalThis.VideoFrame
      let review = false,
        stale = false
      try {
        globalThis.VideoFrame = class extends actual {
          constructor(video) {
            super(video)
            if (review && !stale && video.currentTime > 0.18 && video.currentTime < 0.8) {
              Object.defineProperty(this, 'timestamp', { value: 0 })
              stale = true
            }
          }
        }
        const session = await trackVideo(
          file,
          patch,
          new AbortController().signal,
          (done, n) => {
            review = done === n
          },
          true,
        )
        checkCleanup()
        const all = new Set([...session.selected, ...spaced(session.samples.length)])
        const sizes = []
        for (const i of all) {
          const bmp = await createImageBitmap(session.samples[i].sharp)
          sizes.push([bmp.width, bmp.height])
          bmp.close()
        }
        return { stale, scale: session.renderScale, sizes }
      } finally {
        globalThis.VideoFrame = actual
      }
    }, fps)
    assert.equal(check.stale, true)
    assert.equal(check.scale, 2)
    assert.ok(check.sizes.length >= 5 && check.sizes.every(([w, h]) => w === 640 && h === 360))
  }
  console.log('Rechecked full-resolution timestamps after one stale decoder frame at 24, 30 and 60 fps')
  for (const route of ['AA', 'AB', 'BA', 'BB']) {
    await page.setInputFiles('input', 'demo/transfer/route-' + route + '.mp4')
    const result = await page.evaluate(
      (y) =>
        sample(document.querySelector('input').files[0], {
          x: 760 / 1280,
          y: y / 720,
          width: 48 / 1280,
          height: 44 / 720,
        }),
      route.startsWith('A') ? 216 : 380,
    )
    assert.deepEqual([result.width, result.height, result.times.length], [320, 180, 67])
    assert.deepEqual(
      result.times.map((t) => Math.round(t * 24)),
      Array.from({ length: 67 }, (_, i) => i * 2),
    )
    assert.equal(result.selected.length, 5)
    assert.deepEqual(
      result.selected,
      [...new Set(result.selected)].sort((a, b) => a - b),
    )
    assert.deepEqual([result.selected[0], result.selected.at(-1)], [0, 66])
    assert.ok(result.observed >= 57)
    assert.equal(result.end.status, 'observed')
    const expected = route === 'AB' ? 1 : route === 'BA' ? -1 : 0
    assert.ok(Math.abs(result.end.dy - (expected * 41) / 180) < 0.02)
    console.log(route, {
      count: result.times.length,
      observed: result.observed,
      bytes: result.bytes,
      selected: result.selected.map((i) => Math.round(result.times[i] * 24)),
    })
  }

  for (const [width, height, fps, count] of [
    [160, 90, 30, 31],
    [360, 640, 12, 13],
    [160, 90, 30, 18],
    [160, 90, 15, 24],
    // The greyscale ramp saturates after 40 frames and remains white. These
    // distinct timestamps must survive the repeated picture through 20 s.
    [160, 90, 12, 240],
  ]) {
    console.log('WebM', { width, height, fps, count })
    const result = await page.evaluate(
      (options) => sample(makeClip(options), { x: 0.2, y: 0.2, width: 0.12, height: 0.12 }),
      { width, height, fps, count },
    )
    assert.deepEqual([result.width, result.height], width === 160 ? [160, 90] : [180, 320])
    assert.equal(result.times.length, 1 + Math.round(((count - 1) * 12) / fps))
    assert.equal(result.observed, 0)
    assert.equal(result.times[0], 0)
    assert.ok(Math.abs(result.times.at(-1) - (count - 1) / fps) < 0.000002)
    result.times.forEach((t, i) => {
      const index = Math.round(t * fps)
      assert.ok(Math.abs(result.levels[i] - Math.min(255, 16 + index * 6)) < 4)
    })
  }

  const cases = await page.evaluate(async () => {
    const file = makeClip()
    const patch = { x: 0.2, y: 0.2, width: 0.12, height: 0.12 }
    const cases = []
    const run = (f = file, controller = new AbortController(), progress) =>
      trackVideo(f, patch, controller.signal, progress)
    async function rejects(name, fn, message) {
      try {
        await fn()
      } catch (error) {
        if (!message.test(error.name + ' ' + error.message))
          throw Error(name + ' failed for wrong reason: ' + error.message)
        checkCleanup()
        cases.push(name)
        return
      }
      throw Error('Unexpected acceptance: ' + name)
    }
    const oversized = makeClip()
    Object.defineProperty(oversized, 'size', { value: 100 * 1024 ** 2 + 1 })
    await rejects('remote URL', () => run('https://example.invalid/video.mp4'), /local/)
    await rejects('empty', () => run(new File([], 'bad.mp4')), /local/)
    await rejects('oversized', () => run(oversized), /100 MiB/)
    await rejects(
      'playlist',
      () => run(new File(['#EXTM3U\nhttps://example.invalid/movie'], 'list.mp4')),
      /decodable/,
    )
    await rejects('broken MP4', () => run(new File(['....ftypisom'], 'broken.mp4')), /decodable/)
    await rejects('short', () => run(makeClip({ count: 17 })), /0.6/)
    await rejects('long', () => run(makeClip({ count: 21, fps: 1 })), /20 seconds/)
    await rejects('slow', () => run(makeClip({ fps: 3 })), /times/)
    await rejects('over 4K', () => run(makeClip({ width: 3856, height: 96, count: 18 })), /3840/)
    const before = new AbortController()
    before.abort()
    await rejects('cancel before', () => run(file, before), /AbortError/)
    const during = new AbortController()
    await rejects(
      'cancel while tracking',
      () =>
        run(file, during, (done) => {
          if (done === 2) during.abort()
        }),
      /AbortError/,
    )
    const frame = globalThis.VideoFrame
    try {
      globalThis.VideoFrame = undefined
      await rejects('unsupported timing', () => run(), /verify/)
    } finally {
      globalThis.VideoFrame = frame
    }
    const descriptor = Object.getOwnPropertyDescriptor(frame.prototype, 'timestamp')
    try {
      for (const [name, value] of [
        ['negative', -1],
        ['missing', undefined],
        ['repeated', 0],
        ['fractional', 0.1],
      ]) {
        Object.defineProperty(frame.prototype, 'timestamp', {
          ...descriptor,
          get() {
            return value
          },
        })
        await rejects(name, () => run(), /times/)
      }
    } finally {
      Object.defineProperty(frame.prototype, 'timestamp', descriptor)
    }
    const toBlob = HTMLCanvasElement.prototype.toBlob
    try {
      const controller = new AbortController()
      HTMLCanvasElement.prototype.toBlob = () => controller.abort()
      await rejects('cancel PNG', () => run(file, controller), /AbortError/)
      HTMLCanvasElement.prototype.toBlob = (done) => done(null)
      await rejects('failed PNG', () => run(), /encode/)
    } finally {
      HTMLCanvasElement.prototype.toBlob = toBlob
    }
    return cases
  })
  assert.deepEqual(remote, [])
  console.log('Offline Chrome', browser.version(), 'rejected', cases.length, 'cases', cases.join(', '))
} finally {
  await browser.close()
}
