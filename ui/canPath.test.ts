import { describe, expect, it } from 'vitest'
import {
  choices,
  setupFor,
  pathAddress,
  clampFrame,
  events,
  evidence,
  observe,
  curve,
  trace,
  sourcePose,
  motionData,
  second,
  type PathSetup,
} from './canPath'
import { slots } from './shelfChange'

describe('Follow the can', () => {
  it('maps every source pose and gap into the recorded study', () => {
    let matches = 0
    for (const slot of slots)
      for (const story of events) {
        const setup = { slot, story, method: 'adaptive' } as const
        const values = curve(setup)
        const points = values.map((_, i) => observe(setup, i))
        const support = points.flatMap((o, i) => (o?.reference.clear ? [i] : []))
        expect(values).toHaveLength(397)
        expect(points[0]).toEqual(points[396])
        expect(values[0]).toBe(0)
        expect(values.filter((d) => d === null)).toHaveLength(story.startsWith('gap') ? 61 : 0)
        expect(trace(values).split('M').length).toBe(story.startsWith('gap') ? 3 : 2)
        expect(support).toEqual(evidence(setup).story.support)
        expect(support).toHaveLength(events.indexOf(story) < 3 ? 29 : 0)
        for (const method of choices) {
          const selected = { slot, story, method }
          expect(setupFor(new URLSearchParams(pathAddress(selected)))).toEqual(selected)
          const data = evidence(selected)
          if (data.picks) expect(data.picks).toHaveLength(5)
          if (data.answer?.supported) {
            matches++
            expect(support).toContain(data.focus)
            if (data.picks) expect(data.picks).toContain(data.focus)
          }
          if (data.picks && !data.answer) {
            expect(support.some((n) => data.picks!.includes(n))).toBe(false)
            if (support.length) expect(data.focus).toBe(support[0] - 2)
          }
          if (method === 'local' && support.length)
            expect(values[data.focus]).toBe(Math.max(...values.map((v) => v ?? 0)))
        }
      }
    expect(matches).toBe(20)
    expect(Object.keys(motionData.sources)).toHaveLength(114)
  })
  it('normalizes out of range and unrecognized values', () => {
    const init: PathSetup = { slot: 'A', story: 'third', method: 'adaptive' }
    expect(setupFor(new URLSearchParams('method=constructor&slot=C&story=rewrite'))).toEqual(init)
    expect(second(396)).toBe('16.50 s')
    expect(clampFrame(NaN)).toBe(0)
    expect(sourcePose(init, -3)).toBe(0)
    expect(sourcePose({ ...init, slot: 'B' }, 401)).toBe(132)
    expect(observe({ ...init, story: 'gap3' }, 320)).toBeNull()
    expect(evidence(init).focus).toBe(319)
  })
})
