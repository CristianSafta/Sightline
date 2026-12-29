import { describe, expect, it } from 'vitest'
import {
  codeVisit,
  flowLayout,
  possibleLinks,
  countExamples,
  parseCounts,
  type Filters,
} from './visitPaths'
import { toDownload, visitSummary, type VisitTable, type Count } from './visitReport'
import study from '../docs/customer.json'

function entry(code: string, n = 1): Count {
  return { ...codeVisit(code), n }
}

describe('within-visit paths', () => {
  it('preserves both appearances when an identical hand action came from different opening looks', () => {
    const rows = [entry('AAR', 6), entry('BAS', 9), entry('UBU', 2), entry('XNS')]
    const cut = flowLayout(rows, { reach: 'A', item: 'R' })
    expect(cut.total).toBe(18)
    expect(cut.selected).toBe(6)
    expect(cut.columns[0].find((n) => n.code === 'B')?.enabled).toBe(false)
    for (const list of cut.ribbons)
      expect(list.filter((b) => b.active).map((b) => b.code)).toEqual(['AAR'])
    const cases: Filters[] = [
      {},
      { look: 'A' },
      { item: 'R', reach: 'A' },
      { reach: 'N' },
      { item: 'U' },
    ]
    for (const selected of cases) {
      const data = flowLayout(rows, selected)
      for (const col of data.columns) {
        expect(col.reduce((a, n) => a + n.n, 0)).toBe(18)
        expect(col.reduce((a, n) => a + n.active, 0)).toBe(data.selected)
      }
      for (const edge of data.ribbons) {
        expect(edge.reduce((a, b) => a + b.n, 0)).toBe(18)
        expect(edge.reduce((a, b) => a + b.active, 0)).toBe(data.selected)
        for (const band of edge) {
          expect(Math.min(band.y1, band.y2)).toBeGreaterThanOrEqual(0)
          expect(Math.max(band.y1, band.y2) + data.unit * band.n).toBeLessThanOrEqual(290)
        }
      }
    }
  })
  it('keeps the invalid presentations rather than rescaling the other answers', () => {
    const together = visitSummary(countExamples(study.episodes, 'joint'))
    expect([together.total, together.unknown, together.returns]).toEqual([14, 3, 1])
    const separate = visitSummary(countExamples(study.episodes, 'split'))
    expect([separate.total, separate.paired, separate.same, separate.crossed, separate.returns]).toEqual(
      [14, 12, 6, 6, 4],
    )
  })
  it('matches every possible reassignment for each pair of row totals up to eight visits', () => {
    for (let n = 1; n <= 8; n++) {
      for (let a = 0; a <= n; a++)
        for (let b = 0; b <= n; b++) {
          let count = 0,
            sum = 0
          const feasible = new Set<number>()
          for (let mask = 0; mask < 1 << n; mask++) {
            let same = 0,
              totalUpper = 0
            for (let i = 0; i < n; i++) {
              const up = Boolean(mask & (1 << i))
              if (up) totalUpper++
              if (up === i < a) same++
            }
            if (totalUpper !== b) continue
            count++
            sum += same
            feasible.add(same)
          }
          const both = Math.min(a, b)
          const counts = [
            entry('AAR', both),
            entry('ABS', a - both),
            entry('BAS', b - both),
            entry('BBH', n - a - b + both),
            entry('XNS', 7),
            entry('AUU', 12),
          ].filter((c) => c.n)
          const link = possibleLinks(counts)!
          expect(link.shuffled).toBeCloseTo(sum / count, 8)
          expect(link.n).toBe(n)
          const got = new Set<number>()
          for (let x = link.lo; x <= link.hi; x++) {
            const result = link.make(x)
            const [[aa, ab], [ba, bb]] = result.table
            expect([aa + ab, aa + ba, ba + bb, ab + bb]).toEqual([a, b, n - a, n - b])
            expect(Math.min(aa, ab, ba, bb)).toBeGreaterThanOrEqual(0)
            got.add(result.same)
          }
          expect(got).toEqual(feasible)
        }
    }
    expect(possibleLinks([entry('UNU')])).toBeNull()
    const single = possibleLinks([entry('ABU', 1000)])!
    expect(single.lo).toBe(single.hi)
    expect(() => single.make(1)).toThrow()
  })
})

describe('reopen aggregate counts', () => {
  const table: VisitTable = {
    source: 'local',
    reader: 'operator',
    counts: [entry('AAH', 2), entry('ABS'), entry('UNU')],
  }
  const original = toDownload(table)
  it('loads only the permitted fields', () => {
    expect(parseCounts(JSON.stringify(original))).toEqual(table)
    expect(parseCounts(JSON.stringify({ ...original, scope: 'out of band' }))).toEqual(table)
  })
  it('refuses unknown keys, changed labels, inconsistent counts and arbitrary files', () => {
    for (const v of [
      { ...original, total: 5 },
      { ...original, source: 'real' },
      { ...original, filename: 'local.mp4' },
      { ...original, counts: [entry('AAH', 2), entry('AAH', 2)] },
      { ...original, counts: [{ ...entry('AAH', 4), look: 'Z' }] },
      { ...original, counts: [{ ...entry('AAH', 4), filename: 'file.png' }] },
      { ...original, counts: [entry('AAH', -1), entry('BBS', 5)] },
      { ...original, counts: [entry('AAH', 1001)], total: 1001 },
      { ...original, counts: [entry('AAH', 3.2), entry('BAH', 0.8)] },
      { ...original, legend: { ...original.legend, looks: { ...original.legend.looks, A: 'Lower' } } },
      {},
      false,
      null,
      [],
      [original],
    ])
      expect(() => parseCounts(JSON.stringify(v))).toThrow(/Choose a visit/)
    expect(() => parseCounts('{')).toThrow()
    expect(() => parseCounts(' '.repeat(32768) + JSON.stringify(original))).toThrow()
  })
})
