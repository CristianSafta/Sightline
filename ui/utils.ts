import { type Metrics, type Layout, type Point, type Run, type Study, runName } from './api'

export const clamp = (n: number, min = 0, max = 1) => Math.max(min, Math.min(max, n))
export const seconds = (ms: number, precision = 1) => (ms / 1000).toFixed(precision) + 's'
export const percent = (ratio: number | null | undefined, places = 0) =>
  ratio == null ? '—' : (ratio * 100).toFixed(places) + '%'
export const clock = (ms: number, precision = 1) => {
  const divisor = 10 ** precision
  const ticks = Math.round((ms / 1000) * divisor)
  return (
    Math.floor(ticks / 60 / divisor)
      .toString()
      .padStart(2, '0') +
    ':' +
    ((ticks / divisor) % 60).toFixed(precision).padStart(precision ? 3 + precision : 2, '0')
  )
}
export const rangeText = ([a, b]: [number, number]) => clock(a) + ' – ' + clock(b)
export const when = (ms: number) =>
  new Date(ms).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
export const zoneName = (layout: Layout, id: string | null | undefined) => {
  if (!id) return 'Unlabelled'
  if (id === 'unknown') return 'Unknown'
  if (id === 'off') return 'Off shelf'
  return layout.names[id] || 'Zone ' + id
}
export const runTitle = (run: Run) =>
  runName(run) + (run.bundled ? ' · Sample' : ' · ' + when(run.created))
export const unscoredShelfTime = (m: Metrics) =>
  m.on_shelf_ms -
  Object.entries(m.predicted_ms).reduce((sum, [id, time]) => sum + (id.length === 2 ? time : 0), 0)
export const refName = (study: Study) => (study.reference_kind === 'scripted' ? 'Scripted' : 'Reviewer')
export const focusWindow = (study: Study, time: number) =>
  clamp(Math.floor(time / 500), 0, study.windows.length - 1)
export const middle = ([a, b]: [number, number]) => Math.floor((a + b) / 2)
export const zones = (rows: number, cols: number) =>
  Array.from(
    { length: rows * cols },
    (_, i) => String.fromCharCode(65 + Math.floor(i / cols)) + ((i % cols) + 1),
  )
export const keyColor = (id: string | null, layout: Layout) => {
  if (!id) return '#e7eaf0'
  if (id === 'off') return '#8490a3'
  if (id === 'unknown') return '#d6dbe4'
  const ix = (id.charCodeAt(0) - 65) * layout.cols + Number(id[1]) - 1
  return [
    '#3764ee',
    '#04a9a5',
    '#ff9341',
    '#9662d8',
    '#e65577',
    '#5b98d9',
    '#80aa50',
    '#d077d3',
    '#e5b03a',
    '#7d79cc',
    '#338973',
    '#c95a42',
    '#477aaa',
    '#818b36',
    '#ce8b60',
    '#786585',
  ][ix]
}
// Projective map from the unit square to a clockwise convex image quadrilateral.
// The API returns its OpenCV equivalent on save. Preview uses this while dragging.
export function planeMap(q: Point[]) {
  const [[x, y], [x1, y1], [x2, y2], [x3, y3]] = q
  const a = x1 - x2,
    b = x3 - x2,
    c = x - x1 + x2 - x3
  const d = y1 - y2,
    e = y3 - y2,
    f = y - y1 + y2 - y3
  const det = a * e - b * d
  if (Math.abs(det) < 1e-10) return { xx: 0, xy: 0, x, yx: 0, yy: 0, y, g: 0, h: 0 }
  const g = (c * e - f * b) / det,
    h = (a * f - d * c) / det
  return {
    xx: x1 - x + g * x1,
    xy: x3 - x + h * x3,
    x,
    yx: y1 - y + g * y1,
    yy: y3 - y + h * y3,
    y,
    g,
    h,
  }
}
export function project(q: Point[], u: number, v: number): Point {
  const { xx, xy, x, yx, yy, y, g, h } = planeMap(q)
  const scale = 1 + g * u + h * v
  return [(x + xx * u + xy * v) / scale, (y + yx * u + yy * v) / scale]
}
export function grid(l: Pick<Layout, 'corners' | 'rows' | 'cols'>): Record<string, Point[]> {
  return Object.fromEntries(
    zones(l.rows, l.cols).map((id, i) => {
      const c = i % l.cols,
        r = Math.floor(i / l.cols)
      return [
        id,
        [
          [0, 0],
          [1, 0],
          [1, 1],
          [0, 1],
        ].map(([x, y]) => project(l.corners, (c + x) / l.cols, (r + y) / l.rows)),
      ]
    }),
  )
}
export function validQuad(q: Point[]) {
  let area = 0
  for (let i = 0; i < 4; i++) {
    const [x, y] = q[i],
      [bx, by] = q[(i + 1) % 4],
      [cx, cy] = q[(i + 2) % 4]
    if ((bx - x) * (cy - by) - (by - y) * (cx - bx) < 0.001) return false
    area += x * by - y * bx
  }
  return area >= 0.02
}
export function firstInZone(study: Study, run: Run, id: string, after = -1): number {
  const hits =
    run.result?.observations.flatMap((o, i, arr) =>
      o.zone === id && (!i || arr[i - 1].zone !== id) ? [middle(study.windows[i])] : [],
    ) ?? []
  return hits.find((t) => t > after) ?? hits[0] ?? -1
}
export function contiguous(
  study: Study,
  run: Run,
  index: number,
  comparison: readonly (string | null)[],
) {
  const o = run.result!.observations
  const same = (i: number) =>
    o[i].zone === o[index].zone && comparison[i] === comparison[index] && o[i].reason === o[index].reason
  let a = index,
    b = index
  while (a > 0 && same(a - 1)) a--
  while (b < o.length - 1 && same(b + 1)) b++
  return [study.windows[a][0], study.windows[b][1]] as [number, number]
}

// This experiment deliberately permutes unique product names. In ordinary
// studies a name alone is not a reliable product ID.
export function studyPermutation(first: Layout, second: Layout) {
  if (first.rows !== second.rows || first.cols !== second.cols) return null
  const keys = zones(first.rows, first.cols)
  const positions = new Map(keys.map((id) => [second.names[id], id]))
  if (positions.size !== keys.length || new Set(keys.map((id) => first.names[id])).size !== keys.length)
    return null
  if (keys.some((id) => !first.names[id]?.trim() || !positions.has(first.names[id]))) return null
  return keys.map((id) => ({
    name: first.names[id],
    before: id,
    after: positions.get(first.names[id])!,
  }))
}
