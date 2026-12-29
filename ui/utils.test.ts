import { describe, expect, it } from 'vitest'
import { clock, contiguous, grid, project, studyPermutation, validQuad, zones } from './utils'
import type { Layout, Point, Run, Study } from './api'

describe('time ranges', () => {
  it('separates changes in evidence, reference and prediction', () => {
    const study = {
      windows: [
        [0, 500],
        [500, 1000],
        [1000, 1500],
        [1500, 2000],
        [2000, 2450],
      ],
    } as Study
    const run = {
      result: {
        observations: ['A2', 'A2', 'A2', 'A2', 'off'].map((zone, i) => ({
          zone,
          reason: i < 3 ? 'head' : 'eye',
        })),
      },
    } as Run
    const reference = ['unknown', 'A2', 'A2', 'A2', 'A2']
    expect(contiguous(study, run, 0, reference)).toEqual([0, 500])
    expect(contiguous(study, run, 2, reference)).toEqual([500, 1500])
    expect(contiguous(study, run, 3, reference)).toEqual([1500, 2000])
    expect(contiguous(study, run, 4, reference)).toEqual([2000, 2450])
    expect(contiguous(study, run, 2, Array(5).fill(null))).toEqual([0, 1500])
  })
})

describe('interactive calibration', () => {
  const corners: Point[] = [
    [0.3, 0.15],
    [0.94, 0.1],
    [0.91, 0.85],
    [0.32, 0.73],
  ]
  const layout: Layout = { corners, head: [0.1, 0.2, 0.3, 0.4], rows: 2, cols: 3, names: {} }
  it('follows each uniquely named product during a controlled shelf swap', () => {
    const a = { ...layout, rows: 1, names: { A1: 'Apple', A2: 'Orange', A3: 'Coconut' } }
    const b = { ...layout, rows: 1, names: { A1: 'Orange', A2: 'Coconut', A3: 'Apple' } }
    expect(studyPermutation(a, b)).toEqual([
      { name: 'Apple', before: 'A1', after: 'A3' },
      { name: 'Orange', before: 'A2', after: 'A1' },
      { name: 'Coconut', before: 'A3', after: 'A2' },
    ])
    for (const names of [
      { ...b.names, A3: 'Orange' },
      { ...b.names, A2: 'Coffee' },
      { ...b.names, A1: '' },
      {},
    ]) {
      expect(studyPermutation(a, { ...b, names })).toBeNull()
      expect(studyPermutation({ ...b, names }, a)).toBeNull()
    }
    expect(studyPermutation(a, layout)).toBeNull()
  })
  it('stitches adjacent projected cells without gaps', () => {
    const g = grid(layout)
    expect(Object.keys(g)).toEqual(['A1', 'A2', 'A3', 'B1', 'B2', 'B3'])
    expect(g.A2[1]).toEqual(g.A3[0])
    expect(g.A3[3]).toEqual(g.B2[1])
    expect(g.B1[2]).toEqual(g.B2[3])
    expect(g.B3[2][0]).toBeCloseTo(layout.corners[2][0], 8)
    expect(g.B3[2][1]).toBeCloseTo(layout.corners[2][1], 8)
    expect(project(corners, 0, 0)).toEqual(corners[0])
    expect(zones(4, 4)).toHaveLength(16)
  })
  it('rejects crossing corners and regions too small to calibrate', () => {
    expect(validQuad(corners)).toBe(true)
    expect(validQuad([corners[0], corners[2], corners[1], corners[3]])).toBe(false)
    expect(
      validQuad([
        [0, 0],
        [0.05, 0],
        [0.05, 0.05],
        [0, 0.05],
      ]),
    ).toBe(false)
  })
})
describe('clock', () => {
  it('formats fractional times and rollovers', () => {
    expect(clock(5900)).toBe('00:05.9')
    expect(clock(2625, 2)).toBe('00:02.63')
    expect(clock(59999)).toBe('01:00.0')
  })
})
