import { describe, it, expect } from 'vitest'
import { handPictures } from './handPictures'

describe('timing around a hand at the shelf', () => {
  it('retains the opening and ending without using an index as elapsed time', () => {
    const times = [0, 0.02, 0.1, 0.15, 0.54, 0.61, 1.1, 1.48, 1.56, 1.66, 1.72, 1.9]
    expect(handPictures(times, { first: 1, arrive: 4, leave: 6, last: 10 })).toEqual([1, 3, 5, 7, 10])
    expect(handPictures(times, { first: 0, arrive: 5, leave: 5, last: 11 })).toEqual([0, 3, 5, 6, 11])
    expect(handPictures(times, { first: 1, arrive: 3, leave: 3, last: 5 })).toEqual([1, 2, 3, 4, 5])
  })
  it('breaks time ties earlier and never collides with a mark', () => {
    const times = [0, 0.1, 0.3, 0.6, 0.8, 1, 1.1, 1.3, 1.61]
    expect(handPictures(times, { first: 0, arrive: 3, leave: 4, last: 8 })).toEqual([0, 1, 3, 6, 8])
  })
  it('keeps three distinct pictures between every pair of valid endpoints', () => {
    const s = Array.from({ length: 16 }, (_, i) => 0.3 + i * 0.071 + 0.02 * (i % 3))
    let n = 0
    for (let first = 0; first <= 11; first++)
      for (let last = first + 4; last < 16; last++)
        for (let arrive = first + 2; arrive <= last - 2; arrive++)
          for (let leave = arrive; leave <= last - 2; leave++) {
            const [a, b, c, d, e] = handPictures(s, { first, last, arrive, leave })
            expect([a, e]).toEqual([first, last])
            expect(a < b && b < arrive && arrive <= c && c <= leave && leave < d && d < e).toBe(true)
            n++
          }
    expect(n).toBe(1365)
  })
  it('does not reinterpret invalid marks or non-increasing times', () => {
    const s = [0, 1, 2, 3, 4, 5]
    const good = { first: 0, arrive: 2, leave: 3, last: 5 }
    for (const bad of [
      { first: 1 },
      { arrive: 2.1 },
      { leave: 1 },
      { last: 4 },
      { last: 6 },
      { first: -1 },
    ]) {
      expect(() => handPictures(s, { ...good, ...bad })).toThrow()
    }
    for (const x of [1, 4, NaN, Infinity, -1])
      expect(() => handPictures([0, 1, x, 3, 4, 5], good)).toThrow()
  })
})
