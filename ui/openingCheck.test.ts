import { describe, it, expect } from 'vitest'
import { eyeReading, openingGrid } from './openingCheck'

describe('separate first-look check', () => {
  const pins = { A: { x: 0.105, y: 0.38 }, B: { x: 0.1, y: 0.944 } }
  it('keeps the proposed grid inside the picture and away from the head', () => {
    const layout = openingGrid(pins, [0.74, 0.05, 0.99, 0.47], 1280, 858)!
    const [tl, tr, br] = layout.corners
    expect(tl[0]).toBe(0)
    expect(tr[0]).toBeLessThan(0.74)
    expect(br[1]).toBe(1)
    expect((tl[1] + br[1]) / 2).toBeGreaterThan(pins.A.y)
    expect((tl[1] + br[1]) / 2).toBeLessThan(pins.B.y)
    expect(layout.names).toEqual({})
  })
  it('rejects overlapping, laterally separated and inverted shelf candidates', () => {
    expect(openingGrid(pins, [0.01, 0.1, 0.2, 0.6], 1280, 858)).toBeUndefined()
    expect(
      openingGrid({ ...pins, A: { x: 0.7, y: 0.38 } }, [0.8, 0.1, 1, 0.5], 1280, 858),
    ).toBeUndefined()
    expect(openingGrid({ A: pins.B, B: pins.A }, [0.8, 0.1, 1, 0.5], 1280, 858)).toBeUndefined()
  })
  it('requires explicit eye support even if Photos chose a row by head direction alone', () => {
    const reading = (zone: string, reason = 'Visible eye and head direction suggest this zone.') =>
      eyeReading({ zone, reason, cost_usd: 0.02 }).look
    expect(reading('A1')).toBe('A')
    expect(reading('B1')).toBe('B')
    expect(reading('A1', 'Head direction alone suggests this zone.')).toBe('U')
    expect(reading('B1', 'Other')).toBe('U')
    expect(reading('unknown')).toBe('U')
    expect(reading('off')).toBe('U')
  })
})
