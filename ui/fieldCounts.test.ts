import { expect, it } from 'vitest'
import data from '../docs/camera-results.json'
import { cameraPanel } from './fieldCounts'

it('shows where identical lower totals came from', () => {
  const all = cameraPanel(data, 0)
  expect(all.arms.map((x) => x.lower)).toEqual([
    { intended: 17, assigned: 13, matched: 11 },
    { intended: 17, assigned: 13, matched: 8 },
  ])
  expect(all.arms[0].matrix).toEqual([
    [15, 0, 1, 5, 2],
    [2, 11, 0, 4, 0],
    [1, 2, 27, 6, 2],
  ])
  const first = cameraPanel(data, 1)
  expect(first.arms.map((x) => [x.lower.assigned, x.lower.matched, x.matrix[2][1]])).toEqual([
    [4, 4, 0],
    [4, 1, 3],
  ])
})
it('keeps camera failures separate from withheld answers on the second camera', () => {
  const { arms, overlap, n } = cameraPanel(data, 2)
  expect([n, overlap]).toEqual([38, 33])
  expect(arms.map((x) => [x.hits, x.wrong, x.unknown, x.skipped, x.offTargets, x.falseShelf])).toEqual([
    [27, 2, 5, 4, 18, 2],
    [20, 4, 10, 4, 18, 1],
  ])
})
it('rejects a mismatched archive', () => {
  const copy = structuredClone(data)
  copy.totals.astra.lower.matched++
  expect(() => cameraPanel(copy, 0)).toThrow(/disagree/)
  expect(() => cameraPanel(data, 3)).toThrow()
})
