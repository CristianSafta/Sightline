import { describe, expect, it } from 'vitest'
import {
  counts,
  groupItems,
  methodLabel,
  nearest,
  playbackTime,
  replayGaze,
  status,
  type Finding,
  type Sample,
  type Reading,
  type Visit,
  type Task,
} from './data'
import { heatPixels } from './heat'

const point = (x: number, y: number, ms = 0): Sample => ({
  x,
  y,
  ms,
  head: null,
  reason: null,
  state: 'target',
})
const absent = (state: 'away' | 'unclear'): Sample => ({
  x: null,
  y: null,
  ms: 0,
  head: null,
  reason: null,
  state,
})
const center = point(0.5, 0.5)
const color = (gaze: Sample[]) => {
  const start = 4 * (50 * 101 + 50)
  return [...heatPixels(101, 101, gaze).slice(start, start + 4)]
}
describe('comparable attention maps', () => {
  it('includes inferred points by default and hides only those points when filtered', () => {
    const eyes = { ...center, basis: 'eyes' as const }
    const inferred = { ...center, basis: 'inferred' as const }
    const gaze = [eyes, inferred, center]
    expect(color(gaze)).toEqual(color([center, center, center]))
    expect(heatPixels(20, 20, gaze, false)).toEqual(heatPixels(20, 20, [eyes, center]))
    expect(heatPixels(20, 20, [inferred], false).some(Boolean)).toBe(false)
    expect(counts(gaze).target).toBe(3)
  })
  it('never paints a missing reading, and keeps its reason in the denominator', () => {
    const gaze = [absent('away'), absent('unclear')]
    expect(counts(gaze)).toEqual({ target: 0, away: 1, unclear: 1 })
    expect(heatPixels(100, 65, gaze).some(Boolean)).toBe(false)
    expect(color([...gaze, center])).toEqual(color([center]))
  })
  it('uses absolute overlap, even if one model places fewer samples', () => {
    const [r, g, b, a] = color([center])
    expect(r).toBeLessThan(g)
    expect(r).toBeLessThan(b)
    expect(color([center, point(0, 0), point(1, 1)])).toEqual([r, g, b, a])
    expect(color([center, center])[3]).toBeGreaterThan(a)
    expect(color([center, center, center])).toEqual([251, 45, 62, 232])
    expect(color(Array(12).fill(center))).toEqual(color(Array(3).fill(center)))
  })
  it('keeps equal shares of the clip equally bright when every frame is checked', () => {
    const samples = [center, ...Array(11).fill(absent('away'))]
    const frames = [...Array(12).fill(center), ...Array(132).fill(absent('unclear'))]
    expect(color(frames)).toEqual(color(samples))
    expect(color([...Array(36).fill(center), ...Array(108).fill(absent('away'))])).toEqual(
      color([center, center, center]),
    )
  })
  it.each([
    [320, 180],
    [180, 320],
  ])('respects the picture boundary at %d by %d', (w, h) => {
    const map = heatPixels(w, h, [point(0, 1)])
    expect(map[4 * w * (h - 1) + 3]).toBeGreaterThan(0)
    expect(map[4 * w - 1]).toBe(0)
    expect(map.at(-1)).toBe(0)
  })
  it('seeks inside the displayed frame at both frame rates', () => {
    for (let i = 0; i < 540; i++) {
      const t = playbackTime(Math.round((1000 * i) / 12), 45000)
      expect(Math.floor(t * 12)).toBe(i)
      expect(Math.floor(t * 24)).toBe(2 * i)
    }
    expect(playbackTime(45000, 45000)).toBeLessThan(45)
    const values = [center, point(1, 1, 500)]
    expect(nearest(values, 250)).toBe(center)
    expect(nearest([], 20)).toBeUndefined()
  })
  it('places native video observations at the read time without changing the common schedule', () => {
    const gaze = [center, point(0.2, 0.4, 1083), { ...absent('unclear'), ms: 2167 }]
    const source = { gaze } as Reading
    expect(replayGaze(source)).toBe(gaze)
    expect(replayGaze()).toEqual([])
    const result = replayGaze({
      ...source,
      video: { reads: 1, full_ms: [0, 1000], gaze_ms: [0, 1000, null], remote_deleted: true },
    })
    expect(result.map((sample) => sample.ms)).toEqual([0, 1000, 2167])
    expect(result[2].state).toBe('unclear')
    expect(gaze.map((sample) => sample.ms)).toEqual([0, 1083, 2167])
  })
})
describe('report semantics', () => {
  const task: Task = {
    status: 'done',
    progress: 100,
    stage: '',
    error: null,
    elapsed_ms: 22,
    mapped: 0,
    event_count: 0,
    gaze_count: 12,
  }
  const visit = (astra: Partial<Task>, local?: Partial<Task>) =>
    ({
      lanes: { astra: { ...task, ...astra }, ...(local ? { local: { ...task, ...local } } : {}) },
    }) as Visit
  it('distinguishes video requests from legacy stills before any result arrives', () => {
    const prior = visit({ status: 'queued' })
    expect(methodLabel(prior, 'astra')).toBe('Astra · Stills')
    expect(methodLabel({ ...prior, astra_mode: 'video' }, 'astra')).toBe('Astra · Video')
    expect(methodLabel({ ...prior, astra_mode: 'video', astra_every_frame: true }, 'astra')).toBe(
      'Astra · Video · 12 fps',
    )
    expect(methodLabel({ ...prior, astra_mode: 'video' }, 'local')).toBe('Gaze-LLE')
  })
  it('identifies the local model from history metadata before a result arrives', () => {
    const dense = { ...visit({}, { status: 'queued' }), local_every_frame: true }
    expect(methodLabel(dense, 'local')).toBe('Gaze-LLE · 12 fps')
    expect(methodLabel({ ...dense, local_model: 'page' }, 'local')).toBe('PaGE · 12 fps')
    expect(methodLabel({ ...dense, local_model: 'page' }, 'astra')).toBe('Astra · Stills')
  })
  it('distinguishes no events, no gaze points and a missing pass', () => {
    expect(status(visit({}))).toBe('Complete')
    expect(status(visit({ gaze_count: 0 }))).toBe('Partial')
    expect(status(visit({ incomplete_video: true }))).toBe('Partial')
    expect(status(visit({ event_count: null }))).toBe('Partial')
    expect(status(visit({ status: 'failed' }, {}))).toBe('Partial')
    expect(status(visit({ status: 'running' }, {}))).toBe('Analyzing')
    expect(status(visit({ status: 'failed' }))).toBe('Failed')
    expect(status(visit({ status: 'cancelling' }))).toBe('Stopping')
  })
  it('keeps two paths distinct and prevents shelf gaps from becoming product actions', () => {
    const event = (product: string | null, kind: Finding['kind']): Finding => ({
      product,
      kind,
      x: null,
      y: null,
      ms: 0,
      evidence_ms: [0],
      detail: 'Visible.',
    })
    const a = event('Red can', 'lift'),
      b = event('Green can', 'touch'),
      c = event('red can', 'return')
    expect(groupItems([a, b, event('Red can', 'gap'), event(null, 'reach'), c])).toEqual([[a, c], [b]])
    const after = { ...event('green can', 'other'), ms: 500 }
    expect(groupItems([a, b, after])).toEqual([[a], [b, after]])
    expect(groupItems([after, b, event('green can', 'other')])).toEqual([[b]])
    expect(groupItems(null)).toEqual([])
  })
})
