import { describe, it, expect } from 'vitest'
import { describeDifference, possibleRate } from './compareWords'
import { codeVisit } from './visitPaths'
import { comparisonFile, compare, choices, type Question } from './visitCompare'
import type { Count, VisitTable } from './visitReport'

const counted = (code: string, n = 1): Count => ({ ...codeVisit(code), n })
const setOf = (...codes: string[]) => codes.map((c) => counted(c))

// Independent finite reference. Enumerate the 27 fully specified codes, use
// regular expressions for each question, then find the least number of
// changed visits that can produce each (numerator, denominator) pair.
const rules: Record<Question, [RegExp, RegExp]> = {
  same: [/^(AA|BB)/, /^[AB][AB]/],
  looked: [/^A/, /^[AB]/],
  reached: [/^.A/, /^.[AB]/],
  lifted: [/[RH]$/, /.*/],
  back: [/R$/, /.*/],
  return: [/R$/, /[RH]$/],
  topReturn: [/AR$/, /A[RH]$/],
  bottomReturn: [/BR$/, /B[RH]$/],
}
const universe: string[] = []
const observed: string[] = []
for (const look of 'ABXU')
  for (const reach of 'ABNU')
    for (const item of 'RHSU') {
      const code = look + reach + item
      observed.push(code)
      if (!code.includes('U')) universe.push(code)
    }
type Candidate = { n: number; d: number; cost: number }
function enumerate(input: Count[], q: Question) {
  let options: Candidate[] = [{ n: 0, d: 0, cost: 0 }]
  const [yes, include] = rules[q]
  for (const row of input) {
    const test = new RegExp((row.look + row.reach + row.item).replaceAll('U', '.'))
    for (let t = 0; t < row.n; t++) {
      const next = new Map<string, Candidate>()
      for (const prior of options)
        for (const code of universe) {
          const d = prior.d + Number(include.test(code))
          const n = prior.n + Number(yes.test(code))
          const cost = prior.cost + Number(!test.test(code))
          const key = n + '/' + d
          if (!next.has(key) || next.get(key)!.cost > cost) next.set(key, { n, d, cost })
        }
      options = [...next.values()]
    }
  }
  return options
}
function check(left: Count[], right: Count[], q: Question) {
  const a = enumerate(left, q)
  const b = enumerate(right, q)
  const n = [...left, ...right].reduce((s, c) => s + c.n, 0)
  const empty = Math.min(
    ...a
      .concat(b)
      .filter((r) => !r.d)
      .map((r) => r.cost),
  )
  let leader = 0
  let erase: number | null = null
  for (let k = 0; k <= n; k++) {
    const score = compare(left, right, q, k)
    const all = a.flatMap((x) =>
      b.filter((y) => x.d > 0 && y.d > 0 && x.cost + y.cost <= k).map((y) => y.n / y.d - x.n / x.d),
    )
    if (!all.length) {
      expect(score.range).toBeNull()
      continue
    }
    const { min, max, canEmpty } = score.range!
    if (canEmpty !== k >= empty) throw Error('Empty eligibility')
    if (k === 0 && !canEmpty) leader = Math.min(...all) > 0 ? 1 : Math.max(...all) < 0 ? -1 : 0
    if (leader && erase === null && all.some((v) => leader * v <= 0)) erase = k
    if (
      Math.abs(min.difference / min.scale - Math.min(...all)) > 1e-12 ||
      Math.abs(max.difference / max.scale - Math.max(...all)) > 1e-12
    )
      throw Error('Incorrect possible gap')
    for (const gap of [min, max]) {
      if (
        gap.a.changes + gap.b.changes > k ||
        ![a, b].every((list, i) => {
          const point = i === 0 ? gap.a : gap.b
          return list.some((x) => x.n === point.n && x.d === point.d && x.cost <= point.changes)
        })
      )
        throw Error('Not attainable')
    }
  }
  const result = compare(left, right, q)
  expect(result.eraseAt).toBe(erase)
  expect(result.emptyAt).toBe(empty === Infinity ? null : empty)
}

describe('two complete reports', () => {
  it('distinguishes changing a rate from eliminating an eligible group', () => {
    const first = setOf('AAR', 'BBR')
    const second = setOf('ABR', 'BAR')
    expect(compare(first, second, 'same')).toMatchObject({ lead: 'a', eraseAt: 2, emptyAt: 2 })
    const sensitivity = compare(first, second, 'same', 1)
    expect(sensitivity.range?.max).toMatchObject({ difference: -2, scale: 4 })
    for (const metric of ['looked', 'reached', 'lifted', 'back', 'return'] as const) {
      expect(compare(first, second, metric).range?.min.difference).toBe(0)
      expect(compare(first, second, metric).range?.max.difference).toBe(0)
    }
    expect(compare(setOf('AAS'), setOf('BBR'), 'return').range).toBeNull()
    expect(compare(setOf('AAS'), setOf('BBR'), 'back')).toMatchObject({
      eraseAt: 1,
      emptyAt: null,
      lead: 'b',
    })
    expect(compare(setOf('AUR'), setOf('AAR'), 'topReturn')).toMatchObject({
      lead: null,
      range: { canEmpty: true },
    })
  })
  it('counts ambiguity only when the unclear field affects the question', () => {
    const r = setOf('AUR', 'XAR', 'UBH', 'BAS')
    expect(compare(r, r, 'return').a).toMatchObject({ yes: 2, no: 1, outside: 1, open: 0 })
    expect(compare(r, r, 'topReturn').a).toMatchObject({ yes: 1, no: 0, outside: 2, open: 1 })
    expect(compare(r, r, 'looked').a).toMatchObject({ yes: 1, no: 1, outside: 1, open: 1 })
    expect(compare(r, r, 'same').a).toMatchObject({ yes: 0, no: 1, outside: 1, open: 2 })
  })
  it('matches the finite reference for all codes and on unequal reports', () => {
    for (const q of choices) {
      for (const [i, code] of observed.entries()) {
        check(setOf(code), setOf(observed[63 - i]), q)
        const j = (x: number) => observed[(i * 17 + x) % 64]
        check(setOf(code, j(19)), setOf(j(7), j(11), j(35)), q)
      }
      check(
        [counted('AAR', 3), counted('BUR', 2)],
        [counted('BBH', 2), counted('AAU', 3), counted('XNS')],
        q,
      )
    }
  }, 15000)
  it('handles large, close fractions and a visit on the smaller side', () => {
    const a = [counted('AAR', 499), counted('BBH', 500)]
    const b = [counted('AAR', 500), counted('BBH', 501)]
    const c = [counted('AAR', 498), counted('BBH', 499)]
    expect(compare(a, c, 'return')).toMatchObject({
      lead: 'a',
      eraseAt: 1,
      range: { max: { difference: -1 } },
    })
    expect(compare(a, b.slice(0, 1), 'return', 1)).toMatchObject({
      lead: 'b',
      range: { min: { b: { changes: 1 } } },
    })
    expect(compare([counted('BBH', 1000)], [counted('AAR', 1000)], 'return')).toMatchObject({
      eraseAt: 1000,
    })
    expect(() => compare(a, c, 'return', -1)).toThrow()
    expect(() => compare(a, c, 'return', 1997)).toThrow()
  })
  it('leaves private metadata out of the comparison', () => {
    const a: VisitTable = { source: 'local', reader: 'import', counts: setOf('BAS') }
    const richer = { ...a, id: 'private', created: 123, counts: [{ ...a.counts[0], clip: 'secret' }] }
    const saved = comparisonFile(richer, a, 'same', 0)
    expect(saved.a).toEqual(a)
    expect(saved.b).toEqual(a)
    expect(JSON.stringify(saved)).not.toMatch(/secret|private|created/)
  })
})
it('keeps tiny real differences from looking like ties', () => {
  const a = [counted('AAR', 1), counted('AAH', 998), counted('AUH', 1)]
  const b = [counted('AAR', 1), counted('AAH', 999)]
  const c = compare(a, b, 'topReturn')
  expect(possibleRate(c.a)).toBe('0.1–0.1001%')
  expect(describeDifference(c).text).toContain('−0.0001 to 0')
  const d = compare(a, [counted('AAH', 990), counted('AAR', 10)], 'topReturn')
  expect(describeDifference(d).text).toContain('+0.8999 to +0.9')
})
