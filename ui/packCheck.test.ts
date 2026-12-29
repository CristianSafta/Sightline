import { describe, expect, it } from 'vitest'
import {
  berry,
  orange,
  blankSlot,
  fromSurvey,
  planFor,
  packCode,
  practiceVisit,
  readVisit,
  receipt,
  recordPack,
  summary,
  limit,
  type PackVisit,
  type Reading,
} from './packCheck'
import type { PhotoReport } from './photo'

const short = '036000291452'
const other = '4006381333931'
const entry: Reading = { source: 'entry', observed: short }
const unreadable: Reading = { source: 'unreadable', observed: null }
const source = (): PackVisit => ({
  practice: false,
  plan: planFor({
    fixture: ' Cooler 3 ',
    revision: ' A-2 ',
    slots: [
      { id: 'E', name: 'Orange 1L', expected: short, survey: null },
      { id: 'D', name: 'Apple 1L', expected: other, survey: null },
    ],
  }),
  checks: [],
})
const file = (value: unknown) =>
  new File([typeof value === 'string' ? value : JSON.stringify(value, null, 2)], 'sample.json')
const record = () => recordPack(source(), 'E', entry, '2026-01-02T03:04:05.000Z')
describe('One active plan', () => {
  it('imports the earlier labels without suggesting what is present today', () => {
    const r: PhotoReport = {
      method: 'manual',
      model: 'Manual',
      version: '1',
      rows: 1,
      cols: 2,
      photos: 3,
      on_shelf: 2,
      unknown: 1,
      off: 0,
      zones: [
        { id: 'A1', name: 'Milk', count: 2 },
        { id: 'A2', name: '', count: 0 },
      ],
    }
    const p = fromSurvey(r)
    expect(p.slots[0]).toEqual({ ...blankSlot('A1'), survey: { name: 'Milk', count: 2 } })
    p.slots[0].name = 'Oat milk'
    expect(r.zones[0].name).toBe('Milk')
    expect(() => planFor({ ...p, fixture: 'A', revision: '7' })).toThrow(/check digit/i)
  })
  it('compares UPC-A and its EAN-13 equivalent', () => {
    const v = record()
    expect(v.plan.fixture).toBe('Cooler 3')
    expect(v.plan.slots[0].expected).toBe('0' + short)
    expect(summary(v, 'E')).toMatchObject({ state: 'match', attempts: 1 })
    expect(summary(v, 'D')).toMatchObject({ state: 'pending', attempts: 0 })
  })
  it('never mixes demo and store items', () => {
    for (const code of [berry, orange]) {
      expect(() => packCode(code, false)).toThrow(/952/)
      expect(() => recordPack(source(), 'D', { source: 'entry', observed: code })).toThrow(/952/)
    }
    expect(() => recordPack(practiceVisit(), 'B', entry)).toThrow(/Practice/)
    expect(() => planFor(source().plan, true)).toThrow(/Practice/)
    expect(() => recordPack(source(), 'E', { ...entry, source: 'sample' })).toThrow(/source/)
    expect(() => recordPack(practiceVisit(), 'B', { source: 'photo', observed: berry })).toThrow(
      /source/,
    )
  })
  it('rejects empty, confusable and unbounded lists', () => {
    const p = source().plan
    for (const key of ['', '   ', 'A\u202eB', 'e', 'E  ', 'F'.repeat(25)])
      expect(() => planFor({ ...p, slots: [p.slots[0], { ...p.slots[1], id: key }] })).toThrow()
    for (const n of [0, 17])
      expect(() => planFor({ ...p, slots: Array(n).fill(p.slots[0]) })).toThrow(/slots/)
    expect(() => planFor({ ...p, slots: [p.slots[0], { ...p.slots[1], expected: short }] })).toThrow(
      /different product/,
    )
    expect(planFor({ ...p, slots: [p.slots[0], { ...p.slots[0], id: 'Z' }] }).slots).toHaveLength(2)
  })
  it('honours an unreadable latest entry and never hides a contradictory read', () => {
    const v = record()
    const closed = recordPack(v, 'E', unreadable)
    expect(summary(closed, 'E').state).toBe('unreadable')
    const same = recordPack(closed, 'E', entry)
    expect(summary(same, 'E').state).toBe('match')
    const mix = recordPack(same, 'E', { source: 'photo', observed: other })
    expect(summary(mix, 'E').state).toBe('conflict')
    expect(summary(recordPack(mix, 'E', entry), 'E').state).toBe('conflict')
    expect(v.checks).toHaveLength(1)
    expect(summary(recordPack(v, 'D', entry), 'D').state).toBe('different')
  })
  it('requires one unambiguous observation in time order', () => {
    const v = record()
    expect(() => recordPack(v, 'F', entry)).toThrow(/slot/)
    for (const t of [
      '2025-01-01T00:00:00.000Z',
      '2026-02-30T00:00:00.000Z',
      '2026-01-02',
      '',
      'tomorrow',
    ])
      expect(() => recordPack(v, 'D', entry, t)).toThrow(/time/)
    expect(() => recordPack(v, 'D', { source: 'entry', observed: null })).toThrow()
    expect(() => recordPack(v, 'D', { source: 'unreadable', observed: short })).toThrow()
    expect(() => recordPack({ ...v, checks: Array(limit).fill(v.checks[0]) }, 'D', entry)).toThrow(
      /new list/,
    )
  })
})
describe('Pack handoff', () => {
  it('rebuilds the recorded outcomes instead of trusting statuses', async () => {
    const p = recordPack(practiceVisit(), 'B', { source: 'sample', observed: berry })
    for (const v of [p, record(), source(), recordPack(record(), 'D', unreadable)]) {
      const doc = receipt(v)
      expect(await readVisit(file(doc))).toEqual(v)
      expect(await readVisit(file(JSON.stringify(doc, null, 2).replaceAll('\n', '\r\n')))).toEqual(v)
    }
  })
  it('rejects duplicate properties, changed outcomes or injected context', async () => {
    const doc = receipt(record())
    const raw = JSON.stringify(doc, null, 2)
    for (const invalid of [
      raw.replace('"practice": false,', '"practice": false, "practice": false,'),
      raw.replace('"match"', '"different"'),
      raw.replace('"entry"', '"sample"'),
      raw.replace('"practice": false', '"practice": true'),
      raw.replace('"attempts": 1', '"attempts": 0'),
      { ...doc, extra: 'image.jpg' },
      { ...doc, checks: [{ ...doc.checks[0], filename: 'photo.jpg' }] },
      { ...doc, checks: [{ ...doc.checks[0], observed: '0000000000000' }] },
      ' '.repeat(99 * 1024) + raw,
      'null',
      '{}',
    ])
      await expect(readVisit(file(invalid))).rejects.toThrow(/unmodified/)
  })
  it('round-trips the largest ordinary visit', async () => {
    const slots = Array.from({ length: 16 }, (_, i) => ({
      id: 'G'.repeat(22) + i,
      name: '大'.repeat(60),
      expected: other,
      survey: null,
    }))
    let v: PackVisit = { ...source(), plan: planFor({ ...source().plan, slots }) }
    for (let i = 0; i < limit; i++) v = recordPack(v, slots[i % 16].id, entry)
    expect(await readVisit(file(receipt(v)))).toEqual(v)
  })
})
