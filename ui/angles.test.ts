import { expect, test } from 'vitest'
import {
  angleCases,
  angleView,
  angleQuery,
  pairFor,
  counts,
  percentArea,
  replay,
  rules,
  runs,
} from './angles'

test('all view links stay inside the verified gallery', () => {
  const seen = new Set<string>()
  for (const item of angleCases) {
    for (const camera of [1, 2] as const)
      for (const full of [true, false])
        for (const earlier of [true, false]) {
          const v = angleView(new URLSearchParams(angleQuery({ item, camera, earlier, full })))
          expect(v).toEqual({ item, camera, full, earlier: earlier && item.key !== 'pot' })
          const pair = pairFor(v)
          expect(pair[1].seconds).toBe(item.t + 1)
          expect(pair[0].seconds).toBe(item.t - 5 - (v.earlier ? 0.5 : 0))
          expect(pair.every((pic) => pic.camera === camera && pic.pair === item.pair)).toBe(true)
          for (const pic of pair) seen.add(pic.file)
          expect(item.readings.every(Boolean)).toBe(true)
        }
  }
  expect([...seen].sort()).toEqual(Object.keys(replay.media.frames).sort())
  expect(seen.size).toBe(28)
  const start = angleView(new URLSearchParams('case=../a&camera=4&start=bad&size=0'))
  expect(start).toEqual({ item: angleCases[0], camera: 2, earlier: false, full: false })
  expect(percentArea(start.item.original)).toBe('11.3%')
  expect(percentArea(start.item.alternative)).toBe('0.2%')
})

test('two credited requests and a missed time, no claims about ground truth', () => {
  expect(counts.opportunities).toBe(56)
  expect(counts.reviewed).toBe(40)
  expect(counts.qualified.map((c) => [c.t, c.check])).toEqual([
    [51, true],
    [36, true],
    [146, false],
  ])
  expect(counts.otherSide).toBe(3)
  for (const [rule] of rules) {
    for (const r of runs) expect(r.methods[rule].new).toBe(rule === 'fixed' ? 0 : 1)
  }
  expect(replay.study.winners).toEqual([])
})
