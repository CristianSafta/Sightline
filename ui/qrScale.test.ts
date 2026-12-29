import { describe, it, expect } from 'vitest'
import { cardScale } from './qrScale'
import { type MarkResult, diagonalCentre, marks } from './markerGeometry'
import { project } from './utils'
import type { Point } from './api'

const width = 1.44,
  height = 0.76,
  ink = 126,
  measured = { width, height }
const centres: Point[] = [
  [0.19, 0.1],
  [0.85, 0.175],
  [0.76, 0.89],
  [0.24, 0.68],
]
const positions: Point[] = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
]
function exact(rotation: number, sizes = [ink, ink, ink, ink]): MarkResult {
  const quads = positions.map(([u, v], i) =>
    positions.map(([a, b]) => {
      const angle = rotation * (i + 1)
      const x = ((a - 0.5) * sizes[i]) / 1000,
        y = ((b - 0.5) * sizes[i]) / 1000
      return project(
        centres,
        u + (x * Math.cos(angle) - y * Math.sin(angle)) / width,
        v + (x * Math.sin(angle) + y * Math.cos(angle)) / height,
      )
    }),
  )
  return {
    corners: quads.map((q) => diagonalCentre(q)!),
    quads,
    reason: null,
    duplicates: [],
    found: [...marks],
  }
}
describe('QR fields as physical scale checks', () => {
  for (const angle of [0, 0.09, Math.PI / 4, Math.PI / 2, Math.PI * 1.6]) {
    it('separates axis scaling under perspective and card rotation ' + angle, () => {
      const scan = exact(angle)
      expect(scan.quads[0]!.some(([x]) => x < centres[0][0])).toBe(true)
      for (const [wx, hy] of [
        [1, 1],
        [1.05, 1.05],
        [0.95, 0.95],
        [1.05, 1],
        [1, 1.05],
        [1.25, 0.88],
      ]) {
        const result = cardScale(scan, { width: width * wx, height: height * hy }, ink)!
        expect(result.widthError).toBeCloseTo(100 * (wx - 1), 8)
        expect(result.heightError).toBeCloseTo(100 * (hy - 1), 8)
        for (const c of result.cards) {
          expect(c.alongWidth).toBeCloseTo(ink * wx, 8)
          expect(c.alongHeight).toBeCloseTo(ink * hy, 8)
          if (wx === hy) for (const n of c.edges) expect(n).toBeCloseTo(ink * wx, 8)
        }
      }
    })
  }
  it('keeps an isolated print error visible even when the median agrees', () => {
    const scan = exact(0.36, [ink * 0.9, ink, ink, ink])
    const result = cardScale(scan, measured, ink)!
    expect(result.median).toBeCloseTo(ink, 8)
    expect(result.cards[0].median).toBeCloseTo(113.4, 8)
    expect(result.worst).toBeCloseTo(10, 8)
    expect(result.min).toBeCloseTo(113.4, 8)
    expect(result.max).toBeCloseTo(126, 8)
  })
  it('shows how a print error can mask a shelf-size error', () => {
    const small = exact(0.1, Array(4).fill(119.7))
    expect(cardScale(small, measured, ink)!.widthError).toBeCloseTo(-5, 8)
    expect(cardScale(small, measured, 119.7)!.heightError).toBeCloseTo(0, 8)
    // A large shelf and a small unmeasured print can mask one another.
    expect(
      cardScale(small, { width: width * 1.05, height: height * 1.05 }, ink)!.widthError,
    ).toBeCloseTo(-0.25, 8)
  })
  it('preserves cyclic reordering and reversal, rejects stale centres and inconsistent cards', () => {
    const scan = exact(0.25)
    const card = scan.quads[0]!
    card.push(card.shift()!)
    scan.quads[1]!.reverse()
    expect(cardScale(scan, measured, ink)!.median).toBeCloseTo(ink, 8)
    scan.corners![0][0] += 0.001
    expect(cardScale(scan, measured, ink)).toBeNull()
    const other = exact(0)
    other.quads.reverse()
    expect(cardScale(other, measured, ink)).toBeNull()
  })
  it('reports an inconsistent edge on a skewed print', () => {
    const sample = exact(0)
    sample.quads[1]![2][0] += 0.012
    sample.corners![1] = diagonalCentre(sample.quads[1]!)!
    const result = cardScale(sample, measured, ink)!
    expect(result.cards[1].worst).toBeGreaterThan(5)
    expect(result.worst).toBe(result.cards[1].worst)
  })
  it('declines unavailable, duplicated, missing, cropped and malformed detections', () => {
    const q = exact(0)
    for (const altered of [
      { ...q, reason: 'duplicate' as const },
      { ...q, corners: null },
      { ...q, found: ['TL', 'TR', 'TR', 'BL'] },
      { ...q, duplicates: ['BR'] },
      { ...q, quads: [null, ...q.quads.slice(1)] },
      { ...q, quads: q.quads.slice(1) },
      { ...q, quads: [q.quads[0]!.slice(1), ...q.quads.slice(1)] },
    ])
      expect(cardScale(altered, measured, ink)).toBeNull()
    for (const bad of [Infinity, NaN, 0, -1]) {
      expect(cardScale(q, measured, bad)).toBeNull()
      expect(cardScale(q, { width: bad, height }, ink)).toBeNull()
      expect(cardScale(q, { height: bad, width }, ink)).toBeNull()
    }
    const invalid = exact(0.4)
    invalid.quads[3]![0][1] = 1.01
    expect(cardScale(invalid, measured, ink)).toBeNull()
    const invalid2 = exact(0.4)
    invalid2.quads[3]![0][1] = NaN
    expect(cardScale(invalid2, measured, ink)).toBeNull()
    const singular = exact(0.1)
    singular.corners![0] = singular.corners![1]
    expect(cardScale(singular, measured, ink)).toBeNull()
    const bow = exact(0.2)
    const [a, b, c, d] = bow.quads[3]!
    bow.quads[3] = [a, b, d, c]
    expect(cardScale(bow, measured, ink)).toBeNull()
  })
})
