import { describe, expect, it } from 'vitest'
import {
  currentPose,
  displacement,
  hands,
  looks,
  poses,
  rowLabel,
  selectedPose,
  shelf,
  width,
  height,
} from './reach'

describe('Matched look and hand poses', () => {
  it('uses one fixed head and eye pose per gaze and independent hand positions', () => {
    const photos = new Set<string>()
    for (const look of looks) {
      for (const hand of hands) {
        const pose = currentPose(new URLSearchParams(selectedPose(look, hand)))
        const { sample, reference } = pose
        photos.add(sample.file)
        expect(sample.look).toBe(look)
        expect(sample.aim).toBe(hand)
        expect(reference.aim).toBe('rest')
        expect(sample.head).toEqual(reference.head)
        expect(sample.eye).toEqual(reference.eye)
        expect(sample.target_px).toEqual(reference.target_px)
        expect(rowLabel(sample.target).toLowerCase()).toBe(look)
        expect(sample.hand).toBe(hand === 'rest' ? 'none' : hand === 'upper' ? 'A1' : 'B1')
        expect(sample.gap === null ? null : Math.round(sample.gap)).toBe(hand === 'rest' ? null : 80)
        expect(sample.joint.contact).toBe(hand === 'rest' ? 'clear' : 'unknown')
      }
    }
    expect(photos.size).toBe(6)
  })
  it('compares the upper extension to the right rest pose in original pixels', () => {
    const pose = currentPose(new URLSearchParams())
    const { shift, finger, estimate, rest } = displacement(pose)
    expect(estimate).toEqual([510, 196.875])
    expect(rest).toEqual([650, 163.125])
    expect(shift).toBeCloseTo(144.01, 1)
    expect(finger).toBeCloseTo(3.62, 2)
    expect(pose.sample.local).toBe('A1')
    expect(pose.reference.local).toBe('A1')
    expect(displacement(currentPose(new URLSearchParams('hand=lower'))).shift).toBe(0)
  })
  it('keeps abstentions distinct from zero displacement and hidden fingertips', () => {
    for (const hand of hands) {
      const data = displacement(currentPose(new URLSearchParams(selectedPose('lower', hand))))
      expect(data.shift).toBeNull()
      expect(data.rest).toBeNull()
      expect(data.estimate === null).toBe(hand !== 'lower')
    }
    expect(displacement(currentPose(new URLSearchParams('hand=rest'))).finger).toBeNull()
  })
  it('projects the two broad zones from the archived corners and ignores invalid URL data', () => {
    const pose = currentPose(new URLSearchParams('look=__proto__&hand=../arbitrary'))
    expect(pose.sample.file).toBe('upper_upper.webp')
    expect(shelf(0, 0)[0]).toBeCloseTo(0.327143 * width)
    expect(shelf(1, 1)[1]).toBeCloseTo(0.8847 * height)
    expect(poses.filter((r) => r.local === r.target)).toHaveLength(4)
    expect(poses.filter((r) => r.local === 'unknown')).toHaveLength(2)
    expect(
      poses.filter(
        (r) => r.joint.look === r.target && r.joint.hand === r.hand && r.original === r.target,
      ),
    ).toHaveLength(6)
  })
})
