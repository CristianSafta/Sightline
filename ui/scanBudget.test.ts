import { describe, expect, it } from 'vitest'
import { scanBudget } from './scanBudgetData'
import { phoneCase, productFrame } from './products'

describe('simulated checks of accepted Astra matches', () => {
  it.each([
    ['shift', 28, 10, 3, 1, 4, [25, 3, 5, 14, 8, 38], [2, 8, 9, 11, 16, 25]],
    ['centre', 26, 8, 3, 2, 4, [35, 5, 3, 14, 8, 38], [1, 4, 8, 9, 14, 21]],
    ['phone', 48, 7, 0, 0, 1, [88], [11]],
  ] as const)(
    'orders the %s matches by ascending support and picture',
    (set, total, split, splitErrors, six, twelve, numbers, positions) => {
      const report = scanBudget(set, 12)
      expect(report).toMatchObject({ total, split, splitErrors, found: twelve })
      expect(report.errors.map((r) => r.n)).toEqual(numbers)
      expect(report.errors.map((r) => r.step)).toEqual(positions)
      expect(report.errors.filter((r) => !r.split).map((r) => r.n)).toEqual(
        set === 'phone' ? [88] : [14, 8, 38],
      )
      expect(scanBudget(set, 6).found).toBe(six)
      expect(scanBudget(set, -1).checks).toBe(0)
      expect(scanBudget(set, 1000).checks).toBe(total)
      const byScore = Array.from({ length: set === 'phone' ? 96 : 48 }, (_, i) => {
        const { answers } = set === 'phone' ? phoneCase(i + 1) : productFrame(i + 1, set)
        return { n: i + 1, ...answers.astra }
      })
        .filter((row) => row.accept)
        .sort((a, b) => a.rank - b.rank)
      expect(report.cases.map((r) => r.n)).toEqual(byScore.map((r) => r.n))
      for (let i = 0; i <= total; i++) {
        const summary = scanBudget(set, i)
        const hit = (r: (typeof byScore)[number]) => r.grade !== 'hit'
        expect(summary.found).toBe(byScore.slice(0, i).filter(hit).length)
        expect(summary.random).toBeCloseTo((i * numbers.length) / total)
        expect(summary.cases.filter((r) => r.checked)).toHaveLength(i)
        if (i === 0 || i === total || byScore[i - 1].rank !== byScore[i].rank) {
          expect(summary.tie).toBeNull()
        } else {
          const extreme = (sign: number) =>
            [...byScore]
              .sort((a, b) => a.rank - b.rank || sign * (+hit(a) - +hit(b)))
              .slice(0, i)
              .filter(hit).length
          expect(summary.tie).toMatchObject({ low: extreme(1), high: extreme(-1) })
        }
      }
    },
  )

  it('keeps same-score boundaries visible even when no mistakes can move', () => {
    expect(scanBudget('shift', 12).tie).toEqual({ support: 98, slots: 1, size: 3, low: 4, high: 4 })
    expect(scanBudget('shift', 16).tie).toEqual({ support: 99, slots: 2, size: 12, low: 4, high: 6 })
    expect(scanBudget('centre', 12).tie).toBeNull()
    expect(scanBudget('phone', 12).tie).toEqual({ support: 98, slots: 1, size: 2, low: 1, high: 1 })
  })

  it('distinguishes agreement on a guess from agreement to accept a product', () => {
    for (const mode of ['shift', 'centre'] as const) {
      const { answers, target } = productFrame(14, mode)
      expect(Object.values(answers).map((a) => a.guess)).toEqual([1916, 1916, 1916, 1916])
      expect(target.label).toBe(1915)
      expect(Object.values(answers).filter((a) => a.accept)).toHaveLength(mode === 'shift' ? 4 : 1)
    }
    const shared = scanBudget('shift', 28).cases.filter(({ n }) =>
      Object.values(productFrame(n, 'shift').answers).every(
        (a) => a.accept && a.guess === productFrame(n, 'shift').answers.astra.guess,
      ),
    )
    expect(shared.map((r) => r.n)).toEqual([14])
  })
})
