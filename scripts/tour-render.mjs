/** Caption and encode the screen recordings from tour.mjs. No live account or operator data. */
import { chromium } from '@playwright/test'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { spawn } from 'node:child_process'
import assert from 'node:assert/strict'
import { scenes as originalScenes } from './tour-story.mjs'
import { scenes as encounterScenes } from './encounter-story.mjs'

const encounters = process.argv.includes('--encounters')
const scenes = encounters ? encounterScenes : originalScenes
const preview = process.argv.includes('--preview')
const short = process.argv.includes('--smoke')
const out = resolve(encounters ? '.local/encounter-tour' : '.local/tour')
const target = resolve(out, 'proof')
mkdirSync(target, { recursive: true })
const outline = JSON.parse(
  readFileSync(resolve(out, process.argv.includes('--stills') ? 'layout.json' : 'captures.json')),
)
const hash = createHash('sha256')
  .update(
    readFileSync(
      process.argv.includes('--candidate')
        ? (process.env.SIGHTLINE_TEST_HTML ?? '.local/candidate/Sightline.html')
        : 'release/Sightline.html',
    ),
  )
  .digest('hex')
assert.equal(outline.source, hash, 'Record the current release again before rendering the tour.')
if (!preview) assert.equal(outline.stills, false)
if (process.argv.includes('--candidate'))
  assert.ok(preview || short, 'Render the finished film from the release file.')
const timeline = scenes
  .filter((s) => !s.installed || outline.installed)
  .map((s, i) => {
    const entry = outline.shots[s.shot]
    assert.ok(entry, 'Missing capture for ' + s.shot)
    const panel = s.fitPanel && entry.regions.panel
    const crop = panel ? [panel.x, panel.y, panel.width, panel.height] : s.crop
    const [x, y, w, h] = crop
    assert.ok(x >= 0 && y >= 0 && x + w <= entry.width && y + h <= entry.height, s.shot)
    if (entry.sequence) assert.equal(entry.sequence.length, s.frames)
    return { ...s, crop, number: i + 1, entry }
  })
const total = timeline.reduce((n, s) => n + s.frames, 0)
if (outline.installed) assert.equal(total, 2880)
const required = short ? timeline.length * 2 : total
const uri = (path, mime) => 'data:' + mime + ';base64,' + readFileSync(path).toString('base64')
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
let job
try {
  const context = await browser.newContext({ offline: true, viewport: { width: 1920, height: 1080 } })
  const page = await context.newPage()
  const packed = {
    mark: uri('public/mark.svg', 'image/svg+xml'),
    font: uri(
      'node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2',
      'font/woff2',
    ),
    timeline,
    total,
    scale: outline.scale,
  }
  await page.evaluate(async ({ mark, font, timeline, total, scale }) => {
    const type = new FontFace('Inter', 'url(' + font + ')', { weight: '100 900' })
    await type.load()
    document.fonts.add(type)
    const getImage = async (src) => {
      const im = new Image()
      im.src = src
      await im.decode()
      return im
    }
    const logo = await getImage(mark)
    const canvas = document.createElement('canvas')
    canvas.width = 1920
    canvas.height = 1080
    const c = canvas.getContext('2d', { alpha: false })
    c.imageSmoothingQuality = 'high'
    const thumb = document.createElement('canvas')
    thumb.width = 960
    thumb.height = 540
    const t = thumb.getContext('2d')
    t.imageSmoothingQuality = 'high'
    const clamp = (x) => Math.max(0, Math.min(1, x))
    const ease = (x) => clamp(x) ** 2 * (3 - 2 * clamp(x))
    const rect = (x, y, w, h, r) => {
      c.beginPath()
      c.roundRect(x, y, w, h, r)
    }
    const fill = (x, y, w, h, r, color) => {
      c.fillStyle = color
      rect(x, y, w, h, r)
      c.fill()
    }
    const style = (size, weight, spacing = 0) => {
      c.font = weight + ' ' + size + 'px Inter'
      c.letterSpacing = spacing + 'px'
    }
    const text = (line, x, y, col) => {
      c.fillStyle = col
      c.fillText(line, x, y)
    }
    const breaklines = (s, w) => {
      const lines = []
      let str = ''
      for (const word of s.split(' ')) {
        const next = str ? str + ' ' + word : word
        if (c.measureText(next).width > w && str) {
          lines.push(str)
          str = word
        } else {
          str = next
        }
      }
      lines.push(str)
      return lines
    }
    const chapterNames = [...new Set(timeline.map((s) => s.chapter))]
    let img
    window.renderFrame = async ({ index, frame, time, src, preview }) => {
      if (src) img = await getImage(src)
      const shot = timeline[index],
        screen = shot.entry
      const q = frame / (shot.frames - 1)
      const enter = index === 0 ? 1 : ease(frame / 8)
      const phase = chapterNames.indexOf(shot.chapter)
      const dark = phase >= 4 && phase < chapterNames.length - 1
      const tail = shot.shot === 'end'
      const bg = dark ? '#0a1b34' : '#f3f6fc',
        ink = dark ? '#ffffff' : '#0c1c36',
        body = dark ? '#c9d7ea' : '#405573'
      const blue = dark ? '#80c3ff' : '#2453ed'
      c.globalAlpha = 1
      fill(0, 0, 1920, 1080, 0, bg)
      const wash = c.createRadialGradient(1480, 535, 60, 1480, 535, 1170)
      wash.addColorStop(0, dark ? '#163967' : '#d5e4ff')
      wash.addColorStop(1, bg)
      c.fillStyle = wash
      c.fillRect(0, 0, 1920, 1080)
      const left = 73
      if (dark) fill(left, 72, 61, 61, 17, '#ffffff')
      c.drawImage(logo, left + (dark ? 7 : -2), dark ? 79 : 71, dark ? 47 : 62, dark ? 47 : 62)
      style(40, 720, -1.9)
      text('Sightline', left + 76, 117, ink)
      const chapter = String(phase + 1).padStart(2, '0') + '   /   ' + shot.chapter.toUpperCase()
      c.save()
      c.globalAlpha = 0.65 + 0.35 * enter
      c.translate(0, 12 * (1 - enter))
      style(20, 680, 1.35)
      text(chapter, left, 308, blue)
      let size = 76
      for (; size > 48; size--) {
        style(size, 710, -size * 0.053)
        if (shot.title.every((line) => c.measureText(line).width <= 450)) break
      }
      let y = 308 + size + 32
      for (const [i, line] of shot.title.entries()) {
        text(
          line,
          left - 3,
          y,
          i === shot.title.length - 1 &&
            [
              'open',
              'same',
              'crossed',
              'grip',
              'field',
              'change',
              'control',
              'examples',
              'measured',
              'reopened',
              'paths',
              'receipt',
              'attempt',
              'cost',
              'end',
            ].includes(shot.shot)
            ? blue
            : ink,
        )
        y += size * 1.05
      }
      y += 47 - size * 1.04 + 24
      style(30, 445, -0.7)
      for (const line of breaklines(shot.body, 438)) {
        text(line, left, y, body)
        y += 42
      }
      if (y > 876) throw Error('Body needs a shorter sentence in ' + shot.shot)
      c.restore()
      style(21, 550, -0.35)
      const lines = breaklines(shot.source, 444)
      for (const [i, line] of lines.entries())
        text(line, left, 948 - (lines.length - i - 1) * 28, tail ? blue : body)
      fill(left, 980, 434, 6, 3, dark ? '#304363' : '#d0daea')
      fill(left, 980, Math.max(6, (434 * (time + 1)) / total), 6, 3, blue)
      // The image is always the output of the actual application. No UI labels are redrawn.
      const [sx, sy, sw, sh] = shot.crop
      const zoom = Math.min(1270 / sw, 915 / sh)
      const w = sw * zoom,
        h = sh * zoom
      const x = 1215 - w / 2 + 19 * (1 - enter),
        top = 540 - h / 2
      c.save()
      c.shadowColor = dark ? '#00000050' : '#153e8526'
      c.shadowBlur = 60
      c.shadowOffsetY = 20
      fill(x - 2, top - 2, w + 4, h + 4, 24, '#ffffff')
      c.restore()
      c.save()
      rect(x, top, w, h, 22)
      c.clip()
      const factor = screen.scale ?? scale
      c.drawImage(img, sx * factor, sy * factor, sw * factor, sh * factor, x, top, w, h)
      if (shot.shot === 'matched') fill(x + w / 2 - 3, top, 6, h, 0, bg)
      if (shot.shot === 'four') {
        fill(x + w / 2 - 4, top, 8, h, 0, bg)
        fill(x, top + h / 2 - 4, w, 8, 0, bg)
      }
      const focus = (key) => {
        const a = screen.regions[key]
        return {
          x: x + ((a.x - sx) * w) / sw,
          y: top + ((a.y - sy) * h) / sh,
          w: (a.width * w) / sw,
          h: (a.height * h) / sh,
        }
      }
      if (shot.highlight) {
        const f = focus(shot.highlight)
        c.save()
        c.globalAlpha = ease((q - 0.07) / 0.2) * 0.95
        c.strokeStyle = '#2556ee'
        c.lineWidth = 3
        rect(f.x - 5, f.y - 5, f.w + 10, f.h + 10, 10)
        c.stroke()
        c.restore()
      }
      if (shot.click && q > 0.44) {
        const f = focus(shot.click)
        const progress = ease((q - 0.44) / 0.41)
        const px = f.x + f.w * 0.72 - 164 * (1 - progress)
        const py = f.y + f.h * 0.64 + 80 * (1 - progress)
        c.save()
        c.translate(px, py)
        c.globalAlpha = ease((q - 0.44) / 0.12)
        if (q > 0.83) {
          const progress = clamp((q - 0.83) / 0.17)
          c.globalAlpha = (1 - progress) * 0.75
          c.strokeStyle = '#1e56ed'
          c.lineWidth = 5
          c.beginPath()
          c.arc(0, 0, 7 + 38 * progress, 0, 2 * Math.PI)
          c.stroke()
          c.globalAlpha = 1
        }
        c.shadowColor = '#14284950'
        c.shadowOffsetY = 3
        c.shadowBlur = 6
        c.beginPath()
        c.moveTo(0, 0)
        c.lineTo(5, 32)
        c.lineTo(12, 24)
        c.lineTo(19, 38)
        c.lineTo(25, 35)
        c.lineTo(18, 21)
        c.lineTo(29, 20)
        c.closePath()
        c.fillStyle = '#132849'
        c.fill()
        c.lineWidth = 2.8
        c.strokeStyle = '#fff'
        c.lineJoin = 'round'
        c.stroke()
        c.restore()
      }
      c.restore()
      if (shot.shot === 'matched') {
        style(29, 660, -0.6)
        for (const [i, name] of ['C   /   Lift and return', 'D   /   Grip in place'].entries()) {
          text(name, x + w * (0.25 + i / 2) - c.measureText(name).width / 2, top - 26, ink)
        }
        style(24, 580, -0.35)
        const time = (12 + Math.floor(frame / 2) / 12).toFixed(2) + ' s'
        text(time, x + (w - c.measureText(time).width) / 2, top + h + 50, body)
      }
      if (shot.shot === 'four') {
        style(28, 670, -0.6)
        for (let i = 0; i < 2; i++) {
          const cx = x + w * (0.25 + i / 2)
          const msg = ['Pair 1   ·   Same row', 'Pair 2   ·   Crossed'][i]
          text(msg, cx - c.measureText(msg).width / 2, top - 27, ink)
        }
        style(22, 570, -0.2)
        const msg = 'Top visits start at Berry. Bottom visits start at Apple.'
        text(msg, x + (w - c.measureText(msg).width) / 2, top + h + 47, body)
      }
      if (preview) {
        t.drawImage(canvas, 0, 0, 960, 540)
        return thumb.toDataURL('image/png').split(',')[1]
      }
      return canvas.toDataURL('image/jpeg', 0.965).split(',')[1]
    }
  }, packed)
  let time = 0,
    sent = 0,
    exit
  if (!preview) {
    const exe =
      process.env.SIGHTLINE_PYTHON ??
      resolve(process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
    const argv = ['-m', 'scripts.encode_tour', '--frames', String(required)]
    if (short) argv.push('--out', resolve(out, 'test.mp4'))
    job = spawn(exe, argv, { windowsHide: true, stdio: ['pipe', 'inherit', 'inherit'] })
    exit = once(job, 'close')
    job.stdin.on('error', () => {})
  }
  const stamps = []
  for (const [index, s] of timeline.entries()) {
    console.log(String(index + 1).padStart(2, '0'), s.shot, s.frames + ' frames')
    stamps.push({
      start_frame: time,
      end_frame: time + s.frames,
      shot: s.shot,
      title: s.title.join(' '),
      caption: s.body,
      source: s.source,
    })
    const frames = preview
      ? [Math.floor(s.frames * 0.6)]
      : short
        ? [0, s.frames - 1]
        : Array.from({ length: s.frames }, (_, i) => i)
    for (let n = 0; n < frames.length; n++) {
      const frame = frames[n]
      const path = s.entry.sequence?.[frame] ?? s.entry.filename
      const src =
        n === 0 || s.entry.sequence
          ? uri(resolve(out, path), path.endsWith('.jpg') ? 'image/jpeg' : 'image/png')
          : null
      const raw = await page.evaluate((arg) => window.renderFrame(arg), {
        index,
        frame,
        time: time + frame,
        src,
        preview,
      })
      const bytes = Buffer.from(raw, 'base64')
      if (preview) {
        writeFileSync(resolve(target, s.shot + '.png'), bytes)
        continue
      }
      if (job.exitCode !== null || job.stdin.destroyed) throw Error('The encoder terminated early.')
      const size = Buffer.alloc(4)
      size.writeUInt32BE(bytes.length)
      if (!job.stdin.write(Buffer.concat([size, bytes]))) await once(job.stdin, 'drain')
      sent++
    }
    time += s.frames
  }
  if (!preview) {
    job.stdin.end()
    const [code] = await exit
    assert.equal(code, 0)
    assert.equal(sent, required)
    if (!short) {
      writeFileSync(
        resolve(out, 'captions.json'),
        JSON.stringify({ fps: outline.fps, source: hash, stamps }, null, 2) + '\n',
      )
      const clock = (frame) => {
        const seconds = Math.floor(frame / outline.fps)
        return (
          String(Math.floor(seconds / 60)).padStart(2, '0') + ':' + String(seconds % 60).padStart(2, '0')
        )
      }
      const lines = stamps.map(
        (s) => clock(s.start_frame) + '   ' + s.title + '\n' + s.caption + '\n' + s.source,
      )
      writeFileSync(
        resolve('release/Sightline-tour.txt'),
        (encounters
          ? [
              'Sightline | From a shopper video to a report',
              'Silent walkthrough. The examples use the original 3D films, recorded GPT-6.3 Astra API results and local Gaze-LLE estimates. The final dashboard comes from an isolated local installation.',
              ...lines,
              'The four synthetic films reuse the same shopper and camera. The four real recordings were checked separately with still images in Codex. No real recording appears here.',
              'Source and scoring details are in docs/encounters.md and docs/encounter-results.md in the local package.',
              'Adult character derived from Microsoft Rocketbox. https://github.com/microsoft/Microsoft-Rocketbox',
              readFileSync('tools/scene/ROCKETBOX_LICENSE.txt', 'utf8').replaceAll('\r\n', '\n').trim(),
            ]
          : [
              'Sightline | Tour transcript',
              'This silent video uses the offline demo and its original animation.' +
                (outline.installed
                  ? ' The installed app sequence uses 14 example visits, archived replies and a verified restart.'
                  : '') +
                ' The opening shopper is synthetic. One selected real shelf visit includes a separate scale reading. Astra answers came from Codex. The paid API was not evaluated.',
              ...lines,
              'AiFi Nano Store shelf image from Falcão, Ruiz, Hoskeri, Bannis, Pan, Noh & Zhang (2020). Data Visualization of Weight Sensor and Event Detection of Aifi Store. Zenodo. Cropped, resized and annotated. Source https://doi.org/10.5281/zenodo.4300738 under CC BY 4.0 https://creativecommons.org/licenses/by/4.0/',
              'Workbench image © 2026 Argus Science LLC, ET3Space workcell. Cropped, transcoded and annotated. Source https://huggingface.co/datasets/argus-science/et3space-workcell under CC BY 4.0 https://creativecommons.org/licenses/by/4.0/',
              'Head pose and target comparisons by Sightline on Gaze4HRI by Sezer et al. https://gazeforhri.github.io/',
            ]
        ).join('\n\n') + '\n',
      )
    }
  }
  await context.close()
} finally {
  if (job && job.exitCode === null) job.stdin.end()
  await browser.close()
}
