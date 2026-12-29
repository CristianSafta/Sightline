import { describe, expect, it } from 'vitest'
import { ProductTracker, selectProductFrames, type ProductObservation } from './productTrack'

const width = 160,
  height = 96
const left = 55,
  top = 42,
  w = 12,
  h = 10
const patch = { x: left / width, y: top / height, width: w / width, height: h / height }

// A tiny two-ink print, with controllable location, lighting and occlusion.
function picture(
  prints: [number, number][] = [[0, 0]],
  { rgba = false, light = 0, visibleRows = h, alternate = false } = {},
) {
  const channels = rgba ? 4 : 3
  const data = rgba ? new Uint8ClampedArray(width * height * 4) : new Uint8Array(width * height * 3)
  data.fill(103)
  for (const [dx, dy] of prints) {
    for (let y = 0; y < visibleRows; y++) {
      for (let x = 0; x < w; x++) {
        const paper = (x * 13 + y * y + 11 * y * x) % 23 < 9
        const ink = alternate ? [23, 184, 65] : [193, 24, 60]
        const rgb = paper ? [233, 226, 215] : ink
        const i = ((top + dy + y) * width + left + dx + x) * channels
        for (let c = 0; c < 3; c++) data[i + c] = rgb[c] + light
        if (rgba) data[i + 3] = 255
      }
    }
  }
  return { data, width, height }
}

function missing(status: 'missing' | 'ambiguous' | 'untextured'): ProductObservation {
  return { status, x: null, y: null, dx: null, dy: null, confidence: 0 }
}

describe('product print measurements', () => {
  it('uses the original RGB print after the input buffer is reused, in either pixel format', () => {
    const tracker = new ProductTracker(patch)
    const initial = picture()
    const start = tracker.observe(initial)
    expect(start).toMatchObject({
      status: 'observed',
      x: (left + w / 2) / width,
      y: (top + h / 2) / height,
      dx: 0,
      dy: 0,
    })
    expect(start.confidence).toBeCloseTo(1)
    initial.data.fill(0)
    const moved = tracker.observe(picture([[-7, 5]], { rgba: true, light: 10 }))
    expect(moved).toMatchObject({
      status: 'observed',
      x: (left + w / 2 - 7) / width,
      y: (top + h / 2 + 5) / height,
      dx: -7 / width,
      dy: 5 / height,
    })
    expect(moved.confidence).toBeGreaterThan(0.9)
    expect(moved.confidence).toBeLessThan(start.confidence)
    expect(tracker.observe(picture())).toEqual(start)
  })

  it('bounds each step around the last observed location and can follow a longer return', () => {
    const tracker = new ProductTracker(patch)
    for (const dx of [0, 15, 30, 45, 30, 15, 0])
      expect(tracker.observe(picture([[dx, 0]]))).toMatchObject({ status: 'observed', dx: dx / width })
    for (let i = 0; i < 5; i++) expect(tracker.observe(picture([[55, 0]]))).toEqual(missing('missing'))
    expect(tracker.observe(picture([[1, 0]]))).toMatchObject({ status: 'observed', dx: 1 / width })
  })

  it('keeps the same centre as a larger print changes size near the image boundary', () => {
    const tracker = new ProductTracker({ x: 0, y: 0, width: 20 / width, height: 20 / height })
    function scaled(side: number, center: number) {
      const frame = picture([])
      for (let y = 0; y < side; y++) {
        for (let x = 0; x < side; x++) {
          const a = Math.floor((16 * (x + 0.5)) / side)
          const b = Math.floor((16 * (y + 0.5)) / side)
          const shade = (a * 13 + b * b + 11 * b * a) % 23 < 9 ? 220 : 36
          const start = center - side / 2
          const i = ((start + y) * width + start + x) * 3
          frame.data.fill(shade, i, i + 3)
        }
      }
      return frame
    }
    for (const [side, center] of [
      [20, 10],
      [22, 15],
      [18, 15],
      [20, 10],
    ]) {
      const measured = tracker.observe(scaled(side, center))
      expect(measured).toMatchObject({ status: 'observed', x: center / width, y: center / height })
      expect(measured.confidence).toBeCloseTo(1)
    }
  })

  it('leaves gaps for hidden, mostly covered and differently coloured prints', () => {
    const tracker = new ProductTracker(patch)
    const initial = tracker.observe(picture())
    expect(tracker.observe(picture([]))).toEqual(missing('missing'))
    expect(tracker.observe(picture([[4, 0]], { visibleRows: 3 }))).toEqual(missing('missing'))
    expect(tracker.observe(picture([[4, 0]], { alternate: true }))).toEqual(missing('missing'))
    expect(tracker.observe(picture())).toEqual(initial)
  })

  it('withholds on two nearby matches, even if one is exactly at the last location', () => {
    const repeat = picture([
      [0, 0],
      [15, 2],
    ])
    const tracker = new ProductTracker(patch)
    const initial = tracker.observe(picture())
    expect(tracker.observe(repeat)).toEqual(missing('ambiguous'))
    expect(tracker.observe(picture())).toEqual(initial)

    // An unresolved first selection cannot be silently initialized from a later frame.
    const duplicate = new ProductTracker(patch)
    expect(duplicate.observe(repeat)).toEqual(missing('ambiguous'))
    expect(duplicate.observe(picture())).toEqual(missing('ambiguous'))
  })

  it('rejects a flat solid colour even if its channels have very different values', () => {
    const tracker = new ProductTracker(patch)
    const flat = picture([])
    for (let i = 0; i < flat.data.length; i += 3) flat.data[i] = 255
    expect(tracker.observe(flat)).toEqual(missing('untextured'))
    expect(tracker.observe(picture())).toEqual(missing('untextured'))
  })

  it('rejects invalid selections and mismatched, truncated or oversized frames', () => {
    for (const x of [-1, NaN, 1]) expect(() => new ProductTracker({ ...patch, x })).toThrow()
    expect(() => new ProductTracker({ ...patch, height: 0.01 }).observe(picture())).toThrow(/8/)
    const tracker = new ProductTracker(patch)
    tracker.observe(picture())
    expect(() => tracker.observe({ ...picture(), width: height, height: width })).toThrow(/size/)
    expect(() => tracker.observe({ ...picture(), data: new Uint8Array(7) })).toThrow(/RGB/)
    expect(() =>
      tracker.observe({ width: 481, height, data: new Uint8Array(481 * height * 3) }),
    ).toThrow()
  })
})

describe('five views from the sampled frames', () => {
  const observed = (d: number): ProductObservation => ({
    status: 'observed',
    x: 0.5 + d,
    y: 0.5,
    dx: d,
    dy: 0,
    confidence: 1,
  })

  it('retains an off-grid excursion and shows the largest gap without assigning it a position', () => {
    const samples = Array.from({ length: 33 }, () => observed(0))
    samples[5] = observed(-0.12)
    samples[6] = observed(-0.11)
    samples[11] = missing('ambiguous')
    samples.fill(missing('missing'), 20, 25)
    const selected = selectProductFrames(samples)
    expect(selected).toEqual(expect.arrayContaining([0, 5, 22, 32]))
    expect(selected).toEqual([...new Set(selected)].sort((a, b) => a - b))
    expect(selected).toHaveLength(5)
    expect(samples[22]).toEqual(missing('missing'))
  })

  it('selects distinct source indices for still, all-gap and minimum-length inputs', () => {
    for (const sample of [observed(0), missing('missing')]) {
      expect(selectProductFrames(Array(9).fill(sample))).toEqual([0, 2, 4, 6, 8])
      expect(selectProductFrames(Array(5).fill(sample))).toEqual([0, 1, 2, 3, 4])
      expect(() => selectProductFrames(Array(4).fill(sample))).toThrow()
    }
  })

  it('spreads views along a steady motion when its maximum is already at the endpoint', () => {
    const samples = Array.from({ length: 33 }, (_, i) => observed(i / 128))
    expect(selectProductFrames(samples)).toEqual([0, 8, 16, 24, 32])
  })
})
