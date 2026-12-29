import { describe, expect, it } from 'vitest'
import { adjacent, compare, connections, denotation, fixtures, pairFor, scenarios } from './fixturePair'
describe('Machine comparisons', () => {
  it('separates geometry from marker agreement', () => {
    const seen = new Set<string>()
    for (const p of fixtures.comparisons) {
      const [a, b] = p.views
      expect(a < b).toBe(true)
      expect(compare(a, b)).toBe(p.sticker)
      expect(compare(b, a)).toBe(p.sticker)
      expect(pairFor(a + '-' + b)).toBe(p)
      seen.add(a + '-' + b)
      for (const mode of [true, false]) {
        const points = connections(p, mode)
        expect(new Set(points.map((t) => t.slot)).size).toBe(p.shared)
        expect(points.filter((t) => t.correct)).toHaveLength(mode ? p.projected_nearest : p.raw_nearest)
        for (const t of points) {
          expect(t.to.slot).toBe(t.from.slot)
          expect(Number.isFinite(t.x + t.y)).toBe(true)
        }
      }
    }
    expect(seen.size).toBe(66)
  })
  it('rejects identical label sets on different equipment', () => {
    const p = pairFor(scenarios[0])
    expect(p.projected_nearest).toBe(44)
    expect(p.different_labels).toHaveLength(0)
    expect(compare('V09', 'V12')).toBe('different')
    expect(compare('V06', 'V09')).toBe('same')
    expect(denotation(pairFor(scenarios[1]), 44).kind).toBe('one')
    expect(denotation(p, 44).kind).toBe('same')
  })
  it('defaults to an auditable pair and leaves missing markers unresolved', () => {
    const first = fixtures.comparisons[0]
    expect(pairFor(null)).toBe(pairFor(scenarios[0]))
    expect(pairFor('V00-V01')).toBe(pairFor(null))
    expect(compare('V00', 'V01')).toBe('unreadable')
    expect(compare('V09', 'V09')).toBe('unreadable')
    expect(adjacent(first, -1)).toBe(fixtures.comparisons.at(-1))
    expect(adjacent(fixtures.comparisons.at(-1)!, 1)).toBe(first)
  })
})
