import { describe, expect, it } from 'vitest'
import { stressRanking } from './allocation'
const zones = [
  { id: 'B1', name: 'Tea', value: 3 },
  { id: 'A1', name: 'Milk', value: 5 },
  { id: 'C1', name: 'Oats', value: 0 },
]
describe('sensitivity of a shelf ranking to unresolved observations', () => {
  it('uses the strongest alternative to assess a unique lead', () => {
    expect(stressRanking(zones, 1)?.status).toBe('holds')
    expect(stressRanking(zones, 2)?.status).toBe('ties')
    expect(stressRanking(zones, 3)?.status).toBe('changes')
    expect(stressRanking(zones, 3)?.possible).toBe(6)
    expect(zones.map((z) => z.id)).toEqual(['B1', 'A1', 'C1'])
  })
  it('keeps the global assessment separate from any selected zone', () => {
    expect(stressRanking(zones, 3, 'C1')).toMatchObject({
      status: 'changes',
      outcome: 'below',
      possible: 3,
    })
    expect(stressRanking(zones, 5, 'C1')?.outcome).toBe('ties')
    expect(stressRanking(zones, 6, 'C1')?.outcome).toBe('overtakes')
    expect(stressRanking(zones, 6, 'stale')?.other.id).toBe('B1')
    expect(stressRanking(zones, 6, 'A1')?.other.id).toBe('B1')
  })
  it('distinguishes a tie, no assignments, no uncertainty and no alternative', () => {
    expect(stressRanking([...zones, { id: 'D1', name: 'Jam', value: 5 }], 1)?.status).toBe('tied')
    expect(stressRanking(zones, 0)).toBeNull()
    expect(
      stressRanking(
        zones.map((z) => ({ ...z, value: 0 })),
        1,
      ),
    ).toBeNull()
    expect(stressRanking(zones.slice(0, 1), 1)).toBeNull()
  })
})
