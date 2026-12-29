import { describe, expect, it } from 'vitest'
import { decision, turns } from './elevationTurns'
import data from '../docs/elevation-turn.json'

describe('local elevation differences', () => {
  it('separates a direction without a marker change from a known reversal', () => {
    const row = { ...data.rows[0], markers: '25', calls: ['AAU', 'BBU', 'BUU', 'XXX'] }
    expect(decision(row, 1, 2)).toBe('wrong')
    expect(decision({ ...row, markers: '52' }, 1, 2)).toBe('right')
    expect(decision({ ...row, markers: '22' }, 1, 2)).toBe('direction')
    expect(decision(row, 1, 5)).toBe('below')
    expect(decision(row, 2, 2)).toBe('right')
    expect(decision(row, 4, 2)).toBe('below')
    expect(decision(row, 8, 0)).toBe('failed')
  })
  it('compares repeated photographs while keeping their person groups', () => {
    const primary = turns(1, 2, 'fixed', 'all')
    expect(primary.same).toMatchObject({
      pairs: 50,
      people: 50,
      affected: 0,
      direction: 0,
      below: 48,
      failed: 2,
    })
    expect(primary.changing).toMatchObject({ pairs: 150, right: 81, wrong: 1, below: 63, failed: 5 })
    const cross = turns(1, 2, 'all', 'all')
    expect(cross.same).toMatchObject({
      pairs: 300,
      people: 50,
      affected: 44,
      direction: 141,
      below: 147,
      failed: 12,
    })
    expect(cross.changing).toMatchObject({ pairs: 300, right: 161, wrong: 25, below: 102, failed: 12 })
    const close = turns(1, 2, 'all', 'close')
    expect(close.changing).toEqual(cross.changing)
    expect(close.same).toMatchObject({
      pairs: 242,
      people: 50,
      affected: 42,
      direction: 116,
      below: 121,
      failed: 5,
    })
    const both = turns(1, 2, 'all', 'both')
    expect(both.changing).toMatchObject({ pairs: 104, right: 57, wrong: 7, below: 32, failed: 8 })
    expect(both.same).toMatchObject({
      pairs: 84,
      people: 34,
      affected: 25,
      direction: 40,
      below: 41,
      failed: 3,
    })
    expect(turns(8, 2, 'fixed', 'both').changing).toMatchObject({
      right: 76,
      kept: 57,
      gained: 19,
      lost: 24,
    })
  })
  it('conserves all the denominators at every setting and filter', () => {
    for (const group of ['fixed', 'all', 'lm', 'mr', 'lr'] as const) {
      for (const check of ['all', 'close', 'steady', 'both'] as const) {
        for (const size of [1, 2, 4, 8] as const) {
          let last = Infinity
          for (const cutoff of [0, 2, 5] as const) {
            const { changing: c, same: s } = turns(size, cutoff, group, check)
            expect(c.pairs).toBeGreaterThan(0)
            expect(s.pairs).toBeGreaterThan(0)
            expect(c.right + c.wrong + c.below + c.failed).toBe(c.pairs)
            expect(s.direction + s.below + s.failed).toBe(s.pairs)
            expect(c.kept + c.gained).toBe(c.right)
            expect(c.kept + c.lost).toBe(turns(1, cutoff, group, check).changing.right)
            expect(s.affected).toBeLessThanOrEqual(Math.min(s.people, s.direction))
            expect(s.direction).toBeLessThanOrEqual(last)
            last = s.direction
          }
        }
      }
    }
  })
})
