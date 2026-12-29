import { expect, it } from 'vitest'
import {
  chosen,
  data,
  filters,
  focusBounds,
  inside,
  maskBytes,
  methods,
  normal,
  recoveryUrl,
  setupFor,
  shape,
  stricter,
  type Focus,
} from './recover'
it('checks all 112 source masks and grade counts at the original pixel', () => {
  for (const subset of ['solo', 'held'] as const) {
    const { cases, totals } = data[subset]
    const masks = cases.map(maskBytes)
    expect(cases).toHaveLength(subset === 'held' ? 96 : 16)
    for (const method of methods) {
      const result = totals.metrics[method]
      const count = { hit: 0, miss: 0, wrong: 0, false: 0, absent: 0, excluded_on: 0, excluded_off: 0 }
      cases.forEach((t, i) => {
        const { point, grade } = t.answers[method]
        const mask = masks[i]
        expect(mask === null).toBe(t.kind === 'distractor')
        if (Array.isArray(point)) {
          const [x, y] = point
          expect(y).toBeGreaterThanOrEqual(96)
          const hit = inside(mask, x, y)
          expect(grade).toBe(t.kind === 'distractor' ? 'false' : hit ? 'hit' : 'off')
          if (t.kind === 'excluded') count[hit ? 'excluded_on' : 'excluded_off']++
          else if (t.kind === 'distractor') count.false++
          else count[hit ? 'hit' : 'wrong']++
        } else {
          expect(point).toBe(null)
          expect(grade).toBe('withheld')
          if (t.kind === 'target') count.miss++
          if (t.kind === 'distractor') count.absent++
        }
        const [x, y, w, h] = focusBounds(t, method, mask)
        expect(x >= 0 && x + w <= 640 && y >= 96 && y + h <= 480).toBe(true)
      })
      expect(result).toMatchObject(count)
    }
  }
  expect(shape(null)).toBe('')
  const mask = new Uint8Array(38400)
  mask[96 * 80] = 128 + 64
  mask[96 * 80 + 79] = 1
  expect(shape(mask)).toBe('M0 96H2v1H0ZM639 96H640v1H639Z')
  expect(inside(mask, -1, 97)).toBe(false)
  expect(inside(mask, 640, 95)).toBe(false)
})
it('normalizes every filter and method, including zero rows', () => {
  for (const subset of ['held', 'solo'] as const)
    for (const filter of filters)
      for (const method of methods) {
        const focus: Focus = { subset, filter, method, n: 150 }
        const valid = normal(focus)
        expect(valid.filter).toBe(chosen(focus).length ? filter : 'all')
        expect(setupFor(new URLSearchParams(recoveryUrl(valid)))).toEqual(valid)
      }
  expect(setupFor(new URLSearchParams('method=toString&n=-2&filter=__proto__'))).toEqual({
    subset: 'held',
    method: 'astra',
    filter: 'all',
    n: 1,
  })
  expect(setupFor(new URLSearchParams()).n).toBe(39)
})
it('explores stricter matching without changing the frozen baseline', () => {
  expect(stricter(0.4, false)).toEqual({ hit: 37, wrong: 9, false: 41, miss: 1, calls: 0 })
  expect(stricter(0.4, true)).toEqual({ hit: 38, wrong: 9, false: 41, miss: 0, calls: 9 })
  expect(stricter(0.75, false)).toEqual({ hit: 24, wrong: 0, false: 0, miss: 23, calls: 0 })
  expect(stricter(0.75, true)).toEqual({ hit: 47, wrong: 0, false: 0, miss: 0, calls: 72 })
  expect(stricter(1, true)).toEqual({ hit: 47, wrong: 0, false: 0, miss: 0, calls: 96 })
  for (const bad of [0.39, 1.3, NaN]) expect(() => stricter(bad, false)).toThrow()
  let last = stricter(0.4, false)
  for (let x = 41; x <= 100; x++) {
    const only = stricter(x / 100, false)
    const joint = stricter(x / 100, true)
    expect(only.hit + only.wrong + only.miss).toBe(47)
    expect(only.hit <= last.hit && only.false <= last.false && only.wrong <= last.wrong).toBe(true)
    expect(joint.calls).toBe(96 - only.hit - only.wrong - only.false)
    last = only
  }
})
