import { describe, it, expect } from 'vitest'
import {
  comparePairs,
  controls,
  scorePairs,
  selectPairs,
  filters,
  readers,
  contrasts,
  type Pair,
} from './elevation'
import data from '../docs/elevation.json'
import stats from '../docs/elevation-intervals.json'
import routing from '../docs/elevation-routing.json'

describe('paired downward looks', () => {
  it('counts the same photograph when its screen position reverses', () => {
    const rows: Pair[] = ['AB', 'BA', 'AA', 'UU', 'UB', 'BU'].map((x) => ({
      group: '01',
      pose: 'left',
      answer: 'A',
      stability: 'aligned',
      flags: {
        smallPitch: true,
        smallRotation: true,
        fallback: false,
        cameraMoved: false,
        pilot: false,
      },
      methods: { visible: x[0], lower: 'U', eyes: 'A', gaze: 'U', head: 'A' },
      audit: { swapped: x[1], same: x[1], later: 'B', withinDegree: true },
    }))
    expect(controls(rows)).toEqual({
      identical: 2,
      different: 1,
      one: 2,
      both: 1,
      rightAgain: 1,
      original: 2,
      swapped: 2,
      chosen: 4,
      later: 2,
      pairs: 6,
    })
    const diff = comparePairs(rows, 'visible', 'eyes')
    expect([diff.common, diff.lost, diff.gained, diff.neither]).toEqual([2, 0, 4, 0])
    expect(diff.matrix.below.right).toBe(2)
  })

  it('counts every response in each subset including failure and no decision', () => {
    const n = [150, 28, 15, 122, 90, 45, 82, 103, 50, 50, 50, 75, 75, 145, 149, 147]
    expect(filters.map(([k]) => selectPairs(data.rows, k).length)).toEqual(n)
    for (const [filter] of filters) {
      const subset = selectPairs(data.rows, filter)
      for (const [key] of readers) {
        const s = scorePairs(subset, key)
        expect(s.right + s.wrong + s.below).toBe(subset.length)
        if (filter === 'all') {
          const totals = stats.intervals
          for (const [field, v] of Object.entries(s)) {
            const col = key + '.' + (field === 'below' ? 'unclear' : field)
            expect(v).toEqual(totals[col as keyof typeof totals].count)
          }
        }
      }
      for (const [x, y] of contrasts) {
        const { matrix, common, gained, lost, neither } = comparePairs(subset, x, y)
        expect(common + lost + gained + neither).toBe(subset.length)
        expect(common + lost).toBe(scorePairs(subset, x).right)
        expect(common + gained).toBe(scorePairs(subset, y).right)
        expect(
          Object.values(matrix)
            .flatMap((line) => Object.values(line))
            .reduce((a, b) => a + b, 0),
        ).toBe(subset.length)
      }
    }
  })
  it('agrees with the independent local replay for changes and same-marker controls', () => {
    const q = controls(data.rows)
    expect(q.pairs).toBe(50)
    expect(q.chosen).toBe(routing.rules.astra.same.direction)
    const s = scorePairs(selectPairs(data.rows, 'opposes'), 'visible')
    expect(s.right).toBe(routing.rules.astra.opposes.right)
    expect(s.below).toBe(routing.rules.astra.opposes.unclear)
    const { matrix } = comparePairs(data.rows, 'visible', 'gaze')
    expect(matrix.right.right).toBe(routing.rules.agree.all.right)
    expect(matrix.wrong.wrong).toBe(routing.rules.agree.all.wrong)
  })
})
