import type { VisitReceipt } from './visitReview'

export const looks = {
  A: 'Upper row',
  B: 'Lower row',
  X: 'Elsewhere',
  U: 'Unclear',
}
export const reaches = {
  A: 'Upper row',
  B: 'Lower row',
  N: 'None seen',
  U: 'Unclear',
}
export const items = {
  R: 'Out and back',
  H: 'Held out',
  S: 'No lift visible',
  U: 'Unclear',
}
export type Visit = { look: keyof typeof looks; reach: keyof typeof reaches; item: keyof typeof items }
export type Count = Visit & { n: number }
export type Origin = 'sample' | 'local'
export type Rater = 'operator' | 'import' | 'astra'
export type VisitTable = { source: Origin; reader: Rater; counts: Count[] }
export type SavedTable = VisitTable & { created: number; id: string; total: number }
// Per-clip answers and replay instructions exist only until the first save
// attempt. A lost response can mean the original counts already committed.
export type CountedVisit = Readonly<{ answer: Readonly<Visit>; receipt?: VisitReceipt }>
export type VisitDraft = VisitTable & { id: string; seen: ReadonlyMap<string, CountedVisit> | null }
export const sourceLabel = { sample: 'Example', local: 'Local clip' }
export const readerLabel = { operator: 'Manual review', import: 'Imported answers', astra: 'Astra API' }
export const reportPath = '/api/customer-reports'

function valid(c: Visit) {
  return Object.hasOwn(looks, c.look) && Object.hasOwn(reaches, c.reach) && Object.hasOwn(items, c.item)
}
export function visitSummary(counts: Count[]) {
  const count = (test: (c: Count) => boolean) => counts.reduce((n, c) => n + (test(c) ? c.n : 0), 0)
  const matrix = (['A', 'B'] as const).map((look) =>
    (['A', 'B'] as const).map((reach) => count((c) => c.look === look && c.reach === reach)),
  )
  const same = matrix[0][0] + matrix[1][1]
  const crossed = matrix[0][1] + matrix[1][0]
  const total = count(() => true)
  const paired = same + crossed
  const unknown = count((c) => c.look === 'U' || c.reach === 'U' || c.item === 'U')
  const noReach = count((c) => c.reach === 'N')
  const returns = count((c) => c.item === 'R')
  const held = count((c) => c.item === 'H')
  const noLift = count((c) => c.item === 'S')
  const noItemCall = count((c) => c.item === 'U')
  const noLink = total - paired
  return {
    total,
    same,
    crossed,
    paired,
    noLink,
    unknown,
    noReach,
    returns,
    held,
    noLift,
    noItemCall,
    matrix,
  }
}

export function addVisit(
  previous: VisitDraft | null,
  source: Origin,
  reader: Rater,
  key: string,
  answer: Visit,
  receipt?: VisitReceipt,
): VisitDraft {
  if (!valid(answer) || !key) throw Error('Review all three observations first.')
  if (previous?.seen === null) throw Error('This report is locked for saving.')
  if (previous?.seen.has(key)) throw Error('This clip has already been counted in this report.')
  if (previous && previous.source !== source)
    throw Error('Finish this report before changing clip source.')
  if (previous && previous.reader !== reader)
    throw Error('Finish this report before changing how you read clips.')
  if (previous && previous.seen.size >= 1000)
    throw Error('Finish this report before adding more visits.')
  if (receipt && receipt.source !== source) throw Error('The clip source changed during review.')
  const seen = new Map(previous?.seen)
  const { look, reach, item } = answer
  const id = previous?.id ?? newId()
  seen.set(key, { answer: { look, reach, item }, receipt })
  return { id, source, reader, counts: tally(seen), seen }
}

// Deriving the table from one current answer per fingerprint prevents stale
// cells, negative counts and double increments when a label changes.
function tally(seen: ReadonlyMap<string, CountedVisit>) {
  const rows = new Map<string, Count>()
  for (const { answer } of seen.values()) {
    const { look, reach, item } = answer
    const code = look + reach + item
    const row = rows.get(code)
    if (row) row.n++
    else rows.set(code, { look, reach, item, n: 1 })
  }
  return [...rows.keys()].sort().map((code) => rows.get(code)!)
}

export function replaceFirstLook(
  data: VisitDraft,
  key: string,
  prior: CountedVisit,
  reader: Rater,
  look: Visit['look'],
): VisitDraft {
  return replaceObservation(data, key, prior, reader, { ...prior.answer, look })
}

export function replaceHand(
  data: VisitDraft,
  key: string,
  prior: CountedVisit,
  reader: Rater,
  answer: Pick<Visit, 'reach' | 'item'>,
) {
  // Whitelist just the two fields the hand reader can actually see.
  return replaceObservation(data, key, prior, reader, {
    look: prior.answer.look,
    reach: answer.reach,
    item: answer.item,
  })
}

function replaceObservation(
  data: VisitDraft,
  key: string,
  prior: CountedVisit,
  reader: Rater,
  answer: Visit,
) {
  if (!data.seen || data.seen.get(key) !== prior || prior.receipt?.source !== data.source)
    throw Error('This visit is no longer available for a recheck.')
  if (reader !== data.reader || !valid(answer))
    throw Error('Use the same reading method as the original visit.')
  if (
    prior.answer.look === answer.look &&
    prior.answer.reach === answer.reach &&
    prior.answer.item === answer.item
  )
    return data
  const seen = new Map(data.seen)
  seen.set(key, { receipt: prior.receipt, answer })
  return { ...data, seen, counts: tally(seen) }
}

function newId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) =>
    b.toString(16).padStart(2, '0'),
  ).join('')
}
// Explicit allowlist for both storage and download. Clip checks, individual
// answers, selection times and shelf marks never leave the tab with counts.
export function toReport(data: VisitTable) {
  const { source, reader } = data
  const counts = data.counts.map(({ look, reach, item, n }) => ({ look, reach, item, n }))
  return { source, reader, counts }
}
export function toDownload(data: VisitTable) {
  const table = toReport(data)
  return {
    schema: 'sightline-shelf-visits/1',
    ...table,
    total: visitSummary(table.counts).total,
    legend: { looks, reaches, items },
    scope:
      'One short observation per reviewed clip at the same two rows. Imported readings are unverified. Codes describe visible evidence only.',
  }
}
export function toSave(data: VisitDraft) {
  return { id: data.id, ...toReport(data) }
}
export function confirmed(data: VisitDraft, result: SavedTable) {
  if (
    result.id !== data.id ||
    JSON.stringify(toReport(result)) !== JSON.stringify(toReport(data)) ||
    result.total !== (data.seen?.size ?? visitSummary(data.counts).total)
  )
    throw Error('The saved counts could not be confirmed. Retry the same save.')
  return result
}
