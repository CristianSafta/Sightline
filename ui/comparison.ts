import type { Catalog, Layout, Method } from './api'
import type { PhotoReport, PhotoSetup, Period } from './photo'
import { zones, validQuad } from './utils'

export type Comparable = PhotoReport & { period: PhotoSetup }
export type View = 'zone' | 'product'
export const pp = (v: number) =>
  v === 0 ? '0.0' : (v > 0 ? '+' : '−') + Math.abs(v * 100).toFixed(Math.abs(v) < 0.0005 ? 3 : 1)
export type Counts = Pick<PhotoReport, 'photos' | 'on_shelf' | 'off' | 'unknown' | 'zones'>
export type Delta = {
  id: string
  label: string
  before: number
  after: number
  beforeShare: number
  afterShare: number
  change: number
  low: number
  high: number
}
export const emptyPeriod = (): Period => ({ view: '', display: '', start: '', end: '' })
const canonical = (s: string) => s.normalize('NFC').trim().replace(/\s+/g, ' ').toLowerCase()
const isInt = (v: unknown, lo: number, hi: number) =>
  Number.isSafeInteger(v) && Number(v) >= lo && Number(v) <= hi
export const plainLabel = (s: string) => s.replace(/\p{Zs}/gu, ' ').trim()
const text = (s: unknown, max: number) =>
  typeof s === 'string' && !!s.trim() && [...s].length <= max && !/[\p{C}\p{Zl}\p{Zp}]/u.test(s)
export const validNames = (layout: Layout) => Object.values(layout.names).every((s) => text(s, 40))
function minute(s: string) {
  if (typeof s !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(s) || s.startsWith('0000'))
    return false
  const date = new Date(s + ':00Z')
  return !isNaN(date.getTime()) && date.toISOString().slice(0, 16) === s
}
export function periodIssue(p: Period) {
  if (!text(p.view, 60) || !text(p.display, 60))
    return 'Give the fixed view and product layout short names.'
  if (!minute(p.start) || !minute(p.end)) return 'Set both times in the local time of the store.'
  return p.end > p.start ? '' : 'The survey must end after it starts.'
}

function keys(v: unknown, names: string, ...optional: string[]): boolean {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return false
  const expected = names.split(' ')
  const allowed = expected.length + optional.filter((k) => Object.hasOwn(v, k)).length
  return Object.keys(v).length === allowed && expected.every((k) => Object.hasOwn(v, k))
}

function validateReport(v: unknown): PhotoReport {
  const fail = (): never => {
    throw Error('Use an unmodified Counts JSON from a photo survey. Check the fields and totals.')
  }
  const fields = 'method model version rows cols photos on_shelf off unknown zones'
  if (!keys(v, fields, 'period', 'selection')) return fail()
  const report = v as PhotoReport
  const { rows, cols, photos, period: p, off, on_shelf, unknown } = report
  if (!isInt(photos, 1, 100)) return fail()
  if ('selection' in report) {
    const s = report.selection
    if (
      !s ||
      !keys(s, 'selected pending duplicate different_size unreadable') ||
      !Object.values(s).every((n) => isInt(n, 0, 100)) ||
      photos + s.pending + s.duplicate + s.different_size + s.unreadable !== s.selected
    )
      return fail()
  }
  if (
    !['gaze', 'astra', 'manual'].includes(report.method) ||
    !text(report.model, 150) ||
    !text(report.version, 220) ||
    !isInt(rows, 1, 4) ||
    !isInt(cols, 1, 4) ||
    ![on_shelf, off, unknown].every((x) => isInt(x, 0, photos)) ||
    on_shelf + off + unknown !== photos ||
    !Array.isArray(report.zones) ||
    report.zones.length !== rows * cols
  )
    return fail()
  const ids = zones(rows, cols)
  let total = 0
  for (const [i, z] of report.zones.entries()) {
    if (
      !keys(z, 'id name count') ||
      z.id !== ids[i] ||
      (z.name !== '' && !text(z.name, 40)) ||
      !isInt(z.count, 0, photos)
    )
      return fail()
    total += z.count
  }
  if (total !== on_shelf) return fail()
  if (!('period' in report)) return report
  if (
    !p ||
    !keys(p, 'view display start end width height corners') ||
    periodIssue(p) ||
    !isInt(p.width, 96, 1280) ||
    !isInt(p.height, 96, 1280) ||
    !Array.isArray(p.corners) ||
    p.corners.length !== 4 ||
    p.corners.some(
      (point) =>
        !Array.isArray(point) ||
        point.length !== 2 ||
        point.some((c) => !Number.isFinite(c) || c < 0 || c > 1),
    ) ||
    !validQuad(p.corners)
  )
    return fail()
  return report
}

function requirePeriod(report: PhotoReport): Comparable {
  if (!report.period)
    throw Error(
      'No comparison setup in this report. Opt in when reviewing counts to include the shelf and times.',
    )
  return { ...report, period: report.period }
}

export function validateCounts(v: unknown): Comparable {
  return requirePeriod(validateReport(v))
}

/** Read a single survey, including practice exports without a comparison period. */
export async function readCountsReport(file: File): Promise<PhotoReport> {
  if (file.size > 32768 || !file.size) throw Error('Choose a Counts JSON file up to 32 KiB.')
  let source: string
  let parsed: unknown
  try {
    source = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
    parsed = JSON.parse(source)
  } catch {
    throw Error('Could not read a JSON report from this file.')
  }
  const report = validateReport(parsed)
  // JSON.parse keeps only the final value of a repeated key. Every dropped
  // member costs at least one string token, even if the key used Unicode escapes.
  const strings = (s: string) => s.match(/"(?:[^"\\]|\\.)*"/g)?.length
  if (strings(source) !== strings(JSON.stringify(report)))
    throw Error('This report contains duplicate fields. Choose an unmodified Counts JSON.')
  return report
}

export async function readCounts(file: File): Promise<Comparable> {
  return requirePeriod(await readCountsReport(file))
}

export function useGrid(report: Comparable, layout: Layout): Layout {
  const names = Object.fromEntries(report.zones.filter((z) => z.name).map((z) => [z.id, z.name]))
  const corners = report.period.corners.map(([x, y]): [number, number] => [x, y])
  return { ...layout, rows: report.rows, cols: report.cols, corners, names }
}

export function ordered(a: Comparable, b: Comparable): [Comparable, Comparable] {
  return a.period.start <= b.period.start ? [a, b] : [b, a]
}

type Visit = Pick<Comparable, 'method' | 'period' | 'rows' | 'cols'> &
  Partial<Pick<Comparable, 'model' | 'version'>> & { zones: { name: string }[] }

// The next visit starts without results. Apply the same rules as Compare as soon
// as each value is known, including the model returned by the first prediction.
function incompatibility(a: Comparable, b: Visit) {
  const x = a.period,
    y = b.period
  if (a.method !== b.method) return 'method'
  if (b.model !== undefined && (a.model !== b.model || a.version !== b.version)) return 'variant'
  if (canonical(x.view) !== canonical(y.view)) return 'view'
  if (y.start && y.end && y.start < y.end && x.end > y.start && y.end > x.start) return 'overlap'
  if (x.width !== y.width || x.height !== y.height) return 'size'
  if (a.rows !== b.rows || a.cols !== b.cols || JSON.stringify(x.corners) !== JSON.stringify(y.corners))
    return 'grid'
  if (
    canonical(x.display) === canonical(y.display) &&
    a.zones.some((z, i) => canonical(z.name) !== canonical(b.zones[i].name))
  )
    return 'layout'
  return undefined
}

const estimatorMismatch = 'Use the same estimator, model and version for both surveys.'
const gridMismatch =
  'The grid or image dimensions changed. Reuse the previous shelf setup for a fixed camera.'
const problems = {
  view: 'Choose two surveys with the same shelf and camera name.',
  overlap: 'The observation windows overlap. Use separate periods in the same local time.',
  method: estimatorMismatch,
  variant: estimatorMismatch,
  size: gridMismatch,
  grid: gridMismatch,
  layout:
    'The product names changed under the same layout name. Use different names for different layouts.',
}

export function mismatch(first: Comparable, second: Comparable) {
  const issue = incompatibility(first, second)
  return issue ? problems[issue] : ''
}

type NewVisit = {
  layout: Layout
  width: number
  height: number
  method: Method
  period: Period
  result?: Pick<Comparable, 'method' | 'model' | 'version'>
  catalog: Pick<Catalog, 'astra' | 'gaze'> | null
  portable: boolean
  review: boolean
}

function namedZones(layout: Layout) {
  return zones(layout.rows, layout.cols).map((id) => ({ name: layout.names[id] ?? '' }))
}

export function reuseIssue(source: Comparable, visit: NewVisit) {
  const { layout, period, width, height, method, result, catalog, portable, review } = visit
  if (!result && source.method !== 'manual' && (portable || !catalog?.[source.method]))
    return 'unavailable'
  if (!result && source.method === 'manual' && source.version.startsWith('browser-') !== portable)
    return 'build'
  const issue = incompatibility(source, {
    method: result?.method ?? method,
    model: result?.model,
    version: result?.version,
    rows: layout.rows,
    cols: layout.cols,
    zones: namedZones(layout),
    period: { ...period, width, height, corners: layout.corners },
  })
  if (issue) return issue
  // Local and imported readings may defer both times to review. Paid repeats
  // need a valid, separate period before the operator authorizes the first call.
  if (!text(period.display, 60)) return 'display'
  if ((review || method === 'astra' || period.start || period.end) && periodIssue(period)) return 'time'
  return undefined
}
export type ReuseIssue = ReturnType<typeof reuseIssue>

export function sameProducts(source: Comparable, layout: Layout) {
  return productMatch(source, { zones: namedZones(layout) })
}

type Named = Pick<Visit, 'zones'>
export function productMatch(a: Named, b: Named) {
  const names = (r: Named) => new Set(r.zones.map((z) => canonical(z.name)))
  const before = names(a),
    after = names(b)
  return (
    !(before.has('') || after.has('')) &&
    before.size === a.zones.length &&
    after.size === b.zones.length &&
    before.size === after.size &&
    [...before].every((n) => after.has(n))
  )
}

export function change(
  a: Counts,
  b: Counts,
  id: string,
  label: string,
  before: number,
  after: number,
): Delta {
  // Subtract integer cross products before division to keep exact ties stable.
  const gap = after * a.photos - before * b.photos
  const scale = a.photos * b.photos
  return {
    id,
    label,
    before,
    after,
    beforeShare: before / a.photos,
    afterShare: after / b.photos,
    change: gap / scale,
    low: (gap - a.unknown * b.photos) / scale,
    high: (gap + b.unknown * a.photos) / scale,
  }
}

function zonePairs(a: Counts, b: Counts, view: View) {
  if (view === 'product' && !productMatch(a, b))
    throw Error('Product names must be complete, unique and the same in both surveys.')
  if (a.zones.length !== b.zones.length) throw Error('Incompatible zone counts.')
  return a.zones.map((z, i) => {
    const j = view === 'zone' ? i : b.zones.findIndex((w) => canonical(w.name) === canonical(z.name))
    if (a.zones[j].id !== b.zones[j].id) throw Error('Positions must be in the same order.')
    return { z, destination: a.zones[j], next: b.zones[j] }
  })
}

export function differences(a: Counts, b: Counts, view: View = 'zone'): Delta[] {
  return zonePairs(a, b, view).map(({ z, next }) => {
    const id = z.id === next.id ? z.id : z.id + ' → ' + next.id
    const label =
      canonical(z.name) === canonical(next.name)
        ? z.name
        : (z.name || 'Unnamed') + ' → ' + (next.name || 'Unnamed')
    return change(a, b, id, label, z.count, next.count)
  })
}

/** First hold the earlier survey fixed and move the name. Then switch surveys
 * at its destination. Both differences use ALL analyzed photos. The middle
 * count is an assignment to a position, not evidence for a product there. */
export function productMoves(a: Counts, b: Counts) {
  return zonePairs(a, b, 'product').map(({ z, destination, next }) => ({
    product: z.name,
    from: z.id,
    to: next.id,
    earlier_at_origin: z.count,
    earlier_at_destination: destination.count,
    later_at_destination: next.count,
    position_change: (destination.count - z.count) / a.photos,
    change_at_destination:
      (next.count * a.photos - destination.count * b.photos) / (a.photos * b.photos),
    product_change: (next.count * a.photos - z.count * b.photos) / (a.photos * b.photos),
  }))
}
export type ProductMove = ReturnType<typeof productMoves>[number]
