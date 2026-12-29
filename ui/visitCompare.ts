import { toReport, type Count, type Visit, type VisitTable } from './visitReport'

export const questions = {
  same: [
    'Reach follows the first look',
    'Among visits with two named rows, how often do the first look and the reach agree?',
  ],
  return: [
    'Return after a visible lift',
    'Among items seen out of place, how often did the clip show a return? A held item might go back later.',
  ],
  topReturn: [
    'Return after an upper-row lift',
    'Among visible lifts with an upper-row reach, how often did the clip show a return?',
  ],
  bottomReturn: [
    'Return after a lower-row lift',
    'Among visible lifts with a lower-row reach, how often did the clip show a return?',
  ],
  lifted: [
    'Visible lift',
    'What share of all reviewed visits showed an item out of place, whether held out or returned?',
  ],
  back: ['Item out and back', 'What share of all reviewed visits showed an item come out and go back?'],
  looked: [
    'Upper row got the first look',
    'Among visits with a first look at either row, how often was it the upper one?',
  ],
  reached: [
    'Upper row got the reach',
    'Among visits with a visible reach to either row, how often was it the upper one?',
  ],
} as const
export type Question = keyof typeof questions
export const choices = Object.keys(questions) as Question[]

// Each possible completion of a cell contributes a yes, a no or nothing to
// this particular question. A missing answer can affect just the denominator.
const YES = 1
const NO = 2
const OUT = 4
const decision = (ok: boolean) => (ok ? YES : NO)
function result(v: Visit, q: Question) {
  const lifted = v.item === 'H' || v.item === 'R'
  switch (q) {
    case 'same':
      return v.look === 'X' || v.reach === 'N' ? OUT : decision(v.look === v.reach)
    case 'looked':
      return v.look === 'X' ? OUT : decision(v.look === 'A')
    case 'reached':
      return v.reach === 'N' ? OUT : decision(v.reach === 'A')
    case 'lifted':
      return decision(lifted)
    case 'back':
      return decision(v.item === 'R')
    case 'return':
      return lifted ? decision(v.item === 'R') : OUT
    case 'topReturn':
    case 'bottomReturn':
      return lifted && v.reach === (q === 'topReturn' ? 'A' : 'B') ? decision(v.item === 'R') : OUT
  }
}

const eye = ['A', 'B', 'X'] as const
const hand = ['A', 'B', 'N'] as const
const product = ['R', 'H', 'S'] as const
function outcomes(v: Visit, q: Question) {
  let mask = 0
  for (const look of v.look === 'U' ? eye : [v.look])
    for (const reach of v.reach === 'U' ? hand : [v.reach])
      for (const item of v.item === 'U' ? product : [v.item]) mask |= result({ look, reach, item }, q)
  return mask
}

export function profile(rows: readonly Count[], q: Question) {
  const cells = Array<number>(8).fill(0)
  for (const r of rows) cells[outcomes(r, q)] += r.n
  const total = cells.reduce((a, b) => a + b, 0)
  const yes = cells[YES]
  const no = cells[NO]
  const outside = cells[OUT]
  return {
    total,
    yes,
    no,
    outside,
    open: total - yes - no - outside,
    possibleYes: yes + cells[YES | NO] + cells[YES | OUT] + cells[YES | NO | OUT],
    possibleNo: no + cells[YES | NO] + cells[NO | OUT] + cells[YES | NO | OUT],
    required: yes + no + cells[YES | NO],
    mayExclude: q !== 'back' && q !== 'lifted',
  }
}
export type Profile = ReturnType<typeof profile>
export type Rate = { n: number; d: number; changes: number }

// To maximize a share, take every free yes and keep only forced no's.
// Spend corrections on forced no's first. Changing any other visit can add
// a yes only by also adding a denominator. Minimize by interchanging yes/no.
export function extreme(s: Profile, high: boolean, k = 0): Rate | null {
  const favorable = high ? s.possibleYes : s.possibleNo
  const opposed = high ? s.no : s.yes
  let changes = Math.min(k, opposed)
  let d = favorable + opposed
  let n = favorable + changes
  if (!d) {
    if (k > 0 && s.total) {
      // No required inclusion. One correction can create an eligible case.
      n = d = changes = 1
    } else if (s.total > s.outside) {
      // All possible inclusions agree. Condition on at least one inclusion.
      d = 1
    } else return null
  }
  return { n: high ? n : d - n, d, changes }
}
export type Gap = {
  a: Rate
  b: Rate
  difference: number
  scale: number
}
function gap(a: Rate, b: Rate): Gap {
  return { a, b, difference: b.n * a.d - a.n * b.d, scale: a.d * b.d }
}
function order(x: Gap, y: Gap) {
  // At most 1,000 visits per report. Cross-products stay below 10^12.
  return x.difference * y.scale - y.difference * x.scale
}

function best(a: Profile, b: Profile, high: boolean, k: number) {
  let best: Gap | null = null
  for (let i = Math.max(0, k - b.total); i <= Math.min(k, a.total); i++) {
    const x = extreme(a, !high, i)
    const y = extreme(b, high, k - i)
    if (!x || !y) continue
    const next = gap(x, y)
    const gain = best === null ? 1 : order(next, best) * (high ? 1 : -1)
    if (
      !best ||
      gain > 0 ||
      (gain === 0 && next.a.changes + next.b.changes < best.a.changes + best.b.changes)
    )
      best = next
  }
  return best
}
function dropping(a: Profile, b: Profile) {
  const options = [a, b].filter((s) => s.mayExclude).map((s) => s.required)
  return options.length ? Math.min(...options) : null
}

export function envelope(a: Profile, b: Profile, k: number) {
  if (!Number.isInteger(k) || k < 0 || k > a.total + b.total)
    throw new RangeError('Invalid correction budget.')
  const min = best(a, b, false, k)
  const max = best(a, b, true, k)
  const emptyAt = dropping(a, b)
  if (!min || !max) return null
  return { min, max, canEmpty: emptyAt !== null && emptyAt <= k }
}

export function compare(rowsA: readonly Count[], rowsB: readonly Count[], q: Question, k = 0) {
  const a = profile(rowsA, q)
  const b = profile(rowsB, q)
  const base = envelope(a, b, 0)
  const range = k === 0 ? base : envelope(a, b, k)
  const emptyAt = dropping(a, b)
  const lead =
    base && !base.canEmpty
      ? base.max.difference < 0
        ? 'a'
        : base.min.difference > 0
          ? 'b'
          : null
      : null
  let eraseAt: number | null = null
  if (lead) {
    let lower = 1,
      upper = a.total + b.total
    while (lower < upper) {
      const mid = Math.floor((lower + upper) / 2)
      const spans = envelope(a, b, mid)!
      if (lead === 'a' ? spans.max.difference >= 0 : spans.min.difference <= 0) upper = mid
      else lower = mid + 1
    }
    eraseAt = lower
  }
  return { question: q, budget: k, a, b, base, range, lead, eraseAt, emptyAt }
}
export type Comparison = ReturnType<typeof compare>

export function comparisonFile(a: VisitTable, b: VisitTable, q: Question, k: number) {
  return {
    schema: 'sightline-visit-comparison/1',
    a: toReport(a),
    b: toReport(b),
    result: compare(a.counts, b.counts, q, k),
    definition: questions[q][1],
    scope:
      'Two reported counts evaluated independently. The same clip could occur in both. Unclear fields can take every named value. One correction can replace all three observations for one visit. The budget is shared across the reports. Differences are B minus A, conditional on both rates being defined.',
  }
}
