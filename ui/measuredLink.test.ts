import { expect, it } from 'vitest'
import study from '../docs/mogaze.json'
import { compareMoves } from './MeasuredLink'

it('keeps unclear events visible and compares the nearest object on exactly the chosen moves', () => {
  const all = compareMoves(study.total, false)
  const clear = compareMoves(study.total, true)
  expect(all).toMatchObject({ n: 1435, nearby: 528, unclear: 517, different: 33 })
  expect(clear).toMatchObject({ n: 918, nearby: 346, unclear: 517, different: 33 })
  expect(all.expected).toBe(study.shuffle.expected)
  expect(clear.expected).toBe(all.expected)
  expect(all.gain).toBeCloseTo(45.48)
  expect(clear.gain).toBeCloseTo(71.1)
})

it('uses each participant’s own moves, matched subset and shuffled expectation', () => {
  for (const row of Object.values(study.participants)) {
    for (const mode of [false, true]) {
      const score = compareMoves(row, mode)
      const numerator = row.products.reduce((sum, product, size) => sum + (size ? product / size : 0), 0)
      expect(score.expected).toBeCloseTo(numerator, 5)
      expect(score.n).toBe(mode ? row.gaze.called : row.events)
      expect(score.nearby).toBe(mode ? row.nearest.matches_on_gaze_calls : row.nearest.matches)
      expect(row.gaze.matches + score.different + score.unclear).toBe(row.events)
      expect(score.gain).toBeGreaterThan(0)
    }
  }
})
