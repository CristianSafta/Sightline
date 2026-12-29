import report from '../docs/recovery-results.json'
import followup from '../docs/owl-results.json'
import { unzlibSync } from 'fflate'
import { asset, decodeBase64 } from './portable'

export const single = ['astra', 'color', 'dino', 'fixed'] as const
export const detectors = ['text', 'image'] as const
export const routes = ['fallback', 'agreement', 'color_dino', 'color_astra'] as const
export const methods = [...single, ...detectors, ...routes] as const
export type Reader = (typeof methods)[number]
export type Kind = 'target' | 'excluded' | 'distractor'
export type Grade = 'hit' | 'off' | 'false' | 'withheld' | 'invalid'
export type Place = [number, number] | null | 'invalid'
export type Mark = { point: Place; grade: Grade }
export type Trial = {
  scene: string
  frame: number
  dino: { score: number }
  key: string
  kind: Kind
  reference: null | { in_image: boolean; visible: boolean; mask: string }
  answers: Record<Reader, Mark>
}
export type Results = {
  hit: number
  miss: number
  wrong: number
  false: number
  absent: number
  invalid: number
  excluded_on: number
  excluded_off: number
  second_calls?: number
}
export type RecordSet = {
  cases: Trial[]
  totals: { count: Record<Kind, number>; metrics: Record<Reader, Results> }
}
export type Subset = 'held' | 'solo'
export const owlReport = followup
function join(subset: Subset): RecordSet {
  const base = report[subset],
    extra = followup[subset]
  const cases = base.cases.map((row, i) => {
    const other = extra.cases[i]
    if (
      row.key !== other.key ||
      row.scene !== other.scene ||
      row.frame !== other.frame ||
      row.kind !== other.kind
    )
      throw Error('The detector replay has a different photo order.')
    const { text, image } = other.answers
    return { ...row, answers: { ...row.answers, text, image } }
  })
  const { text, image } = extra.totals.metrics
  return {
    cases,
    totals: { count: base.totals.count, metrics: { ...base.totals.metrics, text, image } },
  } as unknown as RecordSet
}
export const data = { held: join('held'), solo: join('solo') }
// Only points accepted at the original operating threshold were saved.
// Always rescore against the original mask grades, including any fallback errors.
export function stricter(cutoff: number, fallback: boolean) {
  if (!Number.isFinite(cutoff) || cutoff < 0.4 || cutoff > 1) throw RangeError('DINOv2 cutoff')
  const totals = { hit: 0, wrong: 0, false: 0, miss: 0, calls: 0 }
  for (const trial of data.held.cases) {
    const accepts = Array.isArray(trial.answers.dino.point) && trial.dino.score >= cutoff
    if (!accepts && fallback) totals.calls++
    const grade = accepts ? trial.answers.dino.grade : fallback ? trial.answers.astra.grade : 'withheld'
    if (trial.kind === 'target') {
      if (grade === 'hit') totals.hit++
      else if (grade === 'off') totals.wrong++
      else totals.miss++
    } else if (trial.kind === 'distractor' && grade === 'false') totals.false++
  }
  return totals
}
export const fullReport = report
export const methodsTitle: Record<Reader, string> = {
  astra: 'Astra',
  color: 'Colour',
  dino: 'DINOv2',
  fixed: 'Start point',
  text: 'OWLv2 · name',
  image: 'OWLv2 · image',
  fallback: 'DINOv2 → Astra',
  agreement: 'Both must agree',
  color_dino: 'Colour → DINOv2',
  color_astra: 'Colour → Astra',
}

export const methodHints: Record<Reader, string> = {
  astra:
    'Astra saw a reference photo, the words “tomato soup can” and this query. It could point or withhold.',
  color:
    'Find the largest connected region close to the label colour. Pick the pixel furthest inside it.',
  dino: 'Compare DINOv2 image features at 768 grid locations to the reference print. Withhold below a similarity of 0.40.',
  fixed: 'Always use the starting label position. This ignores the query.',
  text: 'Ask a local detector for a “red and cream tomato soup can”. Use the top box centre at a score of at least 0.10.',
  image:
    'Use a tight crop of the reference can without its name. Keep the top box centre at a score of at least 0.90.',
  fallback: 'Use the DINOv2 location if there is one. Otherwise ask Astra.',
  agreement:
    'Ask Astra only when DINOv2 proposes a location. Keep the local point when both are within 32 px.',
  color_dino: 'Keep any colour match. Ask DINOv2 only if there is none.',
  color_astra: 'Keep any colour match. Ask Astra only if there is none.',
}
export const filters = [
  'all',
  'target',
  'disagree',
  'distractor',
  'excluded',
  'wrong',
  'missing',
] as const
export type Filter = (typeof filters)[number]
export const filterName: Record<Filter, string> = {
  all: 'All pictures',
  target: 'Can visible',
  disagree: 'Astra and DINOv2 scored differently',
  distractor: 'Other products',
  excluded: 'Visibility uncertain',
  wrong: 'Wrong points',
  missing: 'Missed visible cans',
}
export type Focus = { subset: Subset; filter: Filter; method: Reader; n: number }
export function chosen({ subset, filter, method }: Omit<Focus, 'n'>) {
  return data[subset].cases.flatMap((trial, i) => {
    const { grade } = trial.answers[method]
    const show =
      filter === 'all' ||
      trial.kind === filter ||
      (filter === 'disagree' && trial.answers.astra.grade !== trial.answers.dino.grade) ||
      (filter === 'wrong' && trial.kind !== 'excluded' && (grade === 'off' || grade === 'false')) ||
      (filter === 'missing' && trial.kind === 'target' && grade !== 'hit')
    return show ? [i + 1] : []
  })
}

export function normal(next: Focus): Focus {
  const list = chosen(next)
  if (!list.length) return normal({ ...next, filter: 'all' })
  return list.includes(next.n) ? next : { ...next, n: list[0] }
}
export function setupFor(query: URLSearchParams) {
  const subset: Subset = query.get('subset') === 'solo' ? 'solo' : 'held'
  const method = methods.find((x) => x === query.get('method')) ?? 'astra'
  const filter = filters.find((x) => x === query.get('filter')) ?? 'all'
  const n = Number(query.get('n'))
  if (!n && filter === 'all' && subset === 'held') return normal({ subset, method, filter, n: 39 })
  if (!n && filter === 'all') {
    const i = data[subset].cases.findIndex(
      (t) => t.kind === 'target' && t.answers.astra.grade === 'hit' && t.answers.dino.grade !== 'hit',
    )
    return normal({ subset, method, filter, n: i + 1 })
  }
  return normal({ subset, method, filter, n })
}
export const recoveryUrl = ({ subset, method, filter, n }: Focus) =>
  new URLSearchParams({ study: 'recover', subset, method, filter, n: String(n) }).toString()
export function photoOf(focus: Focus | null) {
  const name = focus ? focus.subset + '-' + String(focus.n).padStart(2, '0') : 'ref'
  return asset('/api/interactions/soup-' + name + '.webp')
}
export function maskBytes(trial: Trial) {
  if (!trial.reference) return null
  const mask = unzlibSync(decodeBase64(trial.reference.mask))
  if (mask.length !== 38400) throw Error('The reference mask is incomplete.')
  return mask
}
export function inside(mask: Uint8Array | null, x: number, y: number) {
  if (!mask || !Number.isInteger(x) || !Number.isInteger(y) || x < 0 || x >= 640 || y < 0 || y >= 480)
    return false
  const i = y * 640 + x
  return (mask[i >> 3] & (128 >> (i & 7))) !== 0
}

export function shape(mask: Uint8Array | null) {
  if (!mask) return ''
  // Encode exact horizontal runs. No smoothing or model result enters the mask.
  const spans: string[] = []
  for (let y = 96; y < 480; y++) {
    let x = 0
    while (x < 640) {
      if (!inside(mask, x, y)) {
        x++
        continue
      }
      const start = x
      do {
        x++
      } while (x < 640 && inside(mask, x, y))
      spans.push('M' + start + ' ' + y + 'H' + x + 'v1H' + start + 'Z')
    }
  }
  return spans.join('')
}
export function focusBounds(trial: Trial, method: Reader, mask: Uint8Array | null) {
  let x = 320,
    y = 288
  const pos = trial.answers[method].point
  if (Array.isArray(pos)) [x, y] = pos
  else if (mask) {
    let count = 0,
      ax = 0,
      ay = 0
    for (let i = 96 * 640; i < 480 * 640; i++)
      if (inside(mask, i % 640, Math.floor(i / 640))) {
        ax += i % 640
        ay += Math.floor(i / 640)
        count++
      }
    if (count) {
      x = ax / count
      y = ay / count
    }
  }
  return [
    Math.max(0, Math.min(440, Math.round(x - 100))),
    Math.max(96, Math.min(360, Math.round(y - 60))),
    200,
    120,
  ] as const
}
