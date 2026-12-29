import { describe, expect, it } from 'vitest'
import type { V3 } from './pose'
import { locate, readMapJson, validate, maxLookupBytes } from './domain'
import { domainUrl, exampleLookup, parseDomain, type Situation } from './domainExamples'

const sample = () => exampleLookup('top', 'valid')
const parse = (s: string) => validate(readMapJson(new TextEncoder().encode(s)))
describe('position before navigation', () => {
  it('maps two distinct heights over exactly the same stopping place', () => {
    const t = sample(),
      b = exampleLookup('bottom', 'valid')
    expect(t.lookup.on_navmesh).toEqual(b.lookup.on_navmesh)
    expect(locate(t)).toMatchObject({
      zone: 'A1',
      shelf_m: [0.72, 0.57, 0],
      corner_error_m: 0,
      witness_error_m: 0,
    })
    expect(locate(b)).toMatchObject({ zone: 'B1', shelf_m: [0.72, 0.19, 0] })
    const expected = locate(t)
    for (const nav of [null, { x: 100, z: -50, y: 1.23, yaw: 1 }, { x: 8, y: 1.23, z: 5.28 }]) {
      t.lookup.on_navmesh = nav
      expect(locate(t)).toEqual(expected)
    }
    expect(JSON.stringify(expected)).not.toMatch(/bottom|partial|navmesh/)
  })
  it.each([
    ['stop', 'missing'],
    ['partial', 'incomplete'],
    ['mirror', 'witness'],
    ['edge', 'boundary'],
    ['revision', 'binding'],
  ] as const)('withholds the %s case', (scenario, reason) => {
    for (const sku of ['top', 'bottom'] as const) {
      const data = exampleLookup(sku, scenario)
      expect(locate(data)).toMatchObject({ decision: reason, zone: null })
      expect(parseDomain(new URLSearchParams(domainUrl(sku, scenario)))).toEqual({
        sku,
        situation: scenario,
      })
    }
  })
  it('rejects a reflection even when the plane fits exactly', () => {
    const d = exampleLookup('top', 'mirror')
    expect(locate(d)).toMatchObject({
      corner_error_m: 0,
      witness_error_m: 0.48,
      decision: 'witness',
      shelf_m: null,
    })
    d.shelf!.aisle = null
    expect(locate(d).decision).toBe('witness')
    d.shelf!.aisle = { shelf_m: [0, 0, 0], domain_m: [8, 1.04, 6] }
    expect(locate(d).decision).toBe('witness')
  })
  it('cannot infer fixture or domain from an aligned product', () => {
    for (const key of ['domain_id', 'fixture', 'revision'] as const) {
      const d = sample()
      d.shelf![key] += '2'
      expect(locate(d).decision).toBe('binding')
    }
    expect(locate({ ...sample(), shelf: null }).decision).toBe('anchor')
    const d = sample()
    d.shelf!.coordinate_frame = 'unknown'
    expect(locate(d).decision).toBe('frame')
    const e = sample()
    e.lookup.position_reference = 'unknown'
    expect(locate(e).decision).toBe('frame')
  })
  it('handles a missing SKU, partial response, null and a valid 0 independently', () => {
    const d = sample()
    for (const sku of ['__proto__', 'toString', 'missing']) {
      d.lookup.sku = sku
      expect(locate(d).decision).toBe('missing')
    }
    d.lookup.sku = 'top'
    d.positions.top = null
    expect(locate(d).decision).toBe('missing')
    for (const p of [{}, { y: 1, z: 2 }, { x: 0, z: 2 }, { x: 0, y: 2 }]) {
      d.positions.top = p
      expect(locate(d).decision).toBe('incomplete')
    }
    d.shelf!.corners_m.forEach((p) => (p[0] -= 8))
    d.shelf!.aisle!.domain_m[0] -= 8
    d.positions.top = { x: 0, y: 1.61, z: 5.28 }
    expect(locate(d).zone).toBe('A1')
  })
  it('withholds invalid corners, units, out-of-shelf points and uncertain edges', () => {
    const d = sample()
    const c = d.shelf!.corners_m
    c[1][1] += 0.008
    expect(locate(d)).toMatchObject({ margin_m: 0.023, zone: 'A1' })
    d.positions.top!.y = 1.44
    expect(locate(d).decision).toBe('boundary')
    c[1][1] += 0.01
    expect(locate(d).decision).toBe('geometry')
    c[3] = c[2]
    expect(locate(d).decision).toBe('geometry')
    const e = sample()
    for (const point of [
      [8, 1.42, 5.28],
      [8, 1.435, 5.28],
      [8, 1.8, 5.28],
      [8, 1.2, 6],
      [8.04, 1.61, 5.28],
    ]) {
      const [x, y, z] = point
      e.positions.top = { x, y, z }
      expect(locate(e).decision).toBe('boundary')
    }
    for (const [x, y, z] of [
      [8.1, 1.6, 5.28],
      [7.9, 1.61, 5.28],
      [8, 1.81, 5.28],
      [8, 1.7, 4.5],
    ]) {
      e.positions.top = { x, y, z }
      expect(locate(e).decision).toBe('outside')
    }
  })
  it('preserves every slot for 1×1 through 4×4 grids under 3D rotation and translation', () => {
    for (const deg of [0, 31, 90, 159, 278]) {
      const a = (deg * Math.PI) / 180,
        t = 0.32
      const apply = ([x, y, z]: V3): V3 => {
        const b = x * Math.cos(a) + z * Math.sin(a),
          c = z * Math.cos(a) - x * Math.sin(a)
        return [
          b + 2.57,
          y * Math.cos(t) - c * Math.sin(t) - 0.75,
          y * Math.sin(t) + c * Math.cos(t) + 3,
        ]
      }
      const d = sample(),
        f = d.shelf!
      const w = f.width_m,
        h = f.height_m
      f.corners_m = [apply([0, h, 0]), apply([w, h, 0]), apply([w, 0, 0]), apply([0, 0, 0])]
      f.aisle!.domain_m = apply(f.aisle!.shelf_m)
      for (f.rows = 1; f.rows <= 4; f.rows++)
        for (f.columns = 1; f.columns <= 4; f.columns++)
          for (let row = 0; row < f.rows; row++)
            for (let col = 0; col < f.columns; col++) {
              const [x, y, z] = apply([
                ((col + 0.5) * w) / f.columns,
                h - ((row + 0.5) * h) / f.rows,
                0.002,
              ])
              d.positions.top = { x, y, z }
              expect(locate(d).zone).toBe('ABCD'[row] + (col + 1))
            }
    }
  })
  it('normalizes the address bar without accepting inherited case names', () => {
    expect(parseDomain(new URLSearchParams('sku=xxx&case=constructor'))).toEqual({
      sku: 'top',
      situation: 'valid' satisfies Situation,
    })
  })
})
describe('untrusted survey input', () => {
  it('rejects an unexpected field, nested client response, duplicate key and numeric string', () => {
    const data = sample()
    const file = JSON.stringify(data)
    expect(parse(file)).toEqual(data)
    for (const invalid of [
      file.replace('"top":', '"t\\u006fp":{},"top":'),
      file.replace('"x":8,', '"x":"8",'),
      file.replace('"x":8,', '"x":1e309,'),
      file.replace('"x":8,', '"x":true,'),
      file.replace('"fixture":', '"extra":3,"fixture":'),
      file.replace('"margin_m":0.015', '"margin_m":0'),
      JSON.stringify({ ...data, positions: { top: { pose: { x: 1, y: 1, z: 1 } } } }),
      ' '.repeat(maxLookupBytes) + file,
      '[]',
      '{}',
      'null',
      'bad json',
      JSON.stringify({ ...data, lookup: { ...data.lookup, sku: 'foo\u202e' } }),
    ])
      expect(() => parse(invalid)).toThrow()
  })
})
