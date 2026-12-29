import { describe, expect, it } from 'vitest'
import { strFromU8, unzipSync } from 'fflate'
import { fingerprint } from './actionHandoff'
import {
  addVisit,
  confirmed,
  toDownload,
  toSave,
  visitSummary,
  type Visit,
  type Count,
} from './visitReport'
import {
  guideZIP,
  limitsFor,
  prepareGuides,
  readVisitReplies,
  validPicks,
  validPins,
} from './visitReview'

const upper: Visit = { look: 'A', reach: 'A', item: 'R' }
const lower: Visit = { look: 'B', reach: 'B', item: 'S' }
describe('visit counts', () => {
  it('shows different links with identical row totals', () => {
    const linked = [
      { ...upper, n: 1 },
      { ...lower, n: 1 },
    ]
    const crossed: Count[] = [
      { ...upper, reach: 'B', n: 1 },
      { ...lower, reach: 'A', n: 1 },
    ]
    const first = visitSummary(linked)
    const second = visitSummary(crossed)
    expect(first.same).toBe(2)
    expect(second.same).toBe(0)
    expect(first.returns).toBe(second.returns)
    expect(first.paired).toBe(second.paired)
    expect(second.matrix).toEqual([
      [0, 1],
      [1, 0],
    ])
    const open = visitSummary([
      ...crossed,
      { look: 'U', reach: 'A', item: 'H', n: 2 },
      { look: 'X', reach: 'N', item: 'U', n: 1 },
    ])
    expect(open).toMatchObject({
      total: 5,
      paired: 2,
      noLink: 3,
      unknown: 3,
      held: 2,
      returns: 1,
      noReach: 1,
      noItemCall: 1,
    })
  })
  it('keeps the source, method and duplicate guard separate from answers', () => {
    const one = addVisit(null, 'local', 'operator', 'private name 1', lower)
    const two = addVisit(one, 'local', 'operator', 'private name 2', lower)
    const three = addVisit(two, 'local', 'operator', 'private name 3', upper)
    expect(three.id).toBe(one.id)
    expect(one.counts[0].n).toBe(1)
    expect(three.counts).toEqual([
      { ...upper, n: 1 },
      { ...lower, n: 2 },
    ])
    expect(() => addVisit(three, 'local', 'operator', 'private name 2', upper)).toThrow(/already/)
    expect(() => addVisit(three, 'sample', 'operator', 'new', upper)).toThrow(/source/)
    expect(() => addVisit(three, 'local', 'import', 'new', upper)).toThrow(/changing/)
    expect(() =>
      addVisit(three, 'local', 'operator', 'new', { ...upper, item: 'X' } as unknown as Visit),
    ).toThrow()
    const request = toSave(three)
    expect(Object.keys(request).sort()).toEqual(['counts', 'id', 'reader', 'source'])
    expect(JSON.stringify(request)).not.toMatch(/private|filename|key|seen/)
    expect(JSON.stringify(toDownload(three))).not.toContain(three.id)
    expect(JSON.stringify(toDownload(three))).not.toMatch(/private|file|https?:/)
    const valid = { ...request, total: 3, created: 1 }
    expect(confirmed(three, valid)).toEqual(valid)
    expect(() => confirmed(three, { ...valid, total: 2 })).toThrow()
    expect(() => confirmed(three, { ...valid, counts: two.counts })).toThrow()
  })
  it('bounds the five timestamps and the fixed shelf marks', () => {
    const indices = [0, 1, 5, 9, 12]
    expect(limitsFor(indices, 1, 13)).toEqual([1, 4])
    expect(limitsFor(indices, 4, 13)).toEqual([10, 12])
    expect(validPicks(indices, 13)).toBe(true)
    for (const wrong of [
      [0, 0, 1, 2, 3],
      [0, 1, 2, 3, 13],
      [0, 1, 3],
      [0, 2, 1, 4, 5],
      [-1, 1, 2, 3, 4],
    ])
      expect(validPicks(wrong, 13)).toBe(false)
    expect(validPins({ A: { x: 0.2, y: 0.3 }, B: { x: 0, y: 0.9 } })).toBe(true)
    for (const y of [NaN, Infinity, 0.1, 0.3, 0.32, 1.1])
      expect(validPins({ A: { x: 0.2, y: 0.3 }, B: { x: 0, y } })).toBe(false)
  })
})

const image = Uint8Array.from(
  Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
    'base64',
  ),
)
async function frames() {
  const png = new Blob([image], { type: 'image/png' })
  const digest = await fingerprint(png)
  return Array.from({ length: 5 }, (_, i) => ({ png, digest, seconds: i / 2 }))
}
describe('separate image exports', () => {
  it('binds each prompt only to its own images', async () => {
    const f = await frames()
    const packet = await prepareGuides(f)
    expect(packet.look.images).toEqual(f.slice(0, 1))
    expect(packet.hand.images).toEqual(f.slice(1))
    const changed = await prepareGuides(f.map((v, i) => (i === 2 ? { ...v, digest: 'xx' } : v)))
    expect(changed.look.check).toBe(packet.look.check)
    expect(changed.hand.check).not.toBe(packet.hand.check)
    const first = unzipSync(await guideZIP(packet.look))
    expect(Object.keys(first).sort()).toEqual(['1.png', 'read.txt'])
    expect(strFromU8(first['read.txt'])).toContain(packet.look.check)
    expect(Object.keys(unzipSync(await guideZIP(packet.hand))).sort()).toEqual([
      '1.png',
      '2.png',
      '3.png',
      '4.png',
      'read.txt',
    ])
    await expect(guideZIP(changed.hand)).rejects.toThrow()
    await expect(prepareGuides([...f].reverse())).rejects.toThrow()
  })
  it('validates both replies and refuses alternate keys or duplicate fields', async () => {
    const p = await prepareGuides(await frames())
    const raw = (check: string, choice: string) => JSON.stringify({ choice, check })
    const a = raw(p.look.check, 'A')
    const b = raw(p.hand.check, 'BR')
    expect(readVisitReplies(p, a, b)).toEqual({ look: 'A', reach: 'B', item: 'R' })
    for (const bad of [
      b,
      raw(p.look.check, 'N'),
      raw(p.look.check, '__proto__'),
      a.replace('{', '{"choice":"B",'),
      a.replace('{', '{"note":1,'),
    ])
      expect(() => readVisitReplies(p, bad, b)).toThrow()
    for (const bad of [a, raw(p.hand.check, 'AR.'), raw('stale', 'BN'), b + ' tail'])
      expect(() => readVisitReplies(p, a, bad)).toThrow()
  })
})
