import { chromium } from '@playwright/test'
import { existsSync, readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import ts from 'typescript'
import assert from 'node:assert/strict'

const { outputText } = ts.transpileModule(readFileSync('ui/actionSampler.ts', 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
})
const channel = existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe')
  ? 'chrome'
  : undefined
const browser = await chromium.launch({ channel, headless: true })
try {
  const ctx = await browser.newContext({ offline: true, serviceWorkers: 'block' })
  const page = await ctx.newPage()
  const remote = []
  page.on('request', (q) => {
    if (/^https?:/.test(q.url())) remote.push(q.url())
  })
  page.on('console', (m) => console.log(m.text()))
  await page.goto(pathToFileURL('scripts/action-sampler.html').href)
  await page.addScriptTag({
    content: 'globalThis.sampler = {}; ((exports) => {' + outputText + '})(globalThis.sampler)',
  })

  await page.addScriptTag({ content: 'globalThis.makeClip = ' + makeClip.toString() })
  await page.evaluate(() => {
    const urls = new Set()
    const decoders = []
    const create = URL.createObjectURL.bind(URL),
      revoke = URL.revokeObjectURL.bind(URL)
    URL.createObjectURL = (file) => {
      const url = create(file)
      urls.add(url)
      return url
    }
    URL.revokeObjectURL = (url) => {
      if (!urls.delete(url)) throw Error('Unexpected revoke')
      revoke(url)
    }
    const el = document.createElement.bind(document)
    document.createElement = (name, ...rest) => {
      const element = el(name, ...rest)
      if (name === 'video') decoders.push(element)
      return element
    }
    globalThis.checkCleanup = () => {
      if (urls.size) throw Error('Leaked object URL')
      if (decoders.some((d) => !d.muted || !d.paused || d.hasAttribute('src') || d.isConnected))
        throw Error('Decoder state leaked')
      decoders.length = 0
    }
    globalThis.sampleSummary = async (file, center) => {
      const s = await sampler.sampleActionFrames(file, center)
      checkCleanup()
      const frames = []
      for (const { png, actualSeconds, requestedSeconds } of s.frames) {
        if (png.type !== 'image/png') throw Error('Unexpected image format')
        const bitmap = await createImageBitmap(png)
        if (bitmap.width !== s.width || bitmap.height !== s.height) throw Error('PNG dimensions differ')
        const c = document.createElement('canvas').getContext('2d')
        c.drawImage(bitmap, 0, 0)
        frames.push({ actualSeconds, requestedSeconds, level: c.getImageData(0, 0, 1, 1).data[0] })
        bitmap.close()
      }
      return { ...s, frames }
    }
  })

  for (const [file, center, duration] of [
    ['demo/scene.mp4', 1, 20],
    ['demo/rotation/scene.mp4', 8 / 30, 20],
    ['demo/subtle/scene.mp4', 9.733, 10],
  ]) {
    await page.setInputFiles('#source', file)
    const result = await page.evaluate(
      (t) => sampleSummary(document.querySelector('input').files[0], t),
      center,
    )
    assert.deepEqual(
      [result.width, result.height, result.middleSeconds, result.durationSeconds],
      [1280, 720, center, duration],
    )
    assert.equal(result.frames.length, 5)
    for (const [i, f] of result.frames.entries()) {
      const requested = center + ((i - 2) * 4) / 30
      assert.equal(f.requestedSeconds, requested)
      assert.ok(Math.abs(f.actualSeconds - Math.floor(requested * 24 + 1e-6) / 24) < 1e-6)
    }
    console.log(
      file,
      result.frames.map((f) => f.actualSeconds),
    )
  }

  for (const [width, height, expected] of [
    [160, 90, [160, 90]],
    [720, 1440, [640, 1280]],
  ]) {
    const r = await page.evaluate((o) => sampleSummary(makeClip(o), 16 / 30), { width, height })
    assert.deepEqual([r.width, r.height], expected)
    assert.equal(r.frames.length, 5)
    for (const [i, f] of r.frames.entries()) {
      const expectedFrame = 8 + i * 4
      assert.ok(Math.abs(f.actualSeconds - expectedFrame / 30) < 1e-6)
      assert.ok(Math.abs(f.level - (16 + expectedFrame * 6)) <= 2)
    }
    console.log('Known 30 fps frames verified at', expected)
  }

  const rejected = await page.evaluate(async () => {
    const calls = []
    const file = makeClip(),
      middle = 16 / 30
    const sample = (f = file, t = middle, o = {}) => sampler.sampleActionFrames(f, t, o)
    const rejects = async (name, task, expected) => {
      try {
        await task()
      } catch (e) {
        if (!expected.test(e.name + ': ' + e.message))
          throw Error(name + ' failed for wrong reason: ' + e.message)
        checkCleanup()
        calls.push(name)
        return
      }
      throw Error('Unexpected acceptance: ' + name)
    }
    const local = /local MP4/,
      boundary = /middle time/,
      timing = /distinct frames/
    await rejects('remote URL', () => sample('https://example.invalid/private.mp4'), local)
    await rejects('empty', () => sample(new File([], 'empty.mp4')), local)
    await rejects(
      'playlist',
      () =>
        sample(new File(['#EXTM3U\nhttps://example.invalid/link'], 'movie.mp4', { type: 'video/mp4' })),
      /decoded/,
    )
    await rejects('truncated MP4', () => sample(new File(['....ftypisom'], 'bad.mp4')), /decoded/)
    await rejects('nonfinite', () => sample(file, NaN), boundary)
    await rejects('early', () => sample(file, 8 / 30 - 1e-6), boundary)
    await rejects('last endpoint equals duration', () => sample(file, 1.033333 - 8 / 30), boundary)
    await rejects('too short', () => sample(makeClip({ count: 10 }), 8 / 30), boundary)
    await rejects('outside clip', () => sample(file, 3), boundary)
    await rejects('3 fps', () => sample(makeClip({ fps: 3 })), timing)
    await rejects('nonadjacent identical pixels', () => sample(makeClip({ repeat: true })), /identical/)
    await rejects(
      'bad timeout',
      () => sample(file, middle, { timeoutMs: 0 }),
      /positive sampling timeout/,
    )
    await rejects(
      'pre-aborted',
      () => sample(file, middle, { signal: AbortSignal.abort() }),
      /AbortError/,
    )

    const frame = globalThis.VideoFrame
    try {
      globalThis.VideoFrame = undefined
      await rejects('no timestamp API', () => sample(), /verify frame timing/)
    } finally {
      globalThis.VideoFrame = frame
    }
    const descriptor = Object.getOwnPropertyDescriptor(frame.prototype, 'timestamp')
    try {
      for (const [label, values] of [
        ['missing', [undefined]],
        ['repeated', [333333, 333333]],
        ['backward', [333334, 333333]],
      ]) {
        Object.defineProperty(frame.prototype, 'timestamp', {
          ...descriptor,
          get() {
            const original = descriptor.get.call(this)
            return original < 300000 ? values[0] : values[1]
          },
        })
        await rejects(label + ' timestamp', () => sample(), timing)
      }
    } finally {
      Object.defineProperty(frame.prototype, 'timestamp', descriptor)
    }

    const duringSeek = new AbortController()
    const cancelSeek = (event) => {
      if (event.target instanceof HTMLVideoElement) duringSeek.abort()
    }
    const create = document.createElement
    try {
      document.createElement = (...args) => {
        const node = create(...args)
        if (args[0] === 'video') node.addEventListener('seeking', cancelSeek, { once: true })
        return node
      }
      await rejects(
        'abort during seek',
        () => sample(file, middle, { signal: duringSeek.signal }),
        /AbortError/,
      )
    } finally {
      document.createElement = create
    }

    const orig = HTMLCanvasElement.prototype.toBlob
    try {
      const ac = new AbortController()
      HTMLCanvasElement.prototype.toBlob = () => ac.abort()
      await rejects('abort during PNG', () => sample(file, middle, { signal: ac.signal }), /AbortError/)
      HTMLCanvasElement.prototype.toBlob = (done) => done(null)
      await rejects('failed PNG', () => sample(), /encode a PNG/)
      HTMLCanvasElement.prototype.toBlob = () => {}
      await rejects('timeout', () => sample(file, middle, { timeoutMs: 250 }), /timed out/)
    } finally {
      HTMLCanvasElement.prototype.toBlob = orig
    }

    await sampleSummary(file, middle)
    return calls
  })
  console.log('Correctly rejected', rejected.length, 'cases:', rejected.join(', '))
  console.log('Chromium', browser.version())

  assert.deepEqual(remote, [])
} finally {
  await browser.close()
}

// Tiny test-only WebM: every frame is the VP8 keyframe inside a canvas-generated
// WebP. A known grayscale ramp makes both frame identity and order observable.
// All bytes stay in this browser context. No ffmpeg, network or binary fixtures.
function makeClip({
  fps = 30,
  width = 160,
  height = 90,
  repeat = false,
  count = fps + 1,
  print = false,
} = {}) {
  const join = (...parts) => {
    const result = new Uint8Array(parts.reduce((n, p) => n + p.length, 0))
    let at = 0
    for (const part of parts) {
      result.set(part, at)
      at += part.length
    }
    return result
  }
  const number = (n, len = 4) => Array.from({ length: len }, (_, i) => (n >>> (8 * (len - 1 - i))) & 255)
  const id = (n) => number(n, Math.ceil(Math.log2(n + 1) / 8))
  const tag = (type, ...bytes) => {
    const content = join(...bytes)
    return join(id(type), number(0x10000000 + content.length), content)
  }
  const str = (s) => new TextEncoder().encode(s)
  const double = (n) => {
    const b = new ArrayBuffer(8)
    new DataView(b).setFloat64(0, n)
    return new Uint8Array(b)
  }
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const c = canvas.getContext('2d', { alpha: false })
  const vp8 = (level) => {
    c.fillStyle = 'rgb(' + [level, level, level].join(',') + ')'
    c.fillRect(0, 0, width, height)
    if (print) {
      c.fillStyle = '#604145'
      c.fillRect(170, 80, 42, 42)
      c.fillStyle = '#fdff00'
      c.fillRect(180, 93, 14, 14)
      c.fillStyle = '#128cfe'
      c.fillRect(180, 80, 14, 7)
    }
    const raw = atob(canvas.toDataURL('image/webp', 0.9).split(',')[1])
    const chunk = raw.indexOf('VP8 ', 12)
    if (chunk < 12) throw Error('VP8 encoder unavailable ' + JSON.stringify(raw.slice(0, 24)))
    const bytes = Uint8Array.from(raw, (c) => c.charCodeAt(0))
    return bytes.subarray(chunk + 8, chunk + 8 + new DataView(bytes.buffer).getUint32(chunk + 4, true))
  }
  const header = tag(
    0x1a45dfa3,
    tag(0x4286, [1]),
    tag(0x42f7, [1]),
    tag(0x42f2, [4]),
    tag(0x42f3, [8]),
    tag(0x4282, str('webm')),
    tag(0x4287, [2]),
    tag(0x4285, [2]),
  )
  const time = (i) => Math.round((i * 1e6) / fps)
  const info = tag(
    0x1549a966,
    tag(0x2ad7b1, number(1000)),
    tag(0x4489, double(time(count))),
    tag(0x4d80, str('test')),
    tag(0x5741, str('test')),
  )
  const tracks = tag(
    0x1654ae6b,
    tag(
      0xae,
      tag(0xd7, [1]),
      tag(0x73c5, [1]),
      tag(0x83, [1]),
      tag(0x86, str('V_VP8')),
      tag(0xe0, tag(0xb0, number(width)), tag(0xba, number(height))),
    ),
  )
  const seek = (offset) =>
    tag(0x114d9b74, tag(0x4dbb, tag(0x53ab, id(0x1c53bb6b)), tag(0x53ac, number(offset))))
  let offset = seek(0).length + info.length + tracks.length
  const clusters = [],
    cues = []
  for (let i = 0; i < count; i++) {
    const frame = vp8(16 + 6 * (repeat && i === 20 ? 8 : i))
    const cluster = tag(0x1f43b675, tag(0xe7, number(time(i))), tag(0xa3, [0x81, 0, 0, 0x80], frame))
    cues.push(
      tag(0xbb, tag(0xb3, number(time(i))), tag(0xb7, tag(0xf7, [1]), tag(0xf1, number(offset)))),
    )
    clusters.push(cluster)
    offset += cluster.length
  }
  return new File(
    [header, tag(0x18538067, seek(offset), info, tracks, ...clusters, tag(0x1c53bb6b, ...cues))],
    'test.webm',
    { type: 'video/webm' },
  )
}
