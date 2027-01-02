import { describe, expect, it } from 'vitest'
import { project } from '../utils'
import { observations, projectShelf, tagged, type Shelf } from './shelf'
import type { Reading, Visit } from './data'

const layout: Shelf = {
  source: 'frame',
  corners: [
    [0.14, 0.15],
    [0.82, 0.26],
    [0.9, 0.8],
    [0.13, 0.9],
  ],
  rows: 2,
  cols: 2,
  camera: { width_m: 1, height_m: 0.5, focal_px: 1100 },
}
describe('fixed shelf projections', () => {
  it('round-trips a perspective view, with metric origin at the bottom left', () => {
    const locate = projectShelf(layout)
    for (const [u, v, cell] of [
      [0, 0, 'A1'],
      [0.8, 0.1, 'A2'],
      [0.05, 0.99, 'B1'],
      [0.5, 0.5, 'B2'],
      [1, 1, 'B2'],
    ] as const) {
      const [x, y] = project(layout.corners, u, v)
      const hit = locate({ ms: 10, x, y })
      expect(hit?.cell).toBe(cell)
      expect(hit?.point_m?.[0]).toBeCloseTo(u)
      expect(hit?.point_m?.[1]).toBeCloseTo((1 - v) * 0.5)
    }
    expect(locate({ ms: 10, x: 0, y: 0 })).toBeNull()
    expect(locate({ ms: 10, x: null, y: null })).toBeNull()
  })
  it('uses verified video times and preserves unknown and unavailable observations', () => {
    const map = {
      model: 'Astra',
      gaze: [
        { ms: 0, x: 0.3, y: 0.4, state: 'target', basis: 'inferred' },
        { ms: 1000, x: null, y: null, state: 'away' },
      ],
      video: { gaze_ms: [83, 1000] },
      events: null,
    } as Reading
    const result = observations({ ...layout, camera: null }, map, map)
    expect(result.actions).toBeNull()
    expect(result.gaze[0]).toMatchObject({
      ms: 83,
      basis: 'inferred',
      projection: { cell: 'A1', point_m: null },
    })
    expect(result.gaze[1].projection).toBeNull()
    const both = observations(layout, map, {
      ...map,
      model: 'Actions',
      events: [
        {
          kind: 'touch',
          ms: 500,
          x: 0.98,
          y: 0.2,
          evidence_ms: [500],
          detail: 'private',
          product: 'name',
        },
      ],
    })
    expect(both.actions).toEqual([{ kind: 'touch', ms: 500, projection: null }])
    expect(both.gaze_model).toBe('Astra')
    expect(both.action_model).toBe('Actions')
  })
  it('never interprets a saved opt-out as a request to scan', () => {
    const old = { title: 'Auki QR · berry' } as Visit
    expect(tagged(old)).toBe(true)
    expect(tagged({ ...old, shelf: null })).toBe(false)
    expect(tagged({ ...old, source: 'reference' })).toBe(false)
  })
})
