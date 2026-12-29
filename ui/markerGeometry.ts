/** Numeric half-pixel convention shared by the marker experiment and setup worker. */
import type { Point } from './api'
import type { InitOutput } from '../spatial/markers/sightline_marks.js'

export const marks = ['TL', 'TR', 'BR', 'BL'] as const
export type MarkResult = {
  found: string[]
  duplicates: string[]
  corners: Point[] | null
  quads: (Point[] | null)[]
  reason: 'missing' | 'duplicate' | 'geometry' | null
}
export function diagonalCentre([a, b, c, d]: Point[]): Point | null {
  const x = c[0] - a[0],
    y = c[1] - a[1],
    u = d[0] - b[0],
    v = d[1] - b[1]
  const det = x * v - u * y
  if (Math.abs(det) < 1e-10) return null
  const t = ((b[0] - a[0]) * v - (b[1] - a[1]) * u) / det
  const s = ((b[0] - a[0]) * y - (b[1] - a[1]) * x) / det
  if (!(t > 0 && t < 1 && s > 0 && s < 1)) return null
  return [a[0] + t * x, a[1] + t * y]
}
export function validMarks(points: Point[]) {
  if (points.length !== 4 || !points.flat().every((n) => n >= 0 && n <= 1)) return false
  const [tl, tr, br, bl] = points
  if (!(tl[0] < tr[0] && bl[0] < br[0] && tl[1] < bl[1] && tr[1] < br[1])) return false
  let area = 0
  for (const [i, [x, y]] of points.entries()) {
    const [a, b] = points[(i + 1) % 4],
      [c, d] = points[(i + 2) % 4]
    if ((a - x) * (d - b) - (b - y) * (c - a) < 0.001) return false
    area += x * b - y * a
  }
  return area >= 0.02
}
export function decodeMarks(wasm: InitOutput, gray: Uint8Array, w: number, h: number): MarkResult {
  if (!Number.isInteger(w) || !Number.isInteger(h) || w * h !== gray.length)
    throw Error('Invalid setup image.')
  const begin = wasm.reserve_image(w, h)
  if (!begin) throw Error('The setup image is too small or large.')
  new Uint8Array(wasm.memory.buffer, begin, gray.length).set(gray)
  const mask = wasm.scan(w, h)
  const found = marks.filter((_, i) => mask & (1 << i))
  const duplicates = marks.filter((_, i) => mask & (1 << (4 + i)))
  // Corner zero is the centre of pixel zero in QR Lab. The survey runs
  // from the outer edge of the first pixel to the outer edge of the last.
  const quads = marks.map((_, i) =>
    mask & (1 << i)
      ? Array.from({ length: 4 }, (_, c): Point => [
          (wasm.read_corner(i, c, 0) + 0.5) / w,
          (wasm.read_corner(i, c, 1) + 0.5) / h,
        ])
      : null,
  )
  const detail = { found, duplicates, quads }
  if (duplicates.length) return { ...detail, corners: null, reason: 'duplicate' }
  if (found.length !== 4) return { ...detail, corners: null, reason: 'missing' }
  const corners = quads.map((q) => q && diagonalCentre(q)).filter((p): p is Point => !!p)
  if (!validMarks(corners)) return { ...detail, corners: null, reason: 'geometry' }
  return { ...detail, corners, reason: null }
}

// Pixel-centre aligned bilinear enlargement. Consistent in Node and browsers.
function enlarge(source: Uint8Array, w: number, h: number, width: number, height: number) {
  const out = new Uint8Array(width * height)
  const xpos = Array.from({ length: width }, (_, i) =>
    Math.min(w - 1, Math.max(0, ((i + 0.5) * w) / width - 0.5)),
  )
  for (let y = 0; y < height; y++) {
    const v = Math.min(h - 1, Math.max(0, ((y + 0.5) * h) / height - 0.5))
    const y0 = Math.floor(v),
      dy = v - y0,
      top = y0 * w,
      bottom = Math.min(y0 + 1, h - 1) * w
    for (let x = 0; x < width; x++) {
      const u = xpos[x],
        l = Math.floor(u),
        r = Math.min(l + 1, w - 1),
        dx = u - l
      const a = source[top + l] * (1 - dx) + source[top + r] * dx
      const b = source[bottom + l] * (1 - dx) + source[bottom + r] * dx
      out[y * width + x] = Math.round(a * (1 - dy) + b * dy)
    }
  }
  return out
}

export function scanMarks(wasm: InitOutput, gray: Uint8Array, w: number, h: number) {
  const first = decodeMarks(wasm, gray, w, h)
  const scale = Math.min(3, 1920 / Math.max(w, h))
  if (first.reason !== 'missing' || scale <= 1) return { ...first, attempts: 1 }
  const width = Math.round(w * scale),
    height = Math.round(h * scale)
  const retry = decodeMarks(wasm, enlarge(gray, w, h, width, height), width, height)
  if (!retry.corners) {
    return {
      ...(retry.reason === 'missing' && first.found.length > retry.found.length ? first : retry),
      attempts: 2,
    }
  }
  for (const [i, q] of first.quads.entries()) {
    if (!q) continue
    const p = diagonalCentre(q)
    const [x, y] = retry.corners[i]
    if (!p || Math.hypot((x - p[0]) * w, (y - p[1]) * h) > 3) {
      return { ...first, corners: null, reason: 'geometry' as const, attempts: 2 }
    }
  }
  return { ...retry, attempts: 2 }
}
