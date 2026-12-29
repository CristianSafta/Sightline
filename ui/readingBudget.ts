// Public, grouped observations only. No session or frame identifiers.
export type Results = {
  offers: number
  hits: number
  extra: number
  duplicates: number
  clipped: number
  opening: number
  anywhere: number
  inclusive: number
}
export type PairResult = {
  together: number
  gain: number
  loss: number
  neither: number
  delta: number | null
  low: number | null
  high: number | null
  missing: number
}
export const names = {
  all: 'All suggestions',
  first: 'First',
  strongest: 'Strongest',
  last: 'Last',
  gate: 'Astra says yes',
  matched: 'Rank by motion',
  oracle: 'With labels',
} as const
export type Choice = keyof typeof names

export const outcomes = {
  product: 'Inspecting a product',
  shelf: 'Examining the shelf',
  reach: 'Reaching',
  inside: 'Hand in shelf',
  withdraw: 'Withdrawing',
  other: 'Other activity',
  unknown: 'Unclear',
  invalid: 'Failed check',
} as const
export type Reading = keyof typeof outcomes
export const labels = ['product', 'shelf', 'reach', 'inside', 'withdraw', 'other'] as const
export type Action = (typeof labels)[number]
export const replies: readonly Reading[] = [...labels, 'unknown', 'invalid']
export type Matrix = Record<Action, Record<Reading, number>>
export const inspecting = ['product', 'shelf'] as const

export function rate(n: number, total: number) {
  return total ? Number(((100 * n) / total).toFixed(1)) + '%' : '—'
}
export function signed(n: number | null) {
  if (n === null) return '—'
  const magnitude = Number(Math.abs(n).toFixed(1))
  if (n === 0) return '0'
  return (n < 0 ? '−' : '+') + (magnitude || Math.abs(n))
}
export function filterEffect(rows: Record<'strongest' | 'gate' | 'matched', Results>) {
  const { strongest, gate, matched } = rows
  if (gate.offers !== matched.offers) throw Error('The two filters need the same review budget.')
  const dropped = strongest.hits - gate.hits
  const avoided = strongest.extra - gate.extra
  if (dropped < 0 || avoided < 0 || dropped + avoided !== strongest.offers - gate.offers)
    throw Error('The filter must select from the strongest suggestions.')
  const gain = gate.hits - matched.hits
  return {
    dropped,
    avoided,
    gain,
    keep: rate(gate.hits, strongest.hits),
    enough: 10 * gate.hits >= 9 * strongest.hits,
    beats: gain > 0,
  }
}

export function summarizeEndings(table: Matrix, actions: readonly Action[]) {
  const rows = actions.map((key) => table[key])
  const counts = (answer: Reading) => rows.reduce((n, r) => n + r[answer], 0)
  const total = replies.reduce((n, w) => n + counts(w), 0)
  const correct = actions.reduce((n, a) => n + table[a][a], 0)
  const unsure = counts('unknown'),
    failed = counts('invalid')
  const product = actions.includes('product') ? table.product.product : 0
  const wrong = total - correct - unsure - failed
  return {
    total,
    correct,
    wrong,
    unsure,
    failed,
    product,
    falseProduct: counts('product') - product,
    missedProduct: actions.includes('product')
      ? replies.reduce((n, w) => n + table.product[w], 0) - product
      : 0,
    shelfAsProduct: actions.includes('shelf') ? table.shelf.product : 0,
    productAsShelf: actions.includes('product') ? table.product.shelf : 0,
  }
}

export type BudgetStudy = {
  totals: {
    people: number
    clips: number
    multiple: number
    single: number
    empty: number
    sameMultiple: number
    eligible: number
    reaches: number
    intact: number
    linked: number
    frames: number
  }
  methods: Record<Choice, Results>
  multiple: Record<Choice, Results>
  gate: Record<'yes' | 'no' | 'unknown' | 'invalid', { offers: number; hits: number }>
  comparisons: Record<'strongestFirst' | 'gateMatched' | 'all' | 'inspecting', PairResult>
  budget: { parts: number; read: number }
  terminal: { context: Matrix; still: Matrix }
  excluded: number
  issues: { format: number; presentation: number }
  recommend: boolean
}
