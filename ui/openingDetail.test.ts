import { describe, expect, it } from 'vitest'
import { detailRegion, openingDetail } from './openingDetail'

describe('opening frame detail', () => {
  it('keeps a magnified strip below the head on the same side', () => {
    for (const left of [0.05, 0.75]) {
      const rect = detailRegion(1280, 858, [left, 0.05, left + 0.2, 0.45])!
      expect(rect.x).toBe(Math.round(left * 1280))
      expect(rect.y).toBeGreaterThan(0.05 * 858)
      expect(rect.y + rect.band).toBeLessThan(0.45 * 858)
      expect(rect.dy - 4).toBeGreaterThan(0.45 * 858)
      expect(rect.dw).toBeGreaterThan(rect.w)
      expect(rect.dx).toBe(left < 0.5 ? 0 : 1280 - rect.dw)
      expect(rect.dy + rect.dh).toBe(858)
    }
  })
  it('skips tiny, central, oversized and low heads', () => {
    expect(detailRegion(1280, 720, [0.8, 0.2, 0.84, 0.23])).toBeUndefined()
    expect(detailRegion(1280, 720, [0.4, 0.1, 0.6, 0.4])).toBeUndefined()
    expect(detailRegion(1280, 720, [0.6, 0, 1, 0.45])).toBeUndefined()
    expect(detailRegion(1280, 720, [0.03, 0.61, 0.2, 0.92])).toBeUndefined()
  })
  it('does not turn cancellation into a fallback that could spend credits', async () => {
    const signal = AbortSignal.abort()
    await expect(openingDetail(new Blob(), signal)).rejects.toBe(signal.reason)
  })
})
