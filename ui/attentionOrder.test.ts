import { describe, expect, it } from 'vitest'
import frozen from '../docs/attention-order.json'
import { classify, scores, scramble } from './attentionOrder'

describe('ordered attention samples', () => {
  it('agrees with the independent trial using all 630 pairs', () => {
    for (const reader of ['astra', 'local'] as const)
      for (const level of ['cell', 'row'] as const) {
        const c = scores(reader, level, 0)
        const truth = frozen.summary[level]
        const arm = truth[reader]
        expect(c.exact).toBe(arm.exact)
        expect(c.moves).toBe(arm.event_exact)
        expect(c.calls).toBe(arm.calls)
        expect(c.wrong + c.moves).toBe(arm.hit)
        expect(c.unscored).toBe(arm.missing)
        expect(c.off).toBe(arm.off)
        expect(c.extra).toBe(arm.extra)
        expect(c.pairs.length).toBe(truth.candidates)
        expect(c.repeated.length).toBe(frozen.summary.repeated.changed)
        expect(c.pairs.filter((i) => i.change)).toHaveLength(truth.event)
      }
  })
  it('keeps all six bins and missing positions fixed per sequence', () => {
    for (const [i, r] of frozen.runs.entries())
      for (const read of [r.astra, r.local]) {
        const result = scramble(read, 19, i)
        expect(result.split('').sort()).toEqual(read.split('').sort())
        expect(result.replace(/[1-6]/g, '-')).toBe(read.replace(/[1-6]/g, '-'))
        expect(scramble(read, 19, i)).toBe(result)
      }
    expect(scores('astra', 'cell', 1).moves).toBeLessThan(76)
  })
  it('scores both endpoints and excludes reference gaps', () => {
    const example = { target: '14-6x', astra: '', local: '', between: '....' }
    expect(classify(example, '36526', 'row', 0).correct).toBe(true)
    expect(classify(example, '36526', 'cell', 0).correct).toBe(false)
    expect(classify(example, '36526', 'row', 1).absent).toBe(true)
    expect(classify(example, '36526', 'cell', 3).eligible).toBe(false)
    expect(classify(example, '36526', 'row', 3).absent).toBe(false)
  })
})
