import { api, type Layout, type Method } from './api'
import { browserGuide, browserImport, type Guide } from './browserPhoto'
import { prepareShot, type PhotoItem, type Shot, type PhotoResult } from './photo'
import { portable } from './portable'
import { GuideArchive, PER_ZIP, type Reply } from './handoff'
import { zones } from './utils'

const nonblank = (value: string) => typeof value === 'string' && value.trim().length > 0
const unit = (value: number) => Number.isFinite(value) && value >= 0 && value <= 1

// Check the response before it can replace a draft or enter a locked camera check.
export function validatePhotoResult(
  result: PhotoResult,
  layout: Pick<Layout, 'rows' | 'cols'>,
  method: Method,
) {
  if (
    result?.method !== method ||
    !nonblank(result.model) ||
    !nonblank(result.version) ||
    !nonblank(result.reason) ||
    (!portable && !nonblank(result.token)) ||
    ![...zones(layout.rows, layout.cols), 'off', 'unknown'].includes(result.zone) ||
    !Number.isFinite(result.elapsed_ms) ||
    result.elapsed_ms < 0 ||
    (result.cost_usd !== null &&
      (method !== 'astra' || !Number.isFinite(result.cost_usd) || result.cost_usd < 0)) ||
    (result.point !== null &&
      (!Array.isArray(result.point) || result.point.length !== 2 || !result.point.every(unit))) ||
    (result.score !== null && !unit(result.score))
  )
    throw Error(
      'Could not verify the estimate for this method and grid.' +
        (method === 'astra' ? ' Any charges still apply.' : ''),
    )
}

export async function makeGuide(shot: Shot, layout: Layout, signal?: AbortSignal) {
  if (portable) return browserGuide(shot, layout)
  return api<Guide>('/api/photos/guide', 'POST', { image: shot.image, layout, permission: true }, signal)
}

export async function manualAnswer(
  shot: Shot,
  layout: Layout,
  answer: string,
  practice: boolean,
  signal?: AbortSignal,
) {
  if (portable) return browserImport(shot, layout, answer, practice)
  return api<PhotoResult>(
    '/api/photos/predict',
    'POST',
    {
      image: shot.image,
      layout,
      permission: true,
      method: 'manual',
      consent: false,
      answer,
    },
    signal,
  )
}

export function approvedPhotos(items: PhotoItem[]) {
  const checks = new Map<string, number>()
  items.forEach((item, index) => {
    if (!item.queued) return
    if (checks.has(item.queued) || !item.head || !item.digest || item.result)
      throw Error('Check the queued photos. Each needs its own approved guide.')
    checks.set(item.queued, index)
  })
  return checks
}

type Action = {
  items: PhotoItem[]
  grid: Layout
  signal: AbortSignal
  progress: (n: number) => void
}

async function approvedPhoto({ items, grid, signal }: Action, index: number) {
  signal.throwIfAborted()
  const item = items[index]
  if (!item.queued || !item.head || item.result) throw Error('Check the photos in this batch first.')
  // Reopen the file when needed. Keep at most one resized JPEG and its guide
  // active instead of pinning a full set of base64 data URLs in state.
  const shot = await prepareShot(item.file).catch(() => undefined)
  if (!shot || shot.digest !== item.digest || shot.width !== item.width || shot.height !== item.height) {
    throw Error(
      'Photo ' +
        (index + 1) +
        ' changed or could not be read. Remove it from the batch and check the file.',
    )
  }
  signal.throwIfAborted()
  return { shot, layout: { ...grid, head: item.head }, check: item.queued }
}

export async function archiveGuides(action: Action, positions: number[]) {
  if (!positions.length || positions.length > PER_ZIP)
    throw Error('Choose a batch of up to ' + PER_ZIP + ' photos.')
  const archive = new GuideArchive()
  for (const [step, i] of positions.entries()) {
    const { shot, layout, check } = await approvedPhoto(action, i)
    const guide = await makeGuide(shot, layout, action.signal)
    action.signal.throwIfAborted()
    archive.add(i, check, guide)
    action.progress(step + 1)
  }
  return archive.finish()
}

export async function applyReplies(action: Action, replies: Reply[]) {
  // Manual estimates have no durable side effects. Commit to the UI only
  // after every reply in this submission passes the real single-photo checks.
  const updated = action.items.slice()
  const seen = new Set<number>()
  for (const [step, { index, answer }] of replies.entries()) {
    if (seen.has(index)) throw Error('This photo has two answers.')
    seen.add(index)
    const { shot, layout } = await approvedPhoto(action, index)
    const result = await manualAnswer(shot, layout, answer, false, action.signal)
    action.signal.throwIfAborted()
    validatePhotoResult(result, layout, 'manual')
    updated[index] = {
      ...updated[index],
      result,
      queued: undefined,
      draft: undefined,
      previousHead: undefined,
    }
    action.progress(step + 1)
  }
  const first = updated.find((i) => i.result)?.result
  if (
    !first ||
    updated.some(
      ({ result: r }) =>
        r && (r.method !== first.method || r.model !== first.model || r.version !== first.version),
    )
  )
    throw Error('These answers use different estimator versions. Import them in a separate survey.')
  return updated
}
