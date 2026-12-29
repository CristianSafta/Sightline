import { describe, expect, it } from 'vitest'
import source from '../docs/turn-pairs.json'
import estimates from '../docs/turn-pairs-intervals.json'
import { mainReaders, detailReaders, ordered, paired, type Reader, type Block } from './turnPairs'

const row: Block = {
  group: '01',
  poses: 'ml',
  earlierLeft: false,
  geometry: { head: 'ABAB' },
  answers: { visible: 'UABU', eyes: 'XABU' },
}

describe('four comparisons of the same photographs', () => {
  it('uses screen side only for the pair reader', () => {
    expect(ordered(row, 'visible')).toBe('UBAU')
    expect(ordered(row, 'head')).toBe('ABAB')
    expect(ordered({ ...row, earlierLeft: true }, 'visible')).toBe('UABU')
    expect(() => ordered(row, 'eighth')).toThrow(/Missing/)
    expect(() => ordered({ ...row, answers: { visible: 'AAB?' } }, 'visible')).toThrow(/Unexpected/)
    expect(() => ordered({ ...row, poses: 'invalid' }, 'intel2')).toThrow(/Missing/)
  })

  it('treats a failed comparison differently from an explicit abstention', () => {
    expect(paired([row], 'visible')).toMatchObject({ both: 1, strict: 1, direction: 0 })
    expect(paired([row], 'eyes')).toMatchObject({ both: 1, strict: 0, far: { failed: 1, below: 0 } })
    expect(paired([row, { ...row, earlierLeft: true }], 'visible')).toMatchObject({
      people: 1,
      both: 1,
      strict: 1,
      correct: 2,
      opposite: 2,
    })
    expect(paired([row, row], 'head')).toMatchObject({
      direction: 4,
      affected: 1,
      correct: 4,
      strict: 0,
    })
  })

  it('rebuilds the previous Intel counts from all 600 original comparisons', () => {
    const people = Array.from({ length: 50 }, (_, i) => String(i + 1).padStart(2, '0'))
    const rows = people.flatMap((group) => ['ml', 'mr', 'lr'].map((poses) => ({ ...row, group, poses })))
    expect(paired(rows, 'intel2')).toMatchObject({
      n: 150,
      people: 50,
      both: 32,
      strict: 18,
      correct: 161,
      opposite: 25,
      direction: 141,
      affected: 44,
    })
    expect(paired(rows, 'intel0')).toMatchObject({ correct: 225, both: 82, strict: 0 })
    expect(paired(rows, 'intel5')).toMatchObject({ correct: 71, both: 6, strict: 6 })
  })
})

describe('recorded direction decisions', () => {
  it('agrees with the public Python count on all 13 reader and detail combinations', () => {
    type Measures = Partial<Record<Reader, typeof estimates.all.visible>>
    const input: Block[] = source.rows
    const check = (subset: Block[], readers: readonly Reader[], table: Measures) => {
      for (const reader of readers) {
        const result = paired(subset, reader)
        const checked = table[reader]!
        expect(checked.both.denominator).toBe(result.n)
        expect(checked.direction.denominator).toBe(result.n * 2)
        for (const key of ['both', 'strict', 'direction', 'correct', 'opposite'] as const) {
          expect(result[key]).toBe(checked[key].count)
        }
        expect(checked.gap.count).toBe(result.correct + result.opposite - result.direction)
        expect(checked.signed.count).toBe(result.correct - result.opposite)
        for (const e of [result.far, result.toFar, result.near, result.toNear]) {
          expect(e.right + e.wrong + e.direction + e.below + e.failed).toBe(result.n)
          expect(e.earlier + e.later + e.below + e.failed).toBe(result.n)
        }
      }
    }
    check(input, mainReaders, estimates.all)
    check(
      input.filter((x) => x.answers.eyes !== undefined),
      detailReaders,
      estimates.detail,
    )
  })
})
