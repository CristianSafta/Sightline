import { expect, it } from 'vitest'
import { combine, rollup, trace, photoView, viewQuery } from './survey'

it('keeps only supported controls in a link to a public study', () => {
  const encoded = 'set=survey&model=gaze&camera=0&zone=B2&show=targets'
  const parse = (params: string) => photoView(new URLSearchParams(params))
  expect(viewQuery(parse(encoded + '&name=drop'))).toBe(encoded)
  expect(viewQuery(parse('set=bad&camera=1&zone=B7&model=n/a'))).toBe('')
  expect(viewQuery(parse('set=pilot&camera=-1&zone=off'))).toBe('set=pilot&zone=off')
  expect(viewQuery(parse('set=survey&camera=1&zone=unknown'))).toBe('set=survey&camera=1&zone=unknown')
  expect(parse('set=full&camera=0')).toEqual(parse(''))
})
const matrix = () => Array.from({ length: 7 }, () => Array<number>(8).fill(0))
it('traces estimates back to targets, targets to estimates, and unknowns only to targets', () => {
  const a = matrix(),
    b = matrix()
  a[1][1] = 3
  a[3][1] = 1
  a[6][1] = 4
  a[1][7] = 1
  a[6][6] = 6
  b[1][1] = 1
  b[1][6] = 2
  b[6][7] = 2
  const both = combine([a, b])
  expect(a[1][1]).toBe(3)
  expect(rollup(both)).toMatchObject({
    n: 20,
    answered: 17,
    hits: 10,
    wrong: 7,
    unknown: 3,
    shelf: 9,
    off: 8,
    falseShelf: 4,
    offTargets: 12,
  })
  expect(trace(both, 1, true)).toEqual({
    bySource: [0, 4, 0, 1, 0, 0, 4],
    total: 9,
    correct: 4,
    called: 9,
    expected: 7,
  })
  expect(trace(both, 1, false)).toMatchObject({
    bySource: [0, 4, 0, 0, 0, 0, 2, 1],
    total: 7,
    correct: 4,
  })
  expect(trace(both, 7, false)).toEqual(trace(both, 7, true))
  expect(trace(both, 7, true)).toEqual({
    bySource: [0, 1, 0, 0, 0, 0, 2],
    total: 3,
    correct: 0,
    called: 3,
    expected: 0,
  })
  expect(trace(both, 2, true).total).toBe(0)
})
it('always partitions a camera into correct, wrong and withheld opportunities', () => {
  const m = matrix()
  m[2][7] = 9
  m[6][7] = 6
  expect(rollup(m)).toMatchObject({
    n: 15,
    answered: 0,
    hits: 0,
    wrong: 0,
    unknown: 15,
    shelf: 0,
    off: 0,
    falseShelf: 0,
    offTargets: 6,
  })
})
