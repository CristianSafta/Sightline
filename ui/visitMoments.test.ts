import { describe, expect, it } from 'vitest'
import { VisitMoments, type VisitProposal } from './visitMoments'

type Effect = {
  width?: number
  height?: number
  mirror?: boolean
  pan?: number
  light?: number
  obstruction?: boolean
  dot?: number
}

// A growing strip over a textured background, plus independent nuisance changes.
function image(extension: number, effect: Effect = {}) {
  const { width = 160, height = 96, pan = 0, light = 0 } = effect
  const data = new Uint8ClampedArray(width * height * 4)
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const k = 4 * (y * width + x)
      const u = (effect.mirror ? width - 1 - x : x) + pan
      const strip = y >= 30 && y < 46 && u >= 15 && u < 20 + extension
      const flash = effect.obstruction && y > 54 && y < 92 && u > 10 && u < 91
      const dot = effect.dot !== undefined && Math.abs(x - effect.dot) < 2 && y < 3
      const texture = 74 + ((Math.floor((u + 10) / 7) * 43 + Math.floor(y / 9) * 17) % 88)
      const value = (strip ? 220 : flash || dot ? 20 : texture) + light
      data[k] = data[k + 1] = data[k + 2] = value
      data[k + 3] = 255
    }
  }
  return { data, width, height }
}

function collect(count: number, draw: (i: number) => ReturnType<typeof image>) {
  const picker = new VisitMoments()
  for (let i = 0; i < count; i++) {
    const pixels = draw(i)
    picker.observe(pixels, i / 12)
    pixels.data.fill(0) // The caller may reuse the buffer immediately.
  }
  return picker.finish()
}

function sequence(lead: number, tail: number, effects: (i: number) => Effect) {
  // Move out, pause, move partway back, pause, return, then settle.
  const trace = [
    ...Array(lead).fill(0),
    ...Array.from({ length: 12 }, (_, i) => 3 * (i + 1)),
    ...Array(7).fill(36),
    ...Array.from({ length: 6 }, (_, i) => 36 - 3 * (i + 1)),
    ...Array(8).fill(18),
    ...Array.from({ length: 6 }, (_, i) => 18 - 3 * (i + 1)),
    ...Array(tail).fill(0),
  ]
  return collect(trace.length, (i) => image(trace[i], effects(i)))
}

function expectPhases(proposal: VisitProposal, lead: number, tail: number) {
  expect(proposal.warning).toBeNull()
  const [first, early, pause, late, final] = proposal.indices
  expect(first).toBeGreaterThanOrEqual(0)
  expect(first).toBeLessThan(lead)
  expect(early).toBeGreaterThanOrEqual(lead)
  expect(early).toBeLessThan(lead + 11)
  expect(pause).toBeGreaterThanOrEqual(lead + 11)
  expect(pause).toBeLessThan(lead + 19)
  expect(late).toBeGreaterThanOrEqual(lead + 24)
  expect(late).toBeLessThan(lead + 33)
  expect(final).toBe(lead + 38 + tail)
}

describe('fixed-camera review moments', () => {
  it('follows the movement when its timing, direction and framing change', () => {
    expectPhases(
      sequence(9, 9, () => ({ width: 320, height: 180 })),
      9,
      9,
    )
    expectPhases(
      sequence(41, 4, () => ({ mirror: true, width: 96, height: 160 })),
      41,
      4,
    )
    expectPhases(
      sequence(4, 41, () => ({})),
      4,
      41,
    )
  })

  it('tolerates a small moving distraction, an early flash and global exposure shifts', () => {
    const result = sequence(15, 10, (i) => ({
      dot: (i * 6) % 160,
      obstruction: i === 4,
      light: (i % 5) * 5,
    }))
    expectPhases(result, 15, 10)
    expect(result.indices).not.toContain(4)
  })

  it('avoids an isolated obstruction or camera bump on a proposed image', () => {
    const clean = sequence(9, 9, () => ({}))
    for (const index of clean.indices.slice(1, 4)) {
      for (const glitch of [{ obstruction: true }, { pan: 4 }]) {
        const result = sequence(9, 9, (i) => (i === index ? glitch : {}))
        expectPhases(result, 9, 9)
        expect(result.indices).not.toContain(index)
      }
    }
  })

  it('covers the return motion when there is only one long pause', () => {
    const trace = [
      ...Array(8).fill(0),
      ...Array.from({ length: 12 }, (_, i) => 3 * (i + 1)),
      ...Array(15).fill(36),
      ...Array.from({ length: 24 }, (_, i) => 36 - Math.round(1.5 * (i + 1))),
      ...Array(7).fill(0),
    ]
    const { indices, warning } = collect(trace.length, (i) => image(trace[i]))
    expect(warning).toBeNull()
    expect(trace[indices[2]]).toBe(36)
    expect(indices[3]).toBeGreaterThan(34)
    expect(indices[3]).toBeLessThan(58)
  })

  it('uses elapsed time on a still sequence with irregular presentation times', () => {
    const picker = new VisitMoments()
    for (const time of [0, 0.04, 0.08, 0.16, 0.3, 0.45, 0.5, 0.55, 0.6]) picker.observe(image(0), time)
    expect(picker.finish()).toEqual({ indices: [0, 3, 4, 5, 8], warning: 'low-motion' })
    expect(() => picker.observe(image(0), 0.7)).toThrow()
  })

  it('does not treat exposure changes or a brief pop as sustained motion', () => {
    const result = collect(25, (i) => image(0, { light: (i % 5) * 5, obstruction: i === 7 }))
    expect(result).toEqual({ indices: [0, 6, 12, 18, 24], warning: 'low-motion' })
  })

  it('falls back when the textured background keeps shaking', () => {
    for (const [width, height] of [
      [160, 96],
      [320, 180],
      [96, 160],
    ]) {
      const result = collect(25, (i) => image(i, { width, height, pan: i % 2 }))
      expect(result).toEqual({ indices: [0, 6, 12, 18, 24], warning: 'unstable' })
    }
  })

  it('keeps indices distinct and in range even on extremely short clips', () => {
    for (let n = 0; n <= 12; n++) {
      const { indices, warning } = collect(n, (i) => image(i * 3))
      if (n < 7) expect(warning).toBe('too-short')
      expect(indices).toHaveLength(Math.min(n, 5))
      expect(indices).toEqual([...new Set(indices)].sort((a, b) => a - b))
      expect(indices.every((i) => Number.isInteger(i) && i >= 0 && i < n)).toBe(true)
    }
  })

  it('rejects inconsistent dimensions, broken RGBA buffers and unverified order', () => {
    const picker = new VisitMoments()
    picker.observe(image(0), 0.1)
    for (const seconds of [0, 0.1, NaN, Infinity])
      expect(() => picker.observe(image(0), seconds)).toThrow()
    expect(() => picker.observe(image(0, { width: 96 }), 0.2)).toThrow()
    expect(() => picker.observe({ ...image(0), data: new Uint8ClampedArray(3) }, 0.2)).toThrow()
    picker.observe(image(0), 0.2)
    expect(picker.finish().indices).toEqual([0, 1])
  })
})
