/** Check measured QR ink against dimensions supplied by the operator. Only lengths
 * leave this module. Coordinates and the setup image stay in the scan dialog. */
import type { Point } from './api'
import { diagonalCentre, marks, validMarks, type MarkResult } from './markerGeometry'
import { planeMap } from './utils'

type Dimensions = { width: number; height: number }
const unitCorners: Point[] = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
]
const median = (items: number[]) => {
  const sorted = [...items].sort((a, b) => a - b)
  const half = Math.floor(sorted.length / 2)
  return (sorted[half - 1] + sorted[half]) / 2
}

function rectifier(centres: Point[], { width, height }: Dimensions) {
  // Solve for (u, v) in project(centres, u, v). Ink extends outside the shelf,
  // so do not clamp to [0, 1]. A point across the horizon is not usable.
  const { xx, xy, x, yx, yy, y, g, h } = planeMap(centres)
  return ([px, py]: Point): Point | null => {
    const a = xx - g * px,
      b = xy - h * px,
      c = yx - g * py,
      d = yy - h * py
    const det = a * d - b * c
    if (!Number.isFinite(det) || Math.abs(det) < 1e-10) return null
    const u = ((px - x) * d - (py - y) * b) / det
    const v = ((py - y) * a - (px - x) * c) / det
    const scale = 1 + g * u + h * v
    if (!Number.isFinite(scale) || scale < 1e-8) return null
    return [1000 * width * u, 1000 * height * v]
  }
}
function stats(points: Point[], print: number, id: (typeof marks)[number]) {
  const vectors = points.map(([x, y], i): Point => {
    const next = points[(i + 1) % 4]
    return [next[0] - x, next[1] - y]
  })
  const edges = vectors.map((v) => Math.hypot(...v))
  // Mean opposite (reversed) edge vectors form the columns of a 2x2
  // transform of a unit square. Row norms isolate axis stretches even
  // for a square print turned in-plane, or a different start vertex.
  const axis = (i: 0 | 1) => Math.hypot(vectors[0][i] - vectors[2][i], vectors[1][i] - vectors[3][i]) / 2
  const worst = Math.max(...edges.map((n) => Math.abs(n / print - 1))) * 100
  return { id, edges, median: median(edges), alongWidth: axis(0), alongHeight: axis(1), worst }
}

function pointOk(q: Point[]) {
  return (
    q.length === 4 &&
    q.every((p) => p.length === 2 && p.every((x) => Number.isFinite(x) && x >= 0 && x <= 1))
  )
}

export function cardScale(scan: MarkResult, dimensions: Dimensions, inkMm: number) {
  const { corners, quads, reason, duplicates, found } = scan
  if (
    reason ||
    duplicates.length ||
    found.length !== 4 ||
    !marks.every((label) => found.includes(label)) ||
    !corners ||
    !pointOk(corners) ||
    !validMarks(corners) ||
    quads.length !== 4 ||
    ![dimensions.width, dimensions.height].every((n) => n >= 0.1 && n <= 20) ||
    !(inkMm > 0) ||
    !Number.isFinite(inkMm)
  )
    return null
  const unproject = rectifier(corners, dimensions)
  const cards = []
  for (const [i, q] of quads.entries()) {
    if (!q || !pointOk(q)) return null
    const centre = diagonalCentre(q)
    const [x, y] = corners[i]
    // A user adjustment, different scan, or switched card invalidates this measurement.
    if (!centre || Math.hypot(x - centre[0], y - centre[1]) > 1e-8) return null
    const metric = q.map(unproject).filter((p): p is Point => p !== null)
    if (metric.length !== 4) return null
    const middle = diagonalCentre(metric)
    const [u, v] = unitCorners[i]
    if (
      !middle ||
      Math.hypot(middle[0] - 1000 * dimensions.width * u, middle[1] - 1000 * dimensions.height * v) >
        1e-3
    )
      return null
    const card = stats(metric, inkMm, marks[i])
    if (!card.edges.every((n) => Number.isFinite(n) && n > 1e-6) || !Number.isFinite(card.worst))
      return null
    cards.push(card)
  }
  const all = cards.flatMap((c) => c.edges)
  const alongWidth = median(cards.map((c) => c.alongWidth))
  const alongHeight = median(cards.map((c) => c.alongHeight))
  return {
    inkMm,
    cards,
    median: median(all),
    min: Math.min(...all),
    max: Math.max(...all),
    alongWidth,
    alongHeight,
    widthError: 100 * (alongWidth / inkMm - 1),
    heightError: 100 * (alongHeight / inkMm - 1),
    worst: Math.max(...cards.map((c) => c.worst)),
  }
}
export type CardScale = NonNullable<ReturnType<typeof cardScale>>
