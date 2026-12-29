import { describe, it, expect } from 'vitest'
import { inspectMotion, lineCue, relativePaths, responseBand } from './motionDetail'
import {
  edgeTrace,
  edgePictures,
  passages,
  previewGray,
  type Gray,
  type ShelfSide,
  type Trace,
} from './edgeMotion'
import { limitsForEdge, readShelfPreviews, suggestViews } from './shelfScan'

function sweep(n = 64) {
  return Array.from({ length: n }, (_, i) => {
    const a = new Uint8Array(160 * 118).fill(55)
    const y = Math.round(94 - 4 * Math.max(0, Math.min(15, i - 9, 50 - i)))
    for (let j = 0; j < 10; j++)
      for (let k = 65; k < 78; k++) a[160 * (j + y) + k] = ((j * 137 + k * 33) % 150) + 100
    return { data: a, width: 160, height: 118 }
  })
}

const samples = sweep()
const clock = samples.map((_, i) => i / 12)
const top = { side: 'top', position: 0.46 } as const
const trace = edgeTrace(samples, top)

function rotate({ data, width, height }: Gray, side: ShelfSide): Gray {
  const out = new Uint8Array(data.length)
  for (let i = 0; i < data.length; i++) {
    const y = Math.floor(i / width),
      x = i % width
    const j = {
      top: i,
      left: x * height + y,
      right: x * height + (height - 1 - y),
      bottom: (height - 1 - y) * width + x,
    }
    out[j[side]] = data[i]
  }
  return side === 'top' || side === 'bottom'
    ? { width, height, data: out }
    : { width: height, height: width, data: out }
}

describe('movement near a fixed shelf line', () => {
  it('selects five ordered pictures around a synthetic moving patch', () => {
    expect(passages(trace, clock)).toMatchObject([{ inbound: 18, outbound: 39 }])
    expect(suggestViews({ previews: samples, clock }, top)).toEqual([
      { picked: [6, 18, 28, 39, 51], clipped: false },
    ])
    const idle = Array.from({ length: clock.length }, () => samples[6])
    expect(suggestViews({ previews: idle, clock }, top)).toEqual([])
  })
  it.each(['top', 'bottom', 'left', 'right'] as const)(
    'has the same timing for a shelf on the %s',
    (side) => {
      const moved = samples.map((x) => rotate(x, side))
      const edge = { side, position: side === 'top' || side === 'left' ? 0.46 : 0.54 }
      expect(edgeTrace(moved, edge)).toEqual(trace)
      const seq = { clock, previews: moved }
      const motion = inspectMotion(seq, edge)
      expect(motion.suggestions).toEqual(suggestViews(seq, edge))
      expect(motion.strongest).toBe(0)
      expect(lineCue(motion.trace[18], 160, true)?.toward).toBe(true)
      expect(lineCue(motion.trace[39], 160, false)?.toward).toBe(false)
      const { width, height } = moved[0]
      const range = limitsForEdge(width, height, side)!
      for (const pct of range)
        expect(() => edgeTrace(moved.slice(0, 3), { side, position: pct / 100 })).not.toThrow()
    },
  )
  it('exchanges motion directions exactly when the recording runs backwards', () => {
    const reversed = edgeTrace(samples.toReversed(), top)
    // A difference is indexed by the later of its two images. Skip partial windows at the ends.
    for (let i = 2; i < samples.length - 1; i++) {
      expect(trace[i].inward).toBe(reversed[samples.length - i].outward)
      expect(trace[i].outward).toBe(reversed[samples.length - i].inward)
    }
  })
  it('uses full 2x2 blocks and ignores an unmatched terminal row or column', () => {
    const data = Uint8ClampedArray.from({ length: 3 * 3 * 4 }, (_, i) => (i % 4 === 1 ? 255 : 0))
    expect(previewGray({ width: 3, height: 3, data }).data).toEqual(new Uint8Array([128]))
    expect(() => previewGray({ width: 3, height: 4, data })).toThrow()
  })
  it('rejects bad dimensions and invalid shelf positions', () => {
    expect(limitsForEdge(159, 59, 'top')).toBeNull()
    expect(() => edgeTrace(samples, { ...top, position: 0.01 })).toThrow()
    expect(() => edgeTrace([samples[0], { ...samples[1], data: new Uint8Array(0) }], top)).toThrow()
  })
})

function fake(...peaks: [number, number, number?][]) {
  const t: Trace[] = clock.map(() => ({ inward: 0, outward: 0, inColumn: 0, outColumn: 0 }))
  for (const [i, k, x = 0.25] of peaks) {
    t[i] = k > 0 ? { ...t[i], inward: k, inColumn: x } : { ...t[i], outward: -k, outColumn: x }
  }
  return passages(t, clock).map((r) => [r.inbound, r.outbound])
}

it('suppresses close peaks, retains ties in order and does not reuse an exit', () => {
  expect(fake([4, 0.005], [6, 0.005], [13, -0.005], [28, -0.005])).toEqual([[4, 13]])
  expect(fake([8, 0.07], [13, -0.06], [24, -0.09])).toEqual([[8, 24]])
  expect(fake([8, 0.01], [17, 0.09], [30, -0.008])).toEqual([[17, 30]])
  expect(fake([10, 0.08], [27, 0.04], [35, -0.007])).toEqual([[27, 35]])
  expect(fake([11, 0.07], [27, -0.04, 0.7], [42, -0.04, 0.5])).toEqual([[11, 42]])
  expect(fake([8, -0.2], [22, 0.2], [37, -0.1, 0.85])).toEqual([])
  expect(fake([3, 0.2], [14, -0.2])).toEqual([])
})

it('keeps near-edge clips in range without silently accepting bad clocks', () => {
  expect(edgePictures({ inbound: 4, outbound: 59 }, clock)).toEqual({
    picked: [0, 4, 31, 59, 63],
    clipped: true,
  })
  expect(() => edgePictures({ inbound: 7, outbound: 8 }, clock)).toThrow()
  expect(() => passages(trace, clock.toReversed())).toThrow()
  expect(() => passages(trace, [0])).toThrow()
  expect(() => edgePictures({ inbound: 4, outbound: 30 }, clock.with(7, Number.NaN))).toThrow()
})

it('rejects missing or discontinuous preview lists before reading a bitmap', async () => {
  const signal = new AbortController().signal
  await expect(readShelfPreviews([], signal)).rejects.toThrow()
  const row = clock.map((actualSeconds) => ({ actualSeconds, png: new Blob() }))
  await expect(readShelfPreviews(row.with(8, row[7]), signal)).rejects.toThrow('continuous')
})
describe('motion review', () => {
  it('keeps the highlighted patch on the shelf line, including the outermost bins', () => {
    for (let span = 60; span <= 160; span++) {
      const a = responseBand(span, 0)!
      const b = responseBand(span, 1)!
      expect((a.offset * span) / 100).toBeCloseTo(8)
      expect((b.size * span) / 100).toBeCloseTo(30)
      expect(b.offset + b.size).toBeLessThan(100)
    }
    expect(responseBand(160, 1.1)).toBeNull()
    expect(responseBand(55, 0.2)).toBeNull()
    expect(lineCue(trace[0], 160)).toBeNull()
  })
  it('does not name a strongest pair where no movement qualified', () => {
    const quiet = inspectMotion({ previews: samples.map(() => samples[0]), clock }, top)
    expect(quiet.strongest).toBe(-1)
    expect(quiet.suggestions).toEqual([])
    for (const value of relativePaths(quiet.trace)) expect(value).not.toMatch(/NaN|Infinity/)
  })
  it('retains the original time order for equal strength', () => {
    const repeated = samples.concat(samples)
    const result = inspectMotion({ previews: repeated, clock: repeated.map((_, i) => i / 12) }, top)
    expect(result.strongest).toBe(0)
    expect(result.suggestions.map((row) => row.picked[1])).toEqual([18, 82])
  })
})
