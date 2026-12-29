import { strToU8, zipSync } from 'fflate'
import { fingerprint } from './actionHandoff'
import { parseBrowserAnswer } from './browserPhoto'
import { promptFor } from './customer'
import { isGuidePng } from './handoff'
import { sha256 } from './photo'
import { scanVisit, TRACK_VIDEO_LIMITS, withCustomerFrames } from './trackVideo'
import {
  items,
  looks,
  reaches,
  type CountedVisit,
  type Rater,
  type Visit,
  type VisitDraft,
} from './visitReport'

export type Strip = Awaited<ReturnType<typeof scanVisit>>
export type Mark = { x: number; y: number }
export type Pins = { A: Mark; B: Mark }
export type Proposal = Strip & { file: File; key: string }
export type Exact = { png: Blob; seconds: number; digest: string }
export type ReviewGuide = { part: 'look' | 'hand'; check: string; prompt: string; images: Exact[] }
export type VisitGuide = { look: ReviewGuide; hand: ReviewGuide }
type Selection = { source: 'sample'; example: number } | { source: 'local'; pins: Pins }
export type VisitReceipt = Readonly<
  Selection & { seconds: readonly number[]; look: string; hand: string }
>
export type VerifiedPart = { key: string; prior: CountedVisit; reader: Rater; packet: ReviewGuide }

export async function prepareVisit(
  file: File,
  signal: AbortSignal,
  progress: (n: number) => void,
): Promise<Proposal> {
  const measured = await scanVisit(file, signal, progress)
  const key = await fingerprint(file)
  signal.throwIfAborted()
  return { ...measured, file, key }
}

export function limitsFor(indices: number[], slot: number, n: number) {
  return [slot === 0 ? 0 : indices[slot - 1] + 1, slot === 4 ? n - 1 : indices[slot + 1] - 1] as const
}
export function validPicks(indices: number[], n: number) {
  return (
    indices.length === 5 &&
    indices.every((i, j) => Number.isInteger(i) && i >= 0 && i < n && (!j || i > indices[j - 1]))
  )
}

export function validPins(pins: Pins) {
  return (
    [pins.A, pins.B].every((p) => [p.x, p.y].every((t) => Number.isFinite(t) && t >= 0 && t <= 1)) &&
    pins.B.y - pins.A.y >= 0.05
  )
}
async function encode(pixels: ImageData, pins?: Pins) {
  const canvas = document.createElement('canvas')
  canvas.width = pixels.width
  canvas.height = pixels.height
  const ctx = canvas.getContext('2d', { alpha: false })
  if (!ctx) throw Error('The browser could not draw the selected pictures.')
  ctx.putImageData(pixels, 0, 0)
  if (pins) {
    if (!validPins(pins)) throw Error('Place A above B, on the two shelf openings.')
    const { width: w, height: h } = pixels
    const r = Math.max(5, Math.min(w, h) * 0.023)
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.font = 'bold ' + Math.round(r * 0.92) + 'px sans-serif'
    for (const k of ['A', 'B'] as const) {
      const { x, y } = pins[k]
      const px = x * (w - 1),
        py = y * (h - 1)
      const side = px > w / 2 ? -1 : 1
      const bx = px + side * r * 2.1,
        by = Math.min(h - 0.85 * r, Math.max(0.85 * r, py))
      ctx.fillStyle = '#16223b'
      ctx.strokeStyle = '#fff'
      ctx.lineWidth = Math.max(1, r * 0.14)
      ctx.beginPath()
      ctx.roundRect(bx - r * 0.73, by - r * 0.73, r * 1.46, r * 1.46, r * 0.23)
      ctx.fill()
      ctx.stroke()
      ctx.fillStyle = '#fff'
      ctx.fillText(k, bx, by)
      ctx.beginPath()
      ctx.arc(px, py, r, 0, Math.PI * 2)
      ctx.strokeStyle = '#173050'
      ctx.lineWidth = r * 0.31
      ctx.stroke()
      ctx.strokeStyle = '#fff'
      ctx.lineWidth = r * 0.16
      ctx.stroke()
    }
  }
  return new Promise<Blob>((done, fail) =>
    canvas.toBlob(
      (b) => (b && b.type === 'image/png' ? done(b) : fail(Error('This browser cannot prepare PNGs.'))),
      'image/png',
    ),
  )
}

export async function selectedPreview(strip: Proposal, image: Blob, signal: AbortSignal) {
  const point = strip.samples.find((s) => s.png === image)
  if (!point) throw Error('The selection is no longer available.')
  return withCustomerFrames(strip.file, signal, async (_, grab, run) => {
    const { pixels } = await grab(point.requestedSeconds, -1, point.actualSeconds)
    run.throwIfAborted()
    return encode(pixels)
  })
}

export function exactFrames(strip: Proposal, indices: number[], signal: AbortSignal, pins?: Pins) {
  if (!validPicks(indices, strip.samples.length)) throw Error('Choose five different moments in order.')
  return decodeFive(
    strip.file,
    indices.map((i) => strip.samples[i]),
    signal,
    pins,
    strip.durationSeconds,
  )
}

function decodeFive(
  file: File,
  points: { requestedSeconds: number; actualSeconds: number }[],
  signal: AbortSignal,
  pins?: Pins,
  duration?: number,
) {
  return withCustomerFrames(file, signal, async (info, grab, run) => {
    if (duration !== undefined && info.durationSeconds !== duration)
      throw Error('The video duration changed during review.')
    const frames: Exact[] = []
    for (const point of points) {
      const prior = frames.at(-1)?.seconds ?? -1
      const { pixels, actualSeconds } = await grab(point.requestedSeconds, prior, point.actualSeconds)
      const png = await encode(pixels, pins)
      frames.push({ png, seconds: actualSeconds, digest: await fingerprint(png) })
      run.throwIfAborted()
    }
    return frames
  })
}

const handCodes = Object.fromEntries(
  Object.keys(reaches).flatMap((r) => Object.keys(items).map((v) => [r + v, r + v])),
)
async function guide(part: ReviewGuide['part'], frames: Exact[], nonce?: string): Promise<ReviewGuide> {
  const text = promptFor(frames.length).split(' Return exactly')[0]
  const codes = Object.keys(part === 'look' ? looks : handCodes).join(', ')
  const task =
    text +
    '\n\nReturn only a JSON object with exactly two string fields. Set "choice" to one of ' +
    codes +
    '. Set "check" to '
  const scope = nonce ? ['visit/recheck/1', nonce] : ['visit/1']
  const check = (
    await sha256(JSON.stringify([...scope, part, task, frames.map((f) => f.digest)]))
  ).slice(0, 20)
  return { part, images: frames, check, prompt: task + '"' + check + '". No other text.' }
}

export async function prepareGuides(images: Exact[]): Promise<VisitGuide> {
  if (
    images.length !== 5 ||
    images.some(
      (v, i) =>
        !Number.isFinite(v.seconds) || v.seconds < 0 || (i > 0 && images[i - 1].seconds >= v.seconds),
    )
  )
    throw Error('Select five verified frames in time order.')
  return { look: await guide('look', images.slice(0, 1)), hand: await guide('hand', images.slice(1)) }
}
export function rememberVisit(pack: VisitGuide, selection: Selection): VisitReceipt {
  const checks = {
    seconds: [...pack.look.images, ...pack.hand.images].map((f) => f.seconds),
    look: pack.look.check,
    hand: pack.hand.check,
  }
  if (selection.source === 'sample') return { ...checks, source: 'sample', example: selection.example }
  const { A, B } = selection.pins
  return {
    ...checks,
    source: 'local',
    pins: { A: { x: A.x, y: A.y }, B: { x: B.x, y: B.y } },
  }
}

export async function verifiedVisitPart(
  data: VisitDraft,
  file: File,
  signal: AbortSignal,
  part: ReviewGuide['part'],
  example?: number,
): Promise<VerifiedPart> {
  signal.throwIfAborted()
  if (!data.seen) throw Error('This report is locked for saving.')
  if (!file.size || file.size > TRACK_VIDEO_LIMITS.maxBytes)
    throw Error('Choose a counted clip no larger than 100 MiB.')
  const key = await fingerprint(file)
  signal.throwIfAborted()
  const prior = data.seen.get(key)
  const note = prior?.receipt
  if (
    !prior ||
    !note ||
    note.source !== data.source ||
    (note.source === 'sample' ? example !== note.example : example !== undefined)
  )
    throw Error('This file does not match a counted visit. Choose the original clip.')

  // Re-seek the verified presentation times directly. The decoder requires the
  // exact original VideoFrame timestamp, including for the last frame.
  const points = note.seconds.map((t) => ({ requestedSeconds: t, actualSeconds: t }))
  const frames = await decodeFive(file, points, signal, note.source === 'local' ? note.pins : undefined)
  const pack = await prepareGuides(frames)
  signal.throwIfAborted()
  if (pack.look.check !== note.look || pack.hand.check !== note.hand)
    throw Error('The five pictures no longer match the original selection. No counts changed.')
  // A fresh check prevents a reply from the original task or a different
  // recheck being pasted by mistake, even for identical picture sets.
  const packet =
    data.reader === 'import' ? await guide(part, pack[part].images, crypto.randomUUID()) : pack[part]
  signal.throwIfAborted()
  return { key, prior, reader: data.reader, packet }
}

export function readLookReply(guide: ReviewGuide, answer: string) {
  if (guide.part !== 'look') throw Error('Use the opening picture for a first look.')
  return parseBrowserAnswer(answer, guide.check, looks, 'action').zone as Visit['look']
}

export function readHandReply(guide: ReviewGuide, answer: string): Pick<Visit, 'reach' | 'item'> {
  if (guide.part !== 'hand') throw Error('Use the four later pictures for the hand and product.')
  const hand = parseBrowserAnswer(answer, guide.check, handCodes, 'action').zone
  return { reach: hand[0] as Visit['reach'], item: hand[1] as Visit['item'] }
}

export function readVisitReplies(guide: VisitGuide, lookText: string, handText: string): Visit {
  return { look: readLookReply(guide.look, lookText), ...readHandReply(guide.hand, handText) }
}
export async function guideZIP(guide: ReviewGuide) {
  const files: Record<string, Uint8Array> = { 'read.txt': strToU8(guide.prompt + '\n') }
  for (const [i, f] of guide.images.entries()) {
    const data = new Uint8Array(await f.png.arrayBuffer())
    if (data.length > 8 * 1024 * 1024 || !isGuidePng(data) || (await fingerprint(f.png)) !== f.digest)
      throw Error('An image failed the local check. Review the five pictures again.')
    files[i + 1 + '.png'] = data
  }
  return zipSync(files, { level: 0, mtime: new Date(2000, 0, 1) })
}
