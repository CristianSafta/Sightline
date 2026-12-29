import { describe, expect, test } from 'vitest'
import { turnDegrees } from './robotPose'
import type { Q } from './pose'
import { example } from '../docs/robot-results.json'

describe('robot rotation', () => {
  const identity: Q = [0, 0, 0, 1]
  test('the shortest angle is independent of sign and order', () => {
    expect(turnDegrees(identity, [0, 0, 0, -1])).toBe(0)
    expect(turnDegrees(identity, [0, -1, 0, 0])).toBe(180)
    expect(turnDegrees([0, 0, Math.SQRT1_2, -Math.SQRT1_2], identity)).toBeCloseTo(90, 9)
  })
  test('normalize small roundoff, reject non-unit inputs even if their lengths cancel', () => {
    expect(turnDegrees([0, 0, 0, 1.00000001], identity)).toBeCloseTo(0)
    expect(() => turnDegrees([0, 0, 2, 0], [0, 0, 0, 0.5])).toThrow()
    expect(() => turnDegrees(identity, [NaN, 0, 0, 1])).toThrow()
  })
  test('matches Python matrix difference on real poses', () => {
    for (const k of ['single', 'fixed', 'rectangle'] as const) {
      const [a, b] = example.images.map((i) => i.observations[k].pose.rotation as Q)
      expect(turnDegrees(b, a)).toBeCloseTo(example.methods[k].visual_deg, 6)
    }
  })
})
