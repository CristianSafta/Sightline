import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import init from '../spatial/markers/sightline_marks.js'
import { diagonalCentre, validMarks, scanMarks } from './markerGeometry'
import { project } from './utils'
import type { Point } from './api'

describe('QR camera calibration', () => {
  const q: Point[] = [
    [0.17, 0.19],
    [0.83, 0.09],
    [0.95, 0.86],
    [0.13, 0.69],
  ]
  it('projects the centre instead of averaging four perspective corners', () => {
    const t = diagonalCentre(q)!
    const p = project(q, 0.5, 0.5)
    expect(t[0]).toBeCloseTo(p[0], 10)
    expect(t[1]).toBeCloseTo(p[1], 10)
    expect(diagonalCentre([q[0], q[2], q[1], q[3]])).toBeNull()
    expect(
      diagonalCentre([
        [0, 0],
        [0, 0],
        [1, 0],
        [1, 0],
      ]),
    ).toBeNull()
  })
  it('rejects incomplete, offscreen, tiny, reversed and inconsistent rectangles', () => {
    expect(validMarks(q)).toBe(true)
    expect(validMarks(q.slice(1))).toBe(false)
    expect(validMarks(q.slice().reverse())).toBe(false)
    expect(validMarks(q.map(([u, v]) => [u + 0.5, v]))).toBe(false)
    expect(validMarks(q.map(([u, v]) => [u / 100, v / 100]))).toBe(false)
    expect(
      validMarks([
        [0.25, 0.1],
        [0.5, 0.5],
        [0.8, 0.93],
        [0.21, 0.9],
      ]),
    ).toBe(false)
    expect(
      validMarks([
        [0, 0],
        [1, 0],
        [1, NaN],
        [0, 1],
      ]),
    ).toBe(false)
  })
  it('runs the actual scanner against a featureless frame and discards stale results', async () => {
    const binary = new Uint8Array(readFileSync('spatial/markers/sightline_marks_bg.wasm'))
    const api = await init({ module_or_path: binary })
    expect(() => scanMarks(api, new Uint8Array(10), 100, 100)).toThrow()
    const r = scanMarks(api, new Uint8Array(320 * 180).fill(143), 320, 180)
    expect(r.attempts).toBe(2)
    expect(r.reason).toBe('missing')
    expect(r.found).toEqual([])
    expect(r.corners).toBeNull()
  })
})
