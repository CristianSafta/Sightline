import { describe, it, expect } from 'vitest'
import {
  cropFor,
  draw,
  fit,
  gapText,
  marker,
  normalPatch,
  nudge,
  peek,
  picks,
  preset,
  rendered,
  shift,
} from './trackView'
import { identicalPNG, reviewScale, TRACK_VIDEO_LIMITS, type TrackSession } from './trackVideo'
import type { ProductObservation } from './productTrack'

const size = { width: 320, height: 180 }
const detail = preset(size, true)
const missing: ProductObservation = {
  status: 'missing',
  x: null,
  y: null,
  dx: null,
  dy: null,
  confidence: 0,
}
function match(dx: number, dy: number): ProductObservation {
  return {
    status: 'observed',
    dx: dx / 320,
    dy: dy / 180,
    x: (196 + dx) / 320,
    y: (59.5 + dy) / 180,
    confidence: 0.89,
  }
}
const samples = [
  match(0, 0),
  match(0, -8),
  missing,
  match(-24, 35),
  missing,
  match(9, 0),
  match(0, 41),
].map((observation, i) => ({
  observation,
  requestedSeconds: i * 0.1,
  actualSeconds: i * 0.1,
  png: new Blob(['private']),
}))
const clip: TrackSession = {
  ...size,
  samples,
  durationSeconds: 0.65,
  selected: [0, 2, 3, 4, 6],
  renderScale: 4,
}

describe('Fixed product detail and crop', () => {
  it('fits the rendered detail and arbitrary aspect ratios, including an 8-pixel edge', () => {
    expect(detail).toEqual({ x: 190, y: 54, w: 12, h: 11 })
    expect(normalPatch(size, detail)).toEqual({
      x: 190 / 320,
      y: 54 / 180,
      width: 12 / 320,
      height: 11 / 180,
    })
    expect(preset({ width: 8, height: 320 }, false)).toEqual({ x: 0, y: 156, w: 8, h: 8 })
    expect(fit(size, { x: NaN, y: 234, w: 1000, h: -99 })).toEqual({ x: 0, y: 172, w: 320, h: 8 })
    expect(draw(size, detail, { x: 60, y: 98 }, { x: 60, y: 98 })).toEqual({
      x: 54,
      y: 93,
      w: 12,
      h: 11,
    })
    expect(draw(size, detail, { x: 301, y: 172 }, { x: 5, y: 17 })).toEqual({
      x: 5,
      y: 17,
      w: 296,
      h: 155,
    })
  })
  it('clamps drag edges and keyboard nudges in both dimensions', () => {
    for (const { width, height } of [size, { width: 180, height: 320 }, { width: 8, height: 8 }]) {
      let b = preset({ width, height }, false)
      for (let i = 0; i < 80; i++) {
        b = draw({ width, height }, b, { x: i * 4, y: height - i * 2 }, { x: i * 5, y: height - i * 3 })
        for (const resize of [true, false])
          for (const k of ['ArrowLeft', 'ArrowRight', 'ArrowDown', 'ArrowUp']) {
            b = nudge({ width, height }, b, k, resize)
            expect(
              b.x >= 0 && b.y >= 0 && b.w >= 8 && b.h >= 8 && b.x + b.w <= width && b.y + b.h <= height,
            ).toBe(true)
          }
      }
    }
    expect(nudge(size, detail, 'ArrowRight', true)).toEqual({ ...detail, w: 13 })
    expect(nudge(size, detail, 'ArrowUp', false)).toEqual({ ...detail, y: 53 })
  })
  it('keeps both endpoints and shows a gap without inventing an interpolated marker', () => {
    expect(marker(size, detail, missing)).toBeNull()
    expect(shift(size, missing)).toBeNull()
    expect(gapText(missing.status)).toContain('No close')
    expect(shift(size, samples[3].observation)).toEqual({ x: -24, y: 35 })
    expect(peek(clip)).toMatchObject({
      peak: 6,
      firstGap: 2,
      missing: 2,
      counts: { observed: 5, missing: 2 },
    })
    expect(picks(clip, 'motion')).toEqual(clip.selected)
    expect(picks(clip, 'even')).toEqual([0, 2, 3, 5, 6])
  })
  it('highlights a selected endpoint when an earlier shift ties it', () => {
    const tied = {
      ...clip,
      samples: samples.map((s, i) => (i === 0 ? s : { ...s, observation: match(22, 0) })),
    }
    expect(peek(tied).peak).toBe(6)
  })
  it('uses the complete observed span in both five-picture sets', () => {
    const area = cropFor(clip, detail, 0)
    expect(area).toEqual({ x: 166, y: 46, w: 45, h: 60 })
    expect(rendered(clip, area)).toEqual({ x: 664, y: 184, w: 180, h: 240 })
    expect(cropFor(clip, detail, 320)).toEqual({ x: 0, y: 0, w: 320, h: 180 })
    for (let p = 0; p <= 320; p += 4) {
      const { x, y, w, h } = cropFor(clip, detail, p)
      expect(x >= 0 && y >= 0 && x + w <= 320 && y + h <= 180).toBe(true)
      for (const { observation } of samples) {
        const b = marker(size, detail, observation)
        if (b) expect(x <= b.x && y <= b.y && x + w >= b.x + b.w && y + h >= b.y + b.h).toBe(true)
      }
    }
  })
  it('does not upscale small sources or reserve more memory than available', async () => {
    expect(reviewScale(320, 180, 4, 8, 3400000)).toBe(4)
    expect(reviewScale(320, 180, 2, 8, 1)).toBe(2)
    expect(reviewScale(320, 180, 1, 8, 1)).toBe(1)
    expect(reviewScale(320, 320, 4, 8, TRACK_VIDEO_LIMITS.maxPngBytes - 2048)).toBe(1)
    expect(await identicalPNG(new Blob(['AB']), new Blob(['A', 'B']))).toBe(true)
    expect(await identicalPNG(new Blob(['AB']), new Blob(['BA']))).toBe(false)
    expect(await identicalPNG(new Blob(['AB']), new Blob(['A']))).toBe(false)
  })
})
