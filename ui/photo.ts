import type { Layout, Method, Point } from './api'
import { zones } from './utils'

export type Shot = {
  width: number
  height: number
  image: string
  digest: string
}
export type PhotoResult = {
  token: string
  zone: string
  reason: string
  point: Point | null
  score: number | null
  method: Method
  model: string
  version: string
  elapsed_ms: number
  cost_usd: number | null
}
export type PhotoItem = {
  file: File
  draft?: string
  unreadable?: boolean
  result?: PhotoResult
  // Only the guide's binding stays with an approved photo. Rebuild the PNG on export.
  queued?: string
  head?: Layout['head']
  previousHead?: Layout['head']
  digest?: string
  width?: number
  height?: number
  // Camera checks fix the frame for every photo when the targets are locked.
  lockedFrame?: Readonly<Pick<Shot, 'width' | 'height'>>
}
export type Period = { view: string; display: string; start: string; end: string }
export type SelectionCounts = {
  selected: number
  pending: number
  duplicate: number
  different_size: number
  unreadable: number
}
export type PhotoSetup = Period & Pick<Shot, 'width' | 'height'> & Pick<Layout, 'corners'>
export type PhotoReport = {
  period?: PhotoSetup
  selection?: SelectionCounts
  method: Method
  model: string
  version: string
  rows: number
  cols: number
  photos: number
  on_shelf: number
  off: number
  unknown: number
  zones: { id: string; name: string; count: number }[]
}
export type SavedPhotoReport = { id: string; title: string; created: number; report: PhotoReport }

export async function sha256(text: string) {
  if (!globalThis.crypto?.subtle)
    throw new Error('Open Sightline in a current browser with Web Crypto support.')
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))
  return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, '0')).join('')
}

/** Decode, orient and redraw locally. The source file's metadata is never copied. */
export async function photoCanvas(file: File): Promise<HTMLCanvasElement> {
  if (
    !['image/jpeg', 'image/png'].includes(file.type) ||
    file.size > 16 * 1024 * 1024 ||
    file.size === 0
  )
    throw Error('Choose a JPEG or PNG up to 16 MiB.')
  // The file picker and drop target may infer type from the extension alone.
  const start = new Uint8Array(await file.slice(0, 8).arrayBuffer())
  const signature = file.type === 'image/png' ? [137, 80, 78, 71, 13, 10, 26, 10] : [255, 216, 255]
  if (!signature.every((value, i) => start[i] === value))
    throw Error('The file content does not match its type. Choose a JPEG or PNG.')
  const image = await createImageBitmap(file, { imageOrientation: 'from-image' }).catch(() => {
    throw Error('This photo could not be opened. Try a different JPEG or PNG.')
  })
  try {
    if (image.width * image.height > 26000000)
      throw Error('Resize this image to at most 26 megapixels before importing it.')
    const scale = Math.min(1280 / Math.max(image.width, image.height), 1)
    const width = Math.round(image.width * scale),
      height = Math.round(image.height * scale)
    if (Math.min(width, height) < 96)
      throw Error(
        'This photo is too small or too narrow. Keep at least 96 pixels on the shorter side after resizing.',
      )
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const context = canvas.getContext('2d', { alpha: false })
    if (!context) throw Error('Open this application in a browser with canvas support.')
    context.fillStyle = '#ffffff'
    context.fillRect(0, 0, width, height)
    context.imageSmoothingQuality = 'high'
    context.drawImage(image, 0, 0, width, height)
    return canvas
  } finally {
    image.close()
  }
}

export async function prepareShot(file: File): Promise<Shot> {
  const canvas = await photoCanvas(file)
  const { width, height } = canvas
  const normalized = canvas.toDataURL('image/jpeg', 0.94).split(',')[1]
  if (!normalized || normalized.length > 4000000)
    throw Error('Could not resize this photo. Try a smaller image.')
  const digest = await sha256(normalized)
  return { width, height, digest, image: normalized }
}

export function previewReport(estimates: PhotoResult[], layout: Layout): PhotoReport {
  const { method, model, version } = estimates[0]
  const count = (id: string) => estimates.filter((r) => r.zone === id).length
  const off = count('off'),
    unknown = count('unknown')
  return {
    method,
    model,
    version,
    rows: layout.rows,
    cols: layout.cols,
    photos: estimates.length,
    on_shelf: estimates.length - off - unknown,
    off,
    unknown,
    zones: zones(layout.rows, layout.cols).map((id) => ({
      id,
      name: layout.names[id] || '',
      count: count(id),
    })),
  }
}

// A photo is reserved from the moment its guide enters a batch. Removing
// the reservation or an estimate makes a duplicate eligible again.
export function photoStatus(items: PhotoItem[], item: PhotoItem) {
  if (item.result) return 'counted'
  if (item.queued) return 'queued'
  if (item.unreadable) return 'unreadable'
  const frame = item.lockedFrame ?? items.find((i) => i.result || i.queued)
  if (!frame || !item.digest) return 'pending'
  if (frame.width !== item.width || frame.height !== item.height) return 'different size'
  if (items.some((i) => (i.result || i.queued) && i.digest === item.digest)) return 'duplicate'
  return 'pending'
}
export function nextUnanalysed(items: PhotoItem[], index: number) {
  for (let step = 1; step <= items.length; step++) {
    const i = (index + step) % items.length
    if (photoStatus(items, items[i]) === 'pending') return i
  }
  return -1
}

export function selectionCounts(items: PhotoItem[]): SelectionCounts {
  const result = { selected: items.length, pending: 0, duplicate: 0, different_size: 0, unreadable: 0 }
  for (const item of items) {
    const state = photoStatus(items, item)
    if (state === 'queued') result.pending++
    else if (state !== 'counted') result[state === 'different size' ? 'different_size' : state]++
  }
  return result
}

export function selectionSummary({ photos, selection: s }: Pick<PhotoReport, 'photos' | 'selection'>) {
  if (!s) return photos + ' analyzed · Original selection size unavailable'
  const skipped = [
    s.duplicate && s.duplicate + (s.duplicate === 1 ? ' duplicate' : ' duplicates'),
    s.different_size && s.different_size + ' different size',
    s.unreadable && s.unreadable + ' unreadable',
    s.pending && s.pending + ' pending',
  ].filter(Boolean)
  return (
    photos +
    ' of ' +
    s.selected +
    ' selected photos analyzed' +
    (skipped.length ? ' · ' + skipped.join(' · ') : '')
  )
}
