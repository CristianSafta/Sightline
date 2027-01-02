import type { Box } from './api'
import { initial } from './Calibration'
import { suggestHead } from './headBatch'
import { prepareShot } from './photo'

// Only the opening frame supplies pixels. The detector gives a head box, not
// eye landmarks. Enlarge a band across it without guessing a gaze direction.
export function detailRegion(width: number, height: number, head: Box) {
  const [l, t, r, b] = head
  const cx = (l + r) / 2
  if (cx > 0.35 && cx < 0.65) return
  const x = Math.round(l * width)
  const top = Math.round(t * height)
  const w = Math.round(r * width) - x
  const h = Math.round(b * height) - top
  if (w < 64 || h < 72) return
  const y = top + Math.floor(0.3 * h)
  const band = Math.floor(0.7 * h) - (y - top)
  const scale = Math.min(3, (0.4 * width) / w, (0.27 * height) / band)
  if (scale < 1.25) return
  const dw = Math.round(w * scale)
  const dh = Math.round(band * scale)
  const dx = cx < 0.5 ? 0 : width - dw
  const dy = height - dh
  // Stay below the original head on the same side, away from the central shelf.
  if (dy < top + h + 12) return
  return { x, y, w, band, dx, dy, dw, dh }
}

export async function openingDetail(png: Blob, signal: AbortSignal): Promise<Blob | undefined> {
  try {
    signal.throwIfAborted()
    const shot = await prepareShot(new File([png], 'opening.png', { type: 'image/png' }))
    signal.throwIfAborted()
    // The existing local detector only uses the image. Its photo endpoint
    // also requires a valid layout, which never goes to the visit reader.
    const { head } = await suggestHead(shot, initial(), signal)
    if (!head) return
    const { width, height } = shot
    const region = detailRegion(width, height, head)
    if (!region) return
    const { x, y, w, band, dx, dy, dw, dh } = region
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d', { alpha: false })
    if (!ctx) return
    const original = await createImageBitmap(png)
    try {
      signal.throwIfAborted()
      ctx.drawImage(original, 0, 0)
      ctx.fillStyle = '#ebebeb'
      ctx.fillRect(dx - 4, dy - 4, dw + 8, dh + 8)
      ctx.imageSmoothingQuality = 'high'
      ctx.drawImage(original, x, y, w, band, dx, dy, dw, dh)
    } finally {
      original.close()
    }
    const result = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/png'))
    signal.throwIfAborted()
    return result || undefined
  } catch {
    // An optional local step must never cause another metered selection.
    signal.throwIfAborted()
    return undefined
  }
}
