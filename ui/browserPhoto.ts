/** Sample photo in both builds and manual handoff for the standalone HTML. */
import { api, type Layout, type Point } from './api'
import { sha256, type PhotoResult, type Shot } from './photo'
import { exampleFile, packagedData, portable } from './portable'
import { grid, project } from './utils'
import type { PhotoData, Picture } from './PhotoStudy'
import type { RowResults } from './sampleCounts'

type Rule = { prompt: string; choices: Record<string, string> }
type Handbook = { version: string; grids: Record<string, Rule> }
export type Guide = { guide: string; prompt: string; sampleAnswer?: string }
export type Practice = {
  layout: Layout
  choice: string
  rowChoice?: string
  file: File
  ms: number
  reference: string
  video: string
}

export async function practicePhoto(signal: AbortSignal): Promise<Practice> {
  const { layout, photos } = await api<PhotoData>('/api/photo-study', 'GET', undefined, signal)
  const rows = await api<RowResults>('/api/rows-study', 'GET', undefined, signal)
  return sampleFile(layout, photos[0], rows, signal)
}

export async function sampleFile(
  layout: Layout,
  sample: Picture,
  study: RowResults,
  signal: AbortSignal,
): Promise<Practice> {
  const invalid = 'The sample photo could not be verified.'
  if (
    !sample?.photo?.choice ||
    !sample.video?.zone ||
    !sample.reference ||
    !Number.isInteger(sample.ms) ||
    !/^\/api\/photo-study\/(demo|subtle)\/\d+\.jpg$/.test(sample.asset)
  )
    throw new Error(invalid)
  const name = 'Sightline-sample.jpg'
  let file: File
  if (portable) file = await exampleFile(sample.asset, name, signal)
  else {
    const response = await fetch(sample.asset, { signal, mode: 'same-origin', redirect: 'error' })
    if (!response.ok) throw new Error('The sample photo could not be loaded.')
    const blob = await response.blob()
    if (blob.type !== 'image/jpeg') throw new Error(invalid)
    file = new File([blob], name, { type: blob.type })
  }
  // The still is a separate request. Bind the saved answer to the exact bytes
  // named by the study, even if files changed between those requests.
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
  const hash = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
  if (hash !== sample.jpeg_sha256) throw new Error(invalid)
  const row = study.synthetic.photos.find((p) => p.sid === sample.sid && p.ms === sample.ms)
  if (row?.jpeg_sha256 !== hash || !row.choice) throw new Error(invalid)
  return {
    layout: { ...layout, head: sample.head },
    choice: sample.photo.choice,
    rowChoice: row.choice,
    ms: sample.ms,
    reference: sample.reference,
    video: sample.video.zone,
    file,
  }
}

function protocol(layout: Layout) {
  // The bundler asks the Python photo module for every supported prompt and vocabulary.
  const { version, grids } = packagedData<Handbook>('/api/photo-handbook')
  const rule = grids[layout.rows + 'x' + layout.cols]
  if (!rule) throw new Error('No prompt is available for this grid.')
  return { version: 'browser-v1 / ' + version, ...rule }
}

function geometry({ rows, cols, corners, head }: Layout) {
  return [rows, cols, corners, head]
}

export function sampleMarks(layout: Layout, practice: Practice) {
  const original = layout.cols === 1 && practice.rowChoice ? rowPreset(practice) : practice.layout
  return JSON.stringify(geometry(layout)) === JSON.stringify(geometry(original))
}

export function rowPreset(practice: Practice): Layout {
  return { ...practice.layout, rows: 2, cols: 1, names: { A1: 'Upper row', B1: 'Lower row' } }
}

/** Use the check from this build and these exact marks, never the archived check. */
export function exampleAnswer(prompt: string, layout: Layout, practice: Practice) {
  if (!sampleMarks(layout, practice)) return undefined
  const checks = Array.from(prompt.matchAll(/^Set "check" to "([0-9a-f]{16})"\./gm))
  if (checks.length !== 1) throw new Error('The sample prompt has no unique check. Prepare a new guide.')
  const choice = layout.cols === 1 ? practice.rowChoice : practice.choice
  return choice && JSON.stringify({ check: checks[0][1], choice })
}

export async function browserCheck(shot: Shot, layout: Layout, version: string) {
  // Bind to the exact resized JPEG and annotation. Names and filenames stay out of the prompt.
  const data = [version, shot.digest, shot.width, shot.height, geometry(layout)]
  return (await sha256(JSON.stringify(data))).slice(0, 16)
}

/** Match the server's two-field schema, including rejection of duplicate keys. */
export function parseBrowserAnswer(
  answer: string,
  check: string,
  choices: Record<string, string>,
  context: 'photo' | 'action' = 'photo',
) {
  const invalid = 'Paste one JSON object containing only check and choice, each exactly once.'
  if (answer.length > 2048) throw new Error('The ' + context + ' answer exceeds 2,048 characters.')
  let data: Record<string, unknown>
  try {
    data = JSON.parse(answer)
  } catch {
    throw new Error(invalid)
  }
  // JSON.parse keeps the last duplicate. A valid object with these two string
  // values has exactly four string tokens including keys, even with Unicode escapes.
  if (
    !data ||
    typeof data !== 'object' ||
    !Object.hasOwn(data, 'check') ||
    !Object.hasOwn(data, 'choice') ||
    typeof data.check !== 'string' ||
    typeof data.choice !== 'string' ||
    Object.keys(data).length !== 2 ||
    answer.match(/"(?:[^"\\]|\\.)*"/g)?.length !== 4
  )
    throw new Error(invalid)
  if (data.check !== check)
    throw new Error(
      context === 'photo'
        ? 'This answer does not match the photo, grid and marked head. Use the current prompt.'
        : 'This answer belongs to a different selection. Use the current action prompt and frames.',
    )
  if (!Object.hasOwn(choices, data.choice))
    throw new Error('Use a choice from the prompt for this ' + context + '.')
  return { zone: data.choice.split('.')[0], reason: choices[data.choice] }
}

export async function browserImport(
  shot: Shot,
  layout: Layout,
  answer: string,
  practice: boolean,
): Promise<PhotoResult> {
  const { version, choices } = protocol(layout)
  const result = parseBrowserAnswer(answer, await browserCheck(shot, layout, version), choices)
  return {
    ...result,
    model: practice ? 'Practice photo · manual import' : 'Manual import (unverified)',
    method: 'manual',
    version,
    score: null,
    point: null,
    cost_usd: null,
    // The portable report is a preview only. It cannot be saved to the server.
    elapsed_ms: 0,
    token: '',
  }
}

async function mark(shot: Shot, layout: Layout) {
  const image = new Image()
  image.src = 'data:image/jpeg;base64,' + shot.image
  await image.decode()
  const canvas = document.createElement('canvas')
  const { width, height } = shot
  canvas.width = width
  canvas.height = height
  const c = canvas.getContext('2d', { alpha: false })
  if (!c) throw new Error('Open Sightline in a browser with canvas support.')
  c.drawImage(image, 0, 0)
  const scale = Math.max(width, height) / 1280
  const dark = '#0f161e',
    cyan = '#00f7f0'
  const pixels = ([x, y]: Point): Point => [x * (width - 1), y * (height - 1)]
  c.lineJoin = 'round'
  c.textAlign = 'center'
  c.textBaseline = 'middle'
  for (const [i, [id, points]] of Object.entries(grid(layout)).entries()) {
    c.beginPath()
    const polygon = points.map(pixels)
    c.moveTo(...polygon[0])
    for (const p of polygon.slice(1)) c.lineTo(...p)
    c.closePath()
    c.strokeStyle = dark
    c.lineWidth = Math.max(3, 4 * scale)
    c.stroke()
    c.strokeStyle = cyan
    c.lineWidth = Math.max(1, 2 * scale)
    c.stroke()
    const u = ((i % layout.cols) + 0.5) / layout.cols
    const v = (Math.floor(i / layout.cols) + 0.5) / layout.rows
    const [x, y] = pixels(project(layout.corners, u, v))
    // Leave room for both the cell outline and the underlying product.
    const shortest = Math.min(
      ...polygon.map(([a, b], j) => {
        const [s, t] = polygon[(j + 1) % 4]
        return Math.hypot(s - a, t - b)
      }),
    )
    const font = Math.max(9, Math.min(20 * scale, shortest * 0.28))
    c.font = 'bold ' + font + 'px Arial,sans-serif'
    const w = c.measureText(id).width + font * 0.6,
      h = font * 1.4
    c.fillStyle = dark
    c.fillRect(x - w / 2, y - h / 2, w, h)
    c.fillStyle = cyan
    c.fillText(id, x, y + font * 0.035)
  }
  const [left, top, right, bottom] = layout.head
  c.strokeStyle = '#ffb10e'
  c.lineWidth = Math.max(2, 3 * scale)
  c.strokeRect(
    left * (width - 1),
    top * (height - 1),
    (right - left) * (width - 1),
    (bottom - top) * (height - 1),
  )
  const png = canvas.toDataURL('image/png').split(',')[1]
  if (!png) throw new Error('The marked photo could not be created. Try a smaller photo.')
  return png
}

export async function browserGuide(shot: Shot, layout: Layout): Promise<Guide> {
  const rule = protocol(layout)
  const check = await browserCheck(shot, layout, rule.version)
  const prompt = rule.prompt.replace('CHECK_HERE', check)
  const guide = await mark(shot, layout)
  return { guide, prompt }
}
