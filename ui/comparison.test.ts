import { describe, expect, it } from 'vitest'
import {
  type Comparable,
  change,
  differences,
  mismatch,
  ordered,
  periodIssue,
  productMatch,
  productMoves,
  readCounts,
  readCountsReport,
  reuseIssue,
  sameProducts,
  useGrid,
  validateCounts,
} from './comparison'
import type { Layout } from './api'

function first(): Comparable {
  return {
    method: 'manual',
    model: 'import',
    version: 'photo-grid-v1',
    rows: 1,
    cols: 2,
    photos: 10,
    on_shelf: 7,
    off: 1,
    unknown: 2,
    zones: [
      { id: 'A1', name: 'Orange', count: 4 },
      { id: 'A2', name: 'Café', count: 3 },
    ],
    period: {
      view: 'Interior  3',
      display: 'Original',
      start: '2024-02-29T08:00',
      end: '2024-02-29T09:00',
      width: 640,
      height: 360,
      corners: [
        [0, 0],
        [1, 0],
        [1, 1],
        [0, 1],
      ],
    },
  }
}
function next() {
  const b = first()
  Object.assign(b.period, {
    view: ' interior 3 ',
    display: 'Moved',
    start: '2024-02-29T09:00',
    end: '2024-02-29T10:00',
  })
  b.zones = [
    { id: 'A1', name: ' CAFE\u0301 ', count: 1 },
    { id: 'A2', name: 'orange', count: 1 },
  ]
  return { ...b, photos: 5, on_shelf: 2, off: 2, unknown: 1 }
}

describe('periods and counts', () => {
  it('opens one survey with or without comparison details, keeping comparisons opt-in', async () => {
    const { period, ...basic } = first()
    const practice = {
      ...basic,
      model: 'Practice photo · manual import',
      version: 'browser-v1 / photo-grid-v1',
      photos: 1,
      on_shelf: 0,
      off: 0,
      unknown: 1,
      zones: basic.zones.map((z) => ({ ...z, count: 0 })),
      selection: { selected: 1, pending: 0, duplicate: 0, different_size: 0, unreadable: 0 },
    }
    for (const r of [basic, practice, { ...basic, method: 'gaze' }, { ...basic, method: 'astra' }]) {
      const file = new File([JSON.stringify(r)], 'test.json')
      await expect(readCountsReport(file)).resolves.toEqual(r)
      await expect(readCounts(file)).rejects.toThrow(/No comparison setup/)
    }
    const dated = { ...basic, period }
    await expect(readCountsReport(new File([JSON.stringify(dated)], 'test.json'))).resolves.toEqual(
      dated,
    )
  })
  it('checks all fields and arithmetic even when no comparison details were included', async () => {
    const { period, ...basic } = first()
    const selection = { selected: 12, pending: 2, duplicate: 0, different_size: 0, unreadable: 0 }
    const r = { ...basic, selection }
    const file = (v: unknown) => new File([JSON.stringify(v)], 'test.json')
    await expect(readCountsReport(file(r))).resolves.toEqual(r)
    for (const patch of [
      { image: 'private' },
      { method: 'another' },
      { version: '' },
      { selection: null },
      { selection: { ...selection, selected: 13 } },
      { selection: { ...selection, names: [] } },
      { selection: { ...selection, pending: -1, selected: 9 } },
      { photos: 11 },
      { off: 2 },
      { off: 0, on_shelf: 8 },
      { zones: r.zones.map((z) => ({ ...z, count: 3 })) },
      { zones: r.zones.map((z) => ({ ...z, file: 'private' })) },
      { zones: [...r.zones].reverse() },
      { period: null },
      { period: { ...period, end: period.start } },
      { period: { ...period, head: [] } },
    ])
      await expect(readCountsReport(file({ ...r, ...patch }))).rejects.toThrow(/fields and totals/)
  })
  it('rejects duplicate fields at any level without mistaking quoted labels for keys', async () => {
    const r = first()
    r.zones[0].name = 'Tea: "hot" \\ "count":5'
    const source = JSON.stringify(r, null, 2)
    const file = (s: string) => new File([s], 'test.json')
    await expect(readCountsReport(file(source))).resolves.toEqual(r)
    for (const repeated of [
      source.replace('"photos"', '"photos": 0, "photos"'),
      source.replace('"count"', '"co\\u0075nt": {"x":"y"}, "count"'),
      source.replace('"view"', '"view": "X", "view"'),
    ]) {
      await expect(readCountsReport(file(repeated))).rejects.toThrow(/duplicate fields/)
      await expect(readCounts(file(repeated))).rejects.toThrow(/duplicate fields/)
    }
  })
  it('enforces the byte limit and rejects broken UTF-8 even inside a label', async () => {
    const source = JSON.stringify(first())
    const padded = source + ' '.repeat(32768 - new TextEncoder().encode(source).length)
    await expect(readCountsReport(new File([padded], 'test.json'))).resolves.toEqual(first())
    for (const value of ['', padded + ' '])
      await expect(readCountsReport(new File([value], 'test.json'))).rejects.toThrow(/32 KiB/)
    const [before, after] = source.split('Orange')
    const broken = new File([before, new Uint8Array([0xff]), after], 'private.json')
    await expect(readCountsReport(broken)).rejects.toThrow(/Could not read/)
  })
  it('keeps skipped files outside the denominator and rejects impossible selections', () => {
    const selection = { selected: 15, duplicate: 1, pending: 2, unreadable: 1, different_size: 1 }
    const r = { ...first(), selection }
    expect(validateCounts(r).photos).toBe(10)
    for (const patch of [
      { selected: 14 },
      { pending: '2' },
      { unreadable: -1, pending: 4 },
      { selected: 101, pending: 88 },
      { file: 'ignored' },
    ]) {
      expect(() => validateCounts({ ...r, selection: { ...selection, ...patch } })).toThrow()
    }
    expect(() => validateCounts({ ...r, selection: null })).toThrow()
  })
  it('accepts a civil minute on a leap day but never rolls invalid dates forward', () => {
    const p = first().period
    expect(periodIssue(p)).toBe('')
    for (const start of [
      '0000-01-01T01:01',
      '2023-02-29T08:00',
      '2024-02-30T08:00',
      '2024-02-28T24:00',
      '2024-02-29T00:60',
      '2024-02-29T07:00Z',
      '2024-02-29T07:00:01',
      '2024-02-29T07:00+08:00',
      '2024-2-29T07:00',
      p.end,
    ]) {
      expect(periodIssue({ ...p, start }), start).toBeTruthy()
    }
    expect(periodIssue({ ...p, view: ' \t' })).toBeTruthy()
    expect(periodIssue({ ...p, display: '0'.repeat(61) })).toBeTruthy()
  })
  it('requires a complete, consistent and strictly bounded report', async () => {
    const r = first()
    expect(validateCounts(r)).toEqual(r)
    const f = (s: string) => new File([s], 'test.json')
    await expect(readCounts(f(JSON.stringify(r)))).resolves.toEqual(r)
    await expect(readCounts(f('{"'))).rejects.toThrow(/Could not read/)
    await expect(readCounts(f(''))).rejects.toThrow(/32 KiB/)
    await expect(readCounts(f(' '.repeat(32769)))).rejects.toThrow(/32 KiB/)
    const { period, ...basic } = r
    expect(() => validateCounts(basic)).toThrow(/No comparison setup/)
    const zone = r.zones[0]
    const invalid = [
      undefined,
      null,
      42,
      [],
      {},
      [r],
      { ...r, title: 'name' },
      { ...r, method: 'manual ' },
      { ...r, model: '\u2067a' },
      { ...r, rows: 0 },
      { ...r, cols: 5 },
      { ...r, photos: 0 },
      { ...r, photos: 101, off: 92 },
      { ...r, on_shelf: 8, off: 0 },
      { ...r, off: 2 },
      { ...r, off: -1, unknown: 4 },
      { ...r, off: 0.2, unknown: 2.8 },
      { ...r, off: '1' },
      { ...r, zones: [] },
      { ...r, zones: [...r.zones].reverse() },
      ...[
        { id: 'A2' },
        { count: 4.5 },
        { count: -1 },
        { count: '4' },
        { name: '\t' },
        { name: 'x'.repeat(41) },
        { poster: 'private' },
      ].map((fields) => ({ ...r, zones: [{ ...zone, ...fields }, r.zones[1]] })),
      { ...r, period: null },
      ...[
        { height: '360' },
        { width: 95 },
        { height: 1281 },
        { head: [] },
        { start: '2024-02-29' },
        { corners: [[0, 0]] },
        {
          corners: [
            [0, 0],
            [1, 1],
            [1, 0],
            [0, 1],
          ],
        },
        {
          corners: [
            [-1, 0],
            [1, 0],
            [1, 1],
            [0, 1],
          ],
        },
        {
          corners: [
            [0, 0],
            [1, 0],
            [1, 1],
            [NaN, 1],
          ],
        },
        {
          corners: [
            [0, 0],
            [1, 0],
            [1, 1],
            [0, 1, 2],
          ],
        },
        {
          corners: [
            [0, 0],
            [1, 0],
            [1, 0.001],
            [0, 0.001],
          ],
        },
      ].map((fields) => ({ ...r, period: { ...period, ...fields } })),
    ]
    for (const v of invalid) expect(() => validateCounts(v), JSON.stringify(v)).toThrow()
  })
  it('reuses only shelf position, dimensions of the grid, and nonblank names', () => {
    const r = first()
    r.zones[1].name = ''
    const layout: Layout = {
      head: [0.1, 0.1, 0.3, 0.3],
      corners: [],
      names: { B1: 'Removed' },
      cols: 4,
      rows: 4,
    }
    expect(useGrid(r, layout)).toEqual({
      head: layout.head,
      corners: r.period.corners,
      names: { A1: 'Orange' },
      rows: 1,
      cols: 2,
    })
    expect(layout.names).toEqual({ B1: 'Removed' })
  })
  it('orders sets, permits adjacent windows, and disallows confounded comparisons', () => {
    const a = first(),
      b = next()
    expect(ordered(b, a)).toEqual([a, b])
    expect(mismatch(b, a)).toBe('')
    for (const patch of [
      { cols: 3 },
      { rows: 2 },
      { version: 'later' },
      { model: 'new' },
      { method: 'gaze' as const },
    ])
      expect(mismatch(a, { ...b, ...patch })).toBeTruthy()
    for (const patch of [
      { view: 'separate' },
      { width: 641 },
      { height: 361 },
      { display: ' original ' },
      { start: '2024-02-29T08:59' },
    ])
      expect(mismatch(a, { ...b, period: { ...b.period, ...patch } })).toBeTruthy()
    b.period.corners[1][0] = 0.999
    expect(mismatch(a, b)).toMatch(/grid/)
  })
})

describe('repeat visit checks', () => {
  function visit(source: Comparable) {
    const { width, height, view, display } = source.period
    return {
      layout: useGrid(source, { rows: 1, cols: 1, names: {}, corners: [], head: [0, 0, 0.2, 0.2] }),
      period: { view, display, start: '', end: '' },
      width,
      height,
      method: source.method,
      catalog: { astra: true, gaze: true },
      portable: false,
      review: false,
    }
  }

  it('checks geometry and names against an independent copy of the source', () => {
    const a = first(),
      v = visit(a)
    expect(reuseIssue(a, v)).toBeUndefined()
    v.layout.corners[1][0] = 0.998
    expect(a.period.corners[1][0]).toBe(1)
    expect(reuseIssue(a, v)).toBe('grid')
    v.layout = useGrid(a, v.layout)
    expect(reuseIssue(a, { ...v, width: 641 })).toBe('size')
    expect(reuseIssue(a, { ...v, method: 'gaze' })).toBe('method')
    v.layout.names.A2 = ' CAFE\u0301 '
    expect(reuseIssue(a, v)).toBeUndefined()
    expect(sameProducts(a, v.layout)).toBe(true)
    v.layout.names.A2 = 'Tea'
    expect(reuseIssue(a, v)).toBe('layout')
    v.period.display = 'Moved'
    expect(reuseIssue(a, v)).toBeUndefined()
    expect(sameProducts(a, v.layout)).toBe(false)
    v.period.view = 'Elsewhere'
    expect(reuseIssue(a, v)).toBe('view')
  })

  it('requires separate windows before billing and before any comparison export', () => {
    const a = first(),
      v = visit(a)
    expect(reuseIssue(a, { ...v, review: true })).toBe('time')
    a.method = v.method = 'astra'
    expect(reuseIssue(a, v)).toBe('time')
    v.period.start = a.period.start
    expect(reuseIssue(a, v)).toBe('time')
    v.period.end = a.period.end
    expect(reuseIssue(a, v)).toBe('overlap')
    v.period = next().period
    expect(reuseIssue(a, v)).toBeUndefined()
    v.period.start = '2024-02-29T07:00'
    v.period.end = a.period.start
    expect(reuseIssue(a, v)).toBeUndefined()
    v.period.end = '2024-02-29T08:01'
    expect(reuseIssue(a, v)).toBe('overlap')
  })

  it('checks build, estimator availability and the resolved variant separately', () => {
    const a = first(),
      v = visit(a)
    expect(reuseIssue(a, { ...v, portable: true })).toBe('build')
    a.version = 'browser-v1 / photo-grid-v1'
    expect(reuseIssue(a, v)).toBe('build')
    expect(reuseIssue(a, { ...v, portable: true })).toBeUndefined()
    for (const method of ['gaze', 'astra'] as const) {
      a.method = v.method = method
      v.period = next().period
      expect(reuseIssue(a, { ...v, portable: true })).toBe('unavailable')
      expect(reuseIssue(a, { ...v, catalog: null })).toBe('unavailable')
      expect(reuseIssue(a, { ...v, catalog: { ...v.catalog, [method]: false } })).toBe('unavailable')
      expect(reuseIssue(a, { ...v, result: a })).toBeUndefined()
      for (const change of [{ version: 'new' }, { model: 'changed' }])
        expect(reuseIssue(a, { ...v, result: { ...a, ...change } })).toBe('variant')
    }
  })
})

describe('count changes', () => {
  it('follows products with normalized names, leaving the first label intact', () => {
    const a = first(),
      b = next()
    expect(productMatch(a, b)).toBe(true)
    expect(differences(a, b)[0]).toMatchObject({ id: 'A1', after: 1, change: -0.2, low: -0.4, high: 0 })
    expect(differences(a, b, 'product')[0]).toMatchObject({
      label: 'Orange',
      id: 'A1 → A2',
      before: 4,
      after: 1,
      change: -0.2,
    })
    for (const name of ['', 'Orange', 'Pear']) {
      b.zones[0].name = name
      expect(productMatch(a, b)).toBe(false)
      expect(() => differences(a, b, 'product')).toThrow(/unique/)
    }
  })
  it('holds earlier assignments fixed before comparing visits at the new position', () => {
    const a = first(),
      b = next()
    const [orange, coffee] = productMoves(a, b)
    expect(orange).toEqual({
      product: 'Orange',
      from: 'A1',
      to: 'A2',
      earlier_at_origin: 4,
      earlier_at_destination: 3,
      later_at_destination: 1,
      position_change: -0.1,
      change_at_destination: -0.1,
      product_change: -0.2,
    })
    expect(coffee).toMatchObject({
      from: 'A2',
      to: 'A1',
      position_change: 0.1,
      change_at_destination: -0.2,
    })
    expect(
      productMoves(a, a).every(
        (m) => m.from === m.to && m.position_change === 0 && m.change_at_destination === 0,
      ),
    ).toBe(true)
    b.zones[0].name = 'Orange'
    expect(() => productMoves(a, b)).toThrow(/unique/)
    expect(() => productMoves(a, { ...a, zones: a.zones.slice().reverse() })).toThrow(/same order/)
  })

  it('accounts for unknowns in both denominators and preserves exact ties at every photo count', () => {
    const a = first(),
      b = next()
    for (let n = 1; n <= 100; n++) {
      const k = Math.floor(n / 4)
      const l = Math.floor(n / 3)
      const later = {
        ...b,
        photos: n,
        on_shelf: k + l,
        off: 0,
        unknown: n - k - l,
        zones: [
          { ...b.zones[0], count: k },
          { ...b.zones[1], count: l },
        ],
      }
      const moves = productMoves(a, later),
        byProduct = differences(a, later, 'product')
      for (const [i, m] of moves.entries()) {
        expect(m.position_change + m.change_at_destination).toBeCloseTo(byProduct[i].change, 12)
        expect(m.product_change).toBe(byProduct[i].change)
        if (m.later_at_destination * 10 === m.earlier_at_destination * n)
          expect(m.change_at_destination).toBe(0)
      }
      expect(moves[0].position_change + moves[1].position_change).toBe(0)
    }
  })

  it('computes exact equality and small differences without rounding the inputs', () => {
    const a = first(),
      b = next()
    expect(change(a, b, 'A1', '', 4, 2).change).toBe(0)
    expect(change({ ...a, photos: 99 }, { ...b, photos: 100 }, 'A1', '', 1, 1).change).toBe(-1 / 9900)
  })
  it('bounds agree with all allocations of unassigned photos, including outside', () => {
    for (let n = 1; n <= 6; n++)
      for (let m = 1; m <= 5; m++)
        for (let x = 0; x <= n; x++)
          for (let y = 0; y <= m; y++) {
            const a = { ...first(), photos: n, unknown: n - x }
            const b = { ...next(), photos: m, unknown: m - y }
            const result = change(a, b, 'shelf', '', x, y)
            const possibilities = []
            for (let i = 0; i <= a.unknown; i++)
              for (let j = 0; j <= b.unknown; j++) possibilities.push((y + j) / m - (x + i) / n)
            expect(result.low).toBeCloseTo(Math.min(...possibilities), 12)
            expect(result.high).toBeCloseTo(Math.max(...possibilities), 12)
            expect(result.low).toBeLessThanOrEqual(result.change)
            expect(result.high).toBeGreaterThanOrEqual(result.change)
          }
  })
})
