import { describe, expect, it } from 'vitest'
import plans from '../docs/fixture-plans.json'
import visits from '../docs/visits.json'
import probes from '../tools/spatialcheck/probes.json'
import { createPlan, readPlan, placeCounts, storePose, storeRecord, surfaceProbes } from './storePlan'
import { validateCounts, type Comparable } from './comparison'
import { readMapJson, inShelf, type Mapping } from './domain'
import type { V3 } from './pose'
import { exampleLookup } from './domainExamples'

const report = (i = 2) => validateCounts(structuredClone(visits.reports[i].report))
const plan = (i = 0) => readPlan(structuredClone(plans[i]))
const result = (v = plan(), c = report()) => {
  const match = placeCounts(v, c)
  if (!match.ok) throw Error(match.issues.join(', '))
  return match.placed
}
describe('store reports keep the fixed camera, product layout and measured reference together', () => {
  it('binds all four actual survey exports and never mixes the two layouts', () => {
    for (const [i, s] of visits.reports.entries()) {
      const p = plan(i % 2)
      const match = result(p, validateCounts(s.report))
      const record = storeRecord(match)
      expect(record.lookup_zone).toBe(i % 2 ? 'A1' : 'A2')
      const f = record.zones.find((z) => z.id === record.lookup_zone)!
      expect(f.centre_m).toEqual([8, 1.61, i % 2 ? 5.76 : 5.28])
      expect(f.count).toEqual([0, 0, 2, 1][i])
      expect(record.zones.reduce((t, z) => t + z.count, 0)).toBe(s.report.on_shelf)
      expect(record.totals).toMatchObject({ photos: 8, off: 1, unknown: i < 2 ? 7 : 5 })
      const mismatch = placeCounts(plan(1 - (i % 2)), s.report)
      expect(mismatch.ok).toBe(false)
      if (!mismatch.ok) expect(mismatch.issues).toHaveLength(3)
    }
  })
  it('performs strict joins on each field in isolation', () => {
    const checks: [string, (c: Comparable) => void][] = [
      [
        'view',
        (c) => {
          c.period.view += ' '
        },
      ],
      [
        'layout',
        (c) => {
          c.period.display = 'ORIGINAL'
        },
      ],
      [
        'active',
        (c) => {
          c.period.start = '2026-06-01T07:59'
        },
      ],
      [
        'active',
        (c) => {
          c.period.end = '2026-06-02T08:01'
        },
      ],
      [
        'dimensions',
        (c) => {
          c.period.width--
        },
      ],
      [
        'corners',
        (c) => {
          c.period.corners[0][0] += 1e-10
        },
      ],
      [
        'label',
        (c) => {
          c.zones[1].name = 'Orange'
        },
      ],
    ]
    for (const [field, change] of checks) {
      const c = report()
      change(c)
      const r = placeCounts(plan(), c)
      expect(r).toEqual({ ok: false, issues: [expect.stringContaining(field)] })
    }
    const c = report()
    const p = plan()
    p.window.start = c.period.start
    p.window.end = c.period.end
    expect(placeCounts(p, c).ok).toBe(true)
    const other = report()
    other.cols = 2
    other.rows = 3
    other.zones.forEach((z, i) => (z.id = 'ABC'[Math.floor(i / 2)] + (1 + (i % 2))))
    expect(placeCounts(p, other)).toMatchObject({ ok: false, issues: [expect.stringContaining('rows')] })
  })
  it('refuses undeclared or inconsistent mapping metadata', () => {
    const p = plan()
    const c = report()
    expect(() => placeCounts({ ...p, data: 'unknown' }, c)).toThrow(/fields/)
    expect(() => placeCounts({ ...p, zone_name: ' value' }, c)).toThrow(/label/)
    expect(() => placeCounts({ ...p, window: { ...p.window, end: p.window.start } }, c)).toThrow(/end/)
    expect(() => placeCounts({ ...p, grid: { ...p.grid, rows: 1 } }, c)).toThrow(/columns/)
    expect(() => placeCounts(p, { ...c, period: undefined })).toThrow()
    expect(() => placeCounts(p, { ...c, unknown: 0 })).toThrow(/totals/)
    expect(() => placeCounts(p, { ...c, modelName: 'extra' })).toThrow()
    p.location.shelf!.aisle = null
    expect(() => placeCounts(p, c)).toThrow(/withheld/)
  })
  it('accepts only a single resolved SKU and prevents unrelated positions from leaking', () => {
    const { grid, window } = plan()
    const m = exampleLookup('top', 'valid')
    m.shelf!.columns = 3
    const p = createPlan(m, grid, window, 'Blood orange')
    expect(p.location.lookup.on_navmesh).toBe(null)
    expect(Object.keys(p.location.positions)).toEqual(['top'])
    expect(m.lookup.on_navmesh).toBeTruthy()
    expect(() => readPlan({ ...p, location: m })).toThrow(/selected/)
    expect(() => createPlan({ ...m, positions: {} }, grid, window, '')).toThrow(/no position/)
    for (const key of ['mirror', 'stop', 'edge', 'partial', 'revision'] as const) {
      expect(() => createPlan(exampleLookup('top', key), grid, window, '')).toThrow()
    }
    const bytes = new TextEncoder().encode(
      JSON.stringify(p).replace('"zone_name":', '"zone_name":"x","zone_na\\u006de":'),
    )
    expect(() => readMapJson(bytes)).toThrow(/duplicate/)
  })
  it('exports geometry with no camera, SKU, timestamps or arbitrary labels', () => {
    const p = plan()
    p.location.synthetic = false
    const c = report()
    c.zones[1].name = p.zone_name = 'Private shelf title'
    c.zones[2].name = 'Other test text'
    const placed = result(p, c)
    const record = storeRecord(placed)
    expect(record.synthetic).toBeNull()
    expect(record.verification).toBe('caller-declared')
    expect(JSON.stringify([record, storePose(placed), surfaceProbes(placed)])).not.toMatch(
      /Demo drinks|Original|Private|Other|2026|camera|blood-orange|Gaze|version|window|lookup\.sku/i,
    )
    expect(record.zones[0].corners_m).toEqual([
      [8, 1.8, 6],
      [8, 1.8, 5.52],
      [8, 1.42, 5.52],
      [8, 1.42, 6],
    ])
    expect(record.zones[5].centre_m).toEqual([8, 1.23, 4.8])
    c.photos = 42
    p.location.shelf!.revision = 'Changed!'
    expect(placed.report.photos).toBe(8)
    expect(storeRecord(placed).revision).toBe('r7')
  })
  it('builds normal probes in the pinned row-major format even for a tilted shelf', () => {
    const a = plan()
    expect(surfaceProbes(result(a))).toEqual(probes)
    expect(surfaceProbes(result()).probes[0]).toEqual({
      zone: 'A1',
      expected_m: [8, 1.61, 5.76],
      request: {
        domainId: 'example-store',
        ray: [0, 0, -1, 8.24, 0, 1, 0, 1.61, 1, 0, 0, 5.76, 0, 0, 0, 1],
      },
    })
    const tilted = (m: Mapping) => {
      const rotate = ([x, y, z]: V3): V3 => [0.6 * x - 0.8 * y + 1.72, 0.8 * x + 0.6 * y - 4, z + 13]
      const s = m.shelf!
      for (let i = 0; i < 4; i++) s.corners_m[i] = rotate(s.corners_m[i])
      s.aisle!.domain_m = rotate(s.aisle!.domain_m)
      const q = m.positions[m.lookup.sku]!
      ;[q.x, q.y, q.z] = rotate([q.x!, q.y!, q.z!])
    }
    tilted(a.location)
    const made = result(a)
    for (const probe of surfaceProbes(made).probes) {
      const r = probe.request.ray
      const hit = r.slice(0, 3).map((_, i) => r[4 * i + 3] + 0.24 * r[4 * i + 2]) as V3
      hit.forEach((v, i) => expect(v).toBeCloseTo(probe.expected_m[i], 8))
      expect(inShelf(made.basis, hit)[2]).toBeCloseTo(0, 8)
    }
  })
})
