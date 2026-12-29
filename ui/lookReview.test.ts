import { describe, expect, it } from 'vitest'
import { itemsByReach, reviewLooks } from './lookReview'
import { toDownload, visitSummary, type Count } from './visitReport'

function cell(look: Count['look'], reach: Count['reach'], n = 1, item: Count['item'] = 'U'): Count {
  return { look, reach, n, item }
}

describe('first-look sensitivity', () => {
  it('can erase either two-visit lead with one reassigned opening, but needs two to reverse it', () => {
    const first = [cell('A', 'A'), cell('B', 'B')]
    const second = [cell('A', 'B'), cell('B', 'A')]
    for (const counts of [first, second]) {
      const original = reviewLooks(counts)
      expect(original).toMatchObject({ budget: 0, canTie: false, toLoseLead: 1, toReverseLead: 2 })
      const one = reviewLooks(counts, 1)
      expect(one.canTie).toBe(true)
      expect(one.margin > 0 ? one.low : one.high).toEqual({
        same: 1,
        crossed: 1,
        margin: 0,
        flips: 1,
        resolved: 0,
      })
      expect(itemsByReach(counts)).toEqual(itemsByReach(first))
    }
  })

  it('can reverse a lead without ever tying, even when the budget exceeds all named pairs', () => {
    expect(reviewLooks([cell('B', 'A', 3)], 100)).toMatchObject({
      margin: -3,
      low: { margin: -3 },
      high: { margin: 3 },
      canTie: false,
      budget: 3,
      toLoseLead: 2,
      toReverseLead: 2,
    })
    expect(reviewLooks([cell('A', 'A', 1000)], 500)).toMatchObject({
      low: { margin: 0 },
      high: { margin: 1000 },
      canTie: true,
      toLoseLead: 500,
      toReverseLead: 501,
    })
    for (const bad of [-1, Infinity, NaN, 0.5, 2 ** 53])
      expect(() => reviewLooks([], bad)).toThrow(RangeError)
  })

  it('ignores an unclear item and keeps an explicit negative even when its partner is unclear', () => {
    const counts = [
      cell('X', 'U', 3),
      cell('U', 'N', 2),
      cell('X', 'N'),
      cell('U', 'U'),
      cell('U', 'A'),
      cell('B', 'U'),
      cell('A', 'A', 4),
      cell('B', 'A'),
    ]
    const before = toDownload({ source: 'local', reader: 'operator', counts })
    const s = reviewLooks(counts, 1)
    expect(s).toEqual({
      total: 14,
      same: 4,
      crossed: 1,
      paired: 5,
      unclear: 3,
      setAside: 6,
      margin: 3,
      budget: 1,
      low: { same: 3, crossed: 5, margin: -2, flips: 1, resolved: 3 },
      high: { same: 8, crossed: 0, margin: 8, flips: 1, resolved: 3 },
      canTie: true,
      toLoseLead: 0,
      toReverseLead: 1,
    })
    expect(visitSummary(counts)).toMatchObject({ paired: 5, unknown: 14 })
    expect(toDownload({ source: 'local', reader: 'operator', counts })).toEqual(before)
  })

  it('has no observed lead to erase when tied or lacking a named pair', () => {
    for (const counts of [[], [cell('X', 'N')], [cell('A', 'A'), cell('A', 'B')], [cell('U', 'U')]]) {
      expect(reviewLooks(counts)).toMatchObject({
        margin: 0,
        canTie: true,
        toLoseLead: null,
        toReverseLead: null,
      })
    }
    const open = reviewLooks([cell('U', 'U', 5)], 1)
    expect(open).toMatchObject({ paired: 0, budget: 0, low: { margin: -5 }, high: { margin: 5 } })
  })

  it('matches every possible resolution and opening swap for up to five clips', () => {
    // Independent oracle. Enumerate concrete row assignments for every U,
    // including X and N. Only an already named pair permits a paid swap.
    const cells = (['A', 'B', 'X', 'U'] as const).flatMap((l) =>
      (['A', 'B', 'N', 'U'] as const).map((r) => cell(l, r)),
    )
    const choices = cells.map(({ look, reach }) => {
      const options: { delta: number; cost: number }[] = []
      for (const a of look === 'U' ? ['A', 'B', 'X'] : [look]) {
        for (const b of reach === 'U' ? ['A', 'B', 'N'] : [reach]) {
          const delta = a === 'X' || b === 'N' ? 0 : a === b ? 1 : -1
          options.push({ delta, cost: 0 })
          if (delta && look !== 'U' && reach !== 'U') options.push({ delta: -delta, cost: 1 })
        }
      }
      return options
    })
    const clips: number[] = []
    let cases = 0
    function check() {
      const counts = clips.map((i) => cells[i])
      const { same, crossed, paired } = visitSummary(counts)
      const lead = same - crossed
      const bottom = Array<number>(clips.length + 1).fill(Infinity)
      const top = Array<number>(clips.length + 1).fill(-Infinity)
      let tie = Infinity,
        lose = Infinity,
        reverse = Infinity
      function walk(i: number, margin: number, flips: number) {
        if (i === clips.length) {
          bottom[flips] = Math.min(bottom[flips], margin)
          top[flips] = Math.max(top[flips], margin)
          if (margin === 0) tie = Math.min(tie, flips)
          if (margin * lead <= 0) lose = Math.min(lose, flips)
          if (margin * lead < 0) reverse = Math.min(reverse, flips)
          return
        }
        for (const { delta, cost } of choices[clips[i]]) walk(i + 1, margin + delta, flips + cost)
      }
      walk(0, 0, 0)
      let min = Infinity,
        max = -Infinity
      for (let k = 0; k <= clips.length; k++) {
        cases++
        min = Math.min(min, bottom[k])
        max = Math.max(max, top[k])
        const s = reviewLooks(counts, k)
        if (
          s.margin !== lead ||
          s.paired !== paired ||
          s.total !== counts.length ||
          s.low.margin !== min ||
          s.high.margin !== max ||
          s.canTie !== tie <= k ||
          s.toLoseLead !== (lead ? lose : null) ||
          s.toReverseLead !== (lead ? reverse : null) ||
          bottom[s.low.flips] !== min ||
          top[s.high.flips] !== max ||
          s.low.flips > k ||
          s.high.flips > k ||
          s.low.same - s.low.crossed !== min ||
          s.high.same - s.high.crossed !== max ||
          s.low.same + s.low.crossed !== paired + s.unclear ||
          s.high.same + s.high.crossed !== paired + s.unclear
        )
          throw Error(JSON.stringify({ counts, k, min, max, tie, lose, reverse, s }))
      }
    }
    function visit(start: number) {
      check()
      if (clips.length === 5) return
      for (let j = start; j < cells.length; j++) {
        clips.push(j)
        visit(j)
        clips.pop()
      }
    }
    visit(0)
    expect(cases).toBe(116109)
  })
})

describe('reach and item counts with first looks hidden', () => {
  it('preserves every item, including an out-and-back with no visible reach', () => {
    const counts = [
      cell('U', 'N', 2, 'R'),
      cell('A', 'A', 5, 'S'),
      cell('X', 'A', 2, 'S'),
      cell('B', 'U', 3, 'H'),
      cell('U', 'U'),
    ]
    const table = itemsByReach(counts)
    expect(table).toEqual({
      rows: [
        { reach: 'A', R: 0, H: 0, S: 7, U: 0, total: 7 },
        { reach: 'B', R: 0, H: 0, S: 0, U: 0, total: 0 },
        { reach: 'N', R: 2, H: 0, S: 0, U: 0, total: 2 },
        { reach: 'U', R: 0, H: 3, S: 0, U: 1, total: 4 },
      ],
      totals: { R: 2, H: 3, S: 7, U: 1, total: 13 },
    })
    expect(itemsByReach(counts.map((c) => ({ ...c, look: 'X' })))).toEqual(table)
  })

  it('keeps all 64 combinations and agrees with the original visit totals', () => {
    const counts: Count[] = []
    for (const look of ['A', 'B', 'X', 'U'] as const)
      for (const reach of ['A', 'B', 'N', 'U'] as const)
        for (const item of ['R', 'H', 'S', 'U'] as const)
          counts.push(cell(look, reach, 1 + (counts.length % 13), item))
    const { rows, totals } = itemsByReach(counts)
    const summary = visitSummary(counts)
    expect(totals).toEqual({
      R: summary.returns,
      H: summary.held,
      S: summary.noLift,
      U: summary.noItemCall,
      total: summary.total,
    })
    for (const row of rows) {
      const visits = counts.filter((c) => c.reach === row.reach)
      const subset = visitSummary(visits)
      expect(row).toMatchObject({
        R: subset.returns,
        H: subset.held,
        S: subset.noLift,
        U: subset.noItemCall,
        total: subset.total,
      })
    }
  })
})
