import {
  items,
  looks,
  reaches,
  visitSummary,
  type Visit,
  type Count,
  type VisitTable,
} from './visitReport'
import type { Episode } from './customer'

export type Field = keyof Visit
export type Filters = Partial<Visit>
export const stages = ['look', 'reach', 'item'] as const
export const labels = { look: looks, reach: reaches, item: items }
export const headings = { look: 'First look', reach: 'Reached for', item: 'Item state' }

export function included(c: Visit, selection: Filters, omit?: Field) {
  return stages.every((k) => k === omit || !selection[k] || selection[k] === c[k])
}
export function codeVisit(code: string): Visit {
  if (!/^[ABXU][ABNU][RHSU]$/.test(code)) throw Error('Invalid observation.')
  return { look: code[0], reach: code[1], item: code[2] } as Visit
}
export function countExamples(rows: Episode[], method: 'reference' | 'split' | 'joint') {
  const counts = new Map<string, Count>()
  for (const e of rows) {
    const s = e[method]
    const old = counts.get(s)
    if (old) old.n++
    else counts.set(s, { ...codeVisit(s), n: 1 })
  }
  return Array.from(counts.values())
}

const invalid = 'Choose a visit counts JSON exported by Sightline.'
function only(x: unknown, keys: string[]): x is Record<string, unknown> {
  return (
    typeof x === 'object' &&
    x !== null &&
    !Array.isArray(x) &&
    Object.keys(x).length === keys.length &&
    keys.every((k) => Object.hasOwn(x, k))
  )
}

/** Re-open our aggregate export, never an arbitrary saved study or names. */
export function parseCounts(text: string): VisitTable {
  try {
    if (text.length > 32768) throw Error()
    const d: unknown = JSON.parse(text)
    if (
      !only(d, ['schema', 'total', 'source', 'reader', 'counts', 'legend', 'scope']) ||
      d.schema !== 'sightline-shelf-visits/1' ||
      (d.source !== 'sample' && d.source !== 'local') ||
      (d.reader !== 'operator' && d.reader !== 'import' && d.reader !== 'astra') ||
      !Array.isArray(d.counts) ||
      d.counts.length < 1 ||
      d.counts.length > 64 ||
      typeof d.scope !== 'string' ||
      !only(d.legend, ['looks', 'reaches', 'items'])
    )
      throw Error()
    for (const [k, fields] of Object.entries({ looks, reaches, items })) {
      const legend = d.legend[k]
      if (!only(legend, Object.keys(fields)) || Object.entries(fields).some(([a, b]) => legend[a] !== b))
        throw Error()
    }
    const seen = new Set<string>()
    const counts = d.counts.map((c: unknown) => {
      if (
        !only(c, ['look', 'reach', 'item', 'n']) ||
        typeof c.n !== 'number' ||
        !Number.isInteger(c.n) ||
        c.n < 1 ||
        c.n > 1000
      )
        throw Error()
      if (stages.some((k) => typeof c[k] !== 'string' || (c[k] as string).length !== 1)) throw Error()
      const code = stages.map((k) => c[k]).join('')
      if (seen.has(code)) throw Error()
      seen.add(code)
      return { ...codeVisit(code), n: c.n }
    })
    const n = counts.reduce((v, c) => v + c.n, 0)
    if (n > 1000 || d.total !== n) throw Error()
    return { source: d.source, reader: d.reader, counts }
  } catch {
    throw Error(invalid)
  }
}

export type Band = {
  field: 'look' | 'reach'
  n: number
  active: number
  code: string
  y1: number
  y2: number
  left: string
  right: string
}
export type PathNode = {
  stage: Field
  code: string
  n: number
  active: number
  enabled: boolean
  chosen: boolean
  name: string
  y: number
}
export const pathHeight = 290
export const thickness = 128
// Heights and strand widths use the same scale for every column. Each strand
// represents one three-field cell. Selection never infers a new combination
// from two marginal tables, even if two cells share the middle node.
export function flowLayout(counts: Count[], selection: Filters) {
  const total = visitSummary(counts).total
  if (!total) throw Error('A visit report needs observations.')
  const unit = thickness / total
  const sort = (a: Count, b: Count) =>
    stages
      .map((k) => Object.keys(labels[k]).indexOf(a[k]) - Object.keys(labels[k]).indexOf(b[k]))
      .find((x) => x !== 0) ?? 0
  const paths = [...counts].sort(sort)
  const active = paths.filter((p) => included(p, selection))
  const amount = (rows: Count[]) => rows.reduce((r, p) => r + p.n, 0)
  const columns = stages.map((stage) => {
    const nodes = Object.entries(labels[stage]).filter(([code]) => paths.some((p) => p[stage] === code))
    const spacing = (pathHeight - thickness) / nodes.length
    let top = 0
    return nodes.map(([code, name]) => {
      const segment = paths.filter((p) => p[stage] === code)
      const n = amount(segment)
      const here = n * unit + spacing
      const y = top + here / 2
      top += here
      return {
        stage,
        code,
        n,
        active: amount(segment.filter((p) => included(p, selection))),
        enabled: segment.some((p) => included(p, selection, stage)),
        chosen: selection[stage] === code,
        name,
        y,
      }
    })
  })
  const ribbons = ([0, 1] as const).map((j) => {
    const field = stages[j]
    const next = stages[j + 1]
    const starts = (col: PathNode[]) =>
      new Map(col.map((node) => [node.code, node.y - (node.n * unit) / 2]))
    const a = starts(columns[j]),
      b = starts(columns[j + 1])
    const bands: Band[] = paths.map((c) => {
      const left = c[field],
        right = c[next],
        y1 = a.get(left)!,
        y2 = b.get(right)!
      a.set(left, y1 + c.n * unit)
      b.set(right, y2 + c.n * unit)
      return {
        field,
        code: c.look + c.reach + c.item,
        left,
        right,
        n: c.n,
        active: included(c, selection) ? c.n : 0,
        y1,
        y2,
      }
    })
    return bands.sort((a, b) => a.active - b.active)
  })
  return { columns, ribbons, total, unit, selected: amount(active) }
}

export function possibleLinks(counts: Count[]) {
  const { matrix, paired: n, same, crossed } = visitSummary(counts)
  if (!n) return null
  const upperLooks = matrix[0][0] + matrix[0][1],
    upperHands = matrix[0][0] + matrix[1][0]
  const lo = Math.max(0, upperLooks + upperHands - n),
    hi = Math.min(upperLooks, upperHands)
  const make = (x: number) => {
    if (x < lo || x > hi || !Number.isInteger(x)) throw Error('Infeasible pair count.')
    const rest = n - upperLooks - upperHands + x
    return {
      table: [
        [x, upperLooks - x],
        [upperHands - x, rest],
      ],
      same: x + rest,
    }
  }
  const shuffled = (upperLooks * upperHands + (n - upperLooks) * (n - upperHands)) / n
  return { n, same, crossed, upperLooks, upperHands, shuffled, lo, hi, observed: matrix[0][0], make }
}
