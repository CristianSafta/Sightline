import { describe, expect, it } from 'vitest'
import { createHash } from 'node:crypto'
import {
  address,
  changes,
  comparePlacement,
  groups,
  labels,
  movieFrame,
  phase,
  plans,
  promptOf,
  readChoice,
  routes,
  sampleOf,
  selection,
  suggestion,
  tally,
  wording,
  type Position,
} from './shelfChange'

describe('evidence for product placement', () => {
  it('binds all 78 isolated replies to the matching instruction and ordered frames', () => {
    const cases = new Set<string>()
    for (const label of labels)
      for (const route of routes)
        for (const g of groups)
          for (const scenario of g.scenarios) {
            const sample = selection({ route, label, scenario })
            const { key, trial, frames, raw } = sampleOf(sample)
            expect(createHash('sha256').update(promptOf(trial.task)).digest('hex')).toBe(trial.prompt)
            expect(trial.answer).toEqual(trial.task === 'position' ? JSON.parse(raw) : raw)
            expect(frames.length).toBe(trial.indices.length)
            for (const [i, f] of frames.entries())
              expect(f.file).toBe(label + '-' + String(trial.source[i]).padStart(3, '0') + '.webp')
            expect(wording(trial.answer)).toBeTruthy()
            cases.add(label + key)
            for (const plan of plans) {
              const q = { route, plan, sample }
              expect(readChoice(new URLSearchParams(address(q)))).toEqual(q)
            }
          }
    expect(cases.size).toBe(changes.presentations)
    expect(tally().map(([, v]) => [v.n, v.astra, v.local])).toEqual([
      [12, 11, 12],
      [12, 12, 12],
      [12, 12, null],
      [12, 12, 12],
      [6, 6, 6],
      [12, 12, 12],
      [6, 6, 6],
      [6, 6, 6],
    ])
  })
  it('preserves the uncertain orange-can endpoint and fails closed', () => {
    const compare = comparePlacement({ route: 'AA', scenario: 'two', label: 'orange' }, 'A')
    expect(compare.astra.end).toBe('unknown')
    expect(compare.local.end).toBe('A')
    expect(compare.result).toBe('unresolved')
    const r: Position = { start: 'A', end: 'B', flavour: 'apple' }
    expect(suggestion(r, 'B', 'berry')).toBe('unresolved')
    expect(suggestion({ ...r, end: 'unknown' }, 'either', 'apple')).toBe('unresolved')
    expect(suggestion(r, 'A', 'apple')).toBe('check')
    expect(suggestion(r, 'either', 'apple')).toBe('allowed')
    const input = { label: 'berry', scenario: 'two' } as const
    expect(comparePlacement({ ...input, route: 'AA' }, 'B').result).toBe('check')
    expect(comparePlacement({ ...input, route: 'AB' }, 'B').result).toBe('allowed')
    expect(comparePlacement({ ...input, route: 'AB' }, 'start').result).toBe('check')
  })
  it('shows identical evidence when only the question changes, and a swapped pair for direction', () => {
    for (const label of labels)
      for (const route of ['AA', 'BB'] as const) {
        const sample = { label, route }
        const a = sampleOf({ ...sample, scenario: 'gap' })
        const b = sampleOf({ ...sample, scenario: 'grip' })
        expect(a.frames).toEqual(b.frames)
        expect(a.trial.answer).toBe('unknown')
        expect(b.trial.answer).toBe('absent')
        const o = sampleOf({ ...sample, scenario: 'out' }).frames
        expect(sampleOf({ ...sample, scenario: 'in' }).frames).toEqual([o[0], o[3], o[2], o[1], o[4]])
      }
  })
  it('uses the animation clock, preserves end holds and validates the URL state', () => {
    for (const route of routes) {
      expect(phase(route, movieFrame(-1))).toBe('Seated in ' + route[0])
      expect(phase(route, movieFrame(8))).toBe('Seated in ' + route[1])
      expect(phase(route, 35)).toBe('Gripped in ' + route[0])
      expect(phase(route, 36)).toBe('Lifting out')
      expect(phase(route, 96)).toBe('Putting back')
      expect(phase(route, 97)).toBe('Gripped in ' + route[1])
      expect(phase(route, 66)).toBe(route[0] === route[1] ? 'Held out' : 'Changing rows')
    }
    const q = readChoice(
      new URLSearchParams('route=BAD&plan=x&example=AB&case=__proto__&label=toString'),
    )
    expect(q).toEqual({
      route: 'AB',
      plan: 'start',
      sample: { route: 'AB', scenario: 'five', label: 'berry' },
    })
  })
})
