import { api, ApiError, type Box, type Layout } from './api'
import { guideCheck } from './handoff'
import { makeGuide } from './photoBatch'
import { photoStatus, prepareShot, type PhotoItem, type PhotoResult, type Shot } from './photo'
import { grid, zones } from './utils'

type HeadSuggestion =
  { status: 'suggested'; head: Box } | { status: 'multiple' | 'missing' | 'invalid'; head: null }

type Frame = Pick<Shot, 'width' | 'height'>
type Bound = Frame & Pick<Shot, 'digest'>
export type Candidate = { index: number; image: Bound; head: Box; preview: string; original: boolean }
export type Omitted = {
  index: number
  reason: string
  image?: Bound
  unreadable?: boolean
  canDraw?: boolean
}
export type HeadCard = Candidate | Omitted
export type GroupMethod = 'manual' | 'gaze'

const checkBox = (b: Box) =>
  Array.isArray(b) &&
  b.length === 4 &&
  b.every((x) => Number.isFinite(x) && x >= 0 && x <= 1) &&
  b[2] - b[0] >= 0.0199999 &&
  b[3] - b[1] >= 0.0199999

export async function suggestHead(shot: Shot, layout: Layout, signal?: AbortSignal) {
  const value = await api<HeadSuggestion>(
    '/api/photos/suggest-head',
    'POST',
    { image: shot.image, layout, permission: true },
    signal,
  )
  if (value.status === 'suggested') {
    if (!checkBox(value.head)) throw Error('Check this head by hand. The detected box is out of bounds.')
  } else if (!['multiple', 'missing', 'invalid'].includes(value.status) || value.head !== null) {
    throw Error('Unexpected response from the local head detector.')
  }
  return value
}

export function reviewTargets(items: PhotoItem[]) {
  return items.flatMap((item, i) => (!item.draft && photoStatus(items, item) === 'pending' ? [i] : []))
}

const dimensionsMatch = (a: Frame, b: Frame) => a.width === b.width && a.height === b.height
const samePhoto = (a: Bound, b: Bound) => dimensionsMatch(a, b) && a.digest === b.digest
const conflict = 'This picture has changed. Return to the survey and check the original file.'

/** Keep a small context view and close-up, never an array of full-sized JPEGs. */
async function thumbnail(shot: Shot, layout: Layout) {
  const picture = new Image()
  picture.src = 'data:image/jpeg;base64,' + shot.image
  await picture.decode()
  const canvas = document.createElement('canvas')
  canvas.width = 640
  canvas.height = 238
  const ctx = canvas.getContext('2d', { alpha: false })
  if (!ctx) throw Error('This browser could not draw a preview.')
  ctx.fillStyle = '#122139'
  ctx.fillRect(0, 0, 640, 238)
  const [l, t, r, b] = layout.head
  const { width: w, height: h } = shot
  ctx.imageSmoothingQuality = 'high'
  const scale = Math.min(420 / w, 238 / h)
  ctx.save()
  ctx.translate((420 - w * scale) / 2, (238 - h * scale) / 2)
  ctx.drawImage(picture, 0, 0, w * scale, h * scale)
  ctx.beginPath()
  for (const points of Object.values(grid(layout))) {
    points.forEach(([x, y], i) => {
      if (i === 0) ctx.moveTo(x * w * scale, y * h * scale)
      else ctx.lineTo(x * w * scale, y * h * scale)
    })
    ctx.closePath()
  }
  function outline(pen: CanvasRenderingContext2D, color: string, width: number) {
    pen.strokeStyle = '#0b1525bb'
    pen.lineWidth = width + 2
    pen.stroke()
    pen.strokeStyle = color
    pen.lineWidth = width
    pen.stroke()
  }
  outline(ctx, '#8cfff5', 2)
  const x = l * w,
    y = t * h,
    bw = (r - l) * w,
    bh = (b - t) * h
  ctx.beginPath()
  ctx.rect(x * scale, y * scale, bw * scale, bh * scale)
  outline(ctx, '#ffb347', 4)
  ctx.restore()
  // Leave context around the actual head. A tight crop can hide clipped hair.
  const zoom = Math.min(176 / bw, 196 / bh)
  ctx.save()
  ctx.beginPath()
  ctx.rect(424, 0, 216, 238)
  ctx.clip()
  ctx.translate(532 - (x + bw / 2) * zoom, 119 - (y + bh / 2) * zoom)
  ctx.drawImage(picture, 0, 0, w * zoom, h * zoom)
  ctx.beginPath()
  ctx.rect(x * zoom, y * zoom, bw * zoom, bh * zoom)
  outline(ctx, '#ffb347', 3)
  ctx.restore()
  return canvas.toDataURL('image/jpeg', 0.89)
}

type Scan = {
  items: PhotoItem[]
  index: number
  frame: Frame
  layout: Layout
  previous: HeadCard[]
  signal: AbortSignal
}

export async function scanHead({
  items,
  index,
  frame,
  layout,
  previous,
  signal,
}: Scan): Promise<HeadCard> {
  signal.throwIfAborted()
  const item = items[index]
  if (!item || item.draft || item.result || item.queued || item.unreadable)
    throw Error('Choose an unanalysed picture without a draft.')
  const shot = await prepareShot(item.file).catch(() => undefined)
  signal.throwIfAborted()
  if (!shot) return { index, reason: 'Could not open picture', unreadable: true }
  const { width, height, digest } = shot
  const image = { width, height, digest }
  if (item.digest && item.digest !== digest) return { index, reason: 'File changed · check original' }
  if (!dimensionsMatch(shot, frame)) return { index, image, reason: 'Different image size' }
  const copy = items.findIndex((s) => (s.queued || s.result) && s.digest === digest)
  const earlier = previous.find((c) => c.image?.digest === digest)
  if (copy !== -1 || earlier)
    return { index, image, reason: 'Copy of photo ' + ((copy !== -1 ? copy : earlier!.index) + 1) }
  // This path must never replace a box the operator drew or already requested.
  const original = !!item.head
  let head: Box
  if (original) head = item.head!
  else {
    let proposal: HeadSuggestion
    try {
      proposal = await suggestHead(shot, layout, signal)
    } catch (error) {
      signal.throwIfAborted()
      // A rejected image can still be marked by hand. Keep transport and
      // service failures retryable without submitting the rest of the batch.
      if (error instanceof ApiError && error.status === 422)
        return { index, image, canDraw: true, reason: 'Detector could not read this photo' }
      throw error
    }
    signal.throwIfAborted()
    if (proposal.status !== 'suggested')
      return {
        index,
        image,
        canDraw: true,
        reason: {
          multiple: 'Several heads',
          missing: 'No head found',
          invalid: 'Box too small or out of bounds',
        }[proposal.status],
      }
    head = proposal.head
  }
  if (!checkBox(head)) return { index, image, canDraw: true, reason: 'Check the existing box' }
  const preview = await thumbnail(shot, { ...layout, head })
  signal.throwIfAborted()
  return { index, image, head, preview, original }
}

/** Preserve a confirmed manual edit even if the operator leaves it unchecked for later.
 * Never retain thumbnails or unaccepted detector suggestions on the survey. */
export function scannedItems(items: PhotoItem[], cards: HeadCard[]) {
  const list = items.slice()
  cards.forEach((card) => {
    if (card.image || ('unreadable' in card && card.unreadable)) {
      const entry = list[card.index]
      if (entry.result || entry.queued || entry.draft) return
      const correction =
        'head' in card && card.original && card.head !== entry.head
          ? { head: card.head, previousHead: undefined }
          : {}
      list[card.index] = { ...entry, ...card.image, ...correction, unreadable: !card.image }
    }
  })
  return list
}

export async function openReviewedPhoto(item: PhotoItem, card: HeadCard) {
  if (!card.image || !('head' in card || card.canDraw)) throw Error('Review this photo in the survey.')
  return reopenPhoto(item.file, card.image)
}

// Only an issue with this input is safe to skip. Server and estimator errors stop the run.
export class UnavailablePhoto extends Error {}

async function reopenPhoto(file: File, expected: Bound) {
  const shot = await prepareShot(file).catch(() => undefined)
  if (!shot || !samePhoto(shot, expected)) throw new UnavailablePhoto(conflict)
  return shot
}

export async function editedCard(index: number, shot: Shot, layout: Layout): Promise<Candidate> {
  if (!checkBox(layout.head)) throw Error('Fit the box around one whole head.')
  const { width, height, digest } = shot
  return {
    index,
    image: { width, height, digest },
    head: layout.head,
    preview: await thumbnail(shot, layout),
    original: true,
  }
}

type Approval = {
  card: Candidate
  items: PhotoItem[]
  layout: Layout
  method: GroupMethod
  signal: AbortSignal
  expected?: Pick<PhotoResult, 'model' | 'version'>
}

const text = (value: string) => typeof value === 'string' && value.trim().length > 0
const unit = (value: number) => Number.isFinite(value) && value >= 0 && value <= 1

async function predictLocal(
  shot: Shot,
  layout: Layout,
  signal: AbortSignal,
  expected?: Approval['expected'],
) {
  signal.throwIfAborted()
  const result = await api<PhotoResult>(
    '/api/photos/predict',
    'POST',
    { image: shot.image, layout, permission: true, method: 'gaze', consent: false, answer: '' },
    signal,
  )
  signal.throwIfAborted()
  if (
    result?.method !== 'gaze' ||
    !text(result.model) ||
    !text(result.version) ||
    !text(result.token) ||
    ![...zones(layout.rows, layout.cols), 'unknown', 'off'].includes(result.zone)
  )
    throw Error('Could not verify the local estimate. Check this picture individually.')
  if (expected && (expected.model !== result.model || expected.version !== result.version))
    throw Error('The estimator has changed. Return to the survey and check the model version.')
  return result
}

export const hasManualResult = (item: PhotoItem) =>
  item.result?.method === 'manual' && !item.queued && !item.draft

/** Reuse the accepted head and grid only. Never replace or transmit the imported answer. */
export async function pairedEstimate(
  item: PhotoItem,
  { rows, cols, corners }: Layout,
  signal: AbortSignal,
  expected?: Approval['expected'],
) {
  signal.throwIfAborted()
  const { head, digest, width, height } = item
  if (
    !hasManualResult(item) ||
    !head ||
    !checkBox(head) ||
    item.previousHead ||
    !digest ||
    !width ||
    !height
  )
    throw new UnavailablePhoto('Check the approved head and original photo for this imported answer.')
  const shot = await reopenPhoto(item.file, { digest, width, height })
  const result = await predictLocal(shot, { rows, cols, corners, head, names: {} }, signal, expected)
  const { point, score } = result
  if (
    !text(result.reason) ||
    !Number.isFinite(result.elapsed_ms) ||
    result.elapsed_ms < 0 ||
    result.cost_usd !== null ||
    (point !== null && (!Array.isArray(point) || point.length !== 2 || !point.every(unit))) ||
    (score !== null && !unit(score))
  )
    throw Error('Could not verify the local estimate. Try again with the same local model.')
  return result
}

/** One explicitly accepted box at a time. This path has no paid method. */
export async function processHead({
  card,
  items,
  layout,
  method,
  signal,
  expected,
}: Approval): Promise<PhotoItem[]> {
  signal.throwIfAborted()
  const { index, head } = card
  const item = items[index]
  if (method !== 'manual' && method !== 'gaze') throw Error('Choose a local estimate or a guide.')
  if (
    !item ||
    item.draft ||
    !checkBox(head) ||
    photoStatus(items, item) !== 'pending' ||
    item.digest !== card.image.digest ||
    item.width !== card.image.width ||
    item.height !== card.image.height
  )
    throw Error('Return to the survey to check the marked picture.')
  const previous = items.find((i) => i.result)?.result
  if ((previous && previous.method !== method) || (method !== 'manual' && items.some((i) => i.queued)))
    throw Error('Use the same method for every picture.')
  const shot = await openReviewedPhoto(item, card)
  signal.throwIfAborted()
  const marked = { ...layout, head }
  const approved: PhotoItem = { ...item, head, previousHead: undefined }
  if (method === 'manual') {
    const guide = await makeGuide(shot, marked, signal)
    const check = guideCheck(guide.prompt)
    if (items.some((i) => i.queued === check)) throw Error('This picture is already in the batch.')
    approved.queued = check
  } else {
    approved.result = await predictLocal(shot, marked, signal, previous ?? expected)
  }
  signal.throwIfAborted()
  const updated = items.slice()
  updated[index] = approved
  return updated
}
