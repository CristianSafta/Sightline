import { describe, expect, it } from 'vitest'
import { fingerprint } from './actionHandoff'
import {
  addVisit,
  confirmed,
  items,
  looks,
  reaches,
  replaceFirstLook,
  replaceHand,
  toDownload,
  toSave,
  visitSummary,
  type Visit,
} from './visitReport'
import {
  verifiedVisitPart,
  prepareGuides,
  readLookReply,
  readHandReply,
  rememberVisit,
  type VisitReceipt,
} from './visitReview'

const item: Visit = { look: 'B', reach: 'B', item: 'U' }
const note: VisitReceipt = {
  source: 'sample',
  example: 3,
  seconds: [0.25, 1, 2, 3, 4.999999],
  look: 'look-check',
  hand: 'hand-check',
}

describe('draft corrections', () => {
  it('preserves every combination of reach and item, including conflicting and unclear labels', () => {
    const options = Object.keys(looks) as Visit['look'][]
    for (const reach of Object.keys(reaches) as Visit['reach'][]) {
      for (const item of Object.keys(items) as Visit['item'][]) {
        for (const look of options) {
          const answer = { look, reach, item }
          const original = addVisit(null, 'sample', 'operator', 'one', answer, note)
          for (const next of options) {
            const prior = original.seen!.get('one')!
            const changed = replaceFirstLook(original, 'one', prior, 'operator', next)
            expect(changed.counts).toEqual([{ look: next, reach, item, n: 1 }])
            expect(changed.seen!.get('one')!.receipt).toEqual(note)
          }
          expect(original.counts).toEqual([{ ...answer, n: 1 }])
        }
      }
    }
  })

  it('moves just one count between existing cells and removes the last copy', () => {
    const first = addVisit(null, 'sample', 'operator', 'first', item, note)
    const second = addVisit(first, 'sample', 'operator', 'second', item, { ...note, example: 4 })
    const old = addVisit(
      second,
      'sample',
      'operator',
      'third',
      { ...item, look: 'U' },
      {
        ...note,
        example: 5,
      },
    )
    const original = toSave(old)
    const one = replaceFirstLook(old, 'first', old.seen!.get('first')!, 'operator', 'U')
    const both = replaceFirstLook(one, 'second', one.seen!.get('second')!, 'operator', 'U')
    expect(old.counts.map((row) => row.n)).toEqual([2, 1])
    expect(one.counts.map((row) => row.n)).toEqual([1, 2])
    expect(both.counts).toEqual([{ ...item, look: 'U', n: 3 }])
    expect(toSave(old)).toEqual(original)
    expect(both.id).toBe(old.id)
    expect([...both.seen!.keys()]).toEqual(['first', 'second', 'third'])
    expect(both.seen!.get('first')!.answer).toEqual({ ...item, look: 'U' })
    expect(both.seen!.get('third')).toBe(old.seen!.get('third'))
    expect(() => addVisit(both, 'sample', 'operator', 'first', item, note)).toThrow(/already/)
    const restored = replaceFirstLook(both, 'first', both.seen!.get('first')!, 'operator', 'B')
    expect(toSave(restored)).toEqual(toSave(one))
  })

  it('refuses a stale correction, different clip, other method, or unrecognized answer', () => {
    const data = addVisit(null, 'sample', 'import', 'one', item, note)
    const prior = data.seen!.get('one')!
    expect(replaceFirstLook(data, 'one', prior, 'import', 'B')).toBe(data)
    const next = replaceFirstLook(data, 'one', prior, 'import', 'X')
    expect(next.counts).toEqual([{ ...item, look: 'X', n: 1 }])
    expect(visitSummary(next.counts)).toMatchObject({ total: 1, paired: 0 })
    expect(() => replaceFirstLook(next, 'one', prior, 'import', 'U')).toThrow(/available/)
    expect(() => replaceFirstLook(data, 'two', prior, 'import', 'A')).toThrow(/available/)
    expect(() => replaceFirstLook(data, 'one', prior, 'operator', 'A')).toThrow(/method/)
    expect(() => replaceFirstLook(data, 'one', prior, 'import', 'N' as Visit['look'])).toThrow()
    expect(() => addVisit(data, 'local', 'import', 'new', item, note)).toThrow()
    expect(() => addVisit(null, 'local', 'operator', 'new', item, note)).toThrow(/source/)
  })

  it('clears the replay instructions without changing the report or retry body', () => {
    const data = addVisit(null, 'sample', 'import', 'private-clip', item, note)
    const prior = data.seen!.get('private-clip')!
    const edited = replaceFirstLook(data, 'private-clip', prior, 'import', 'A')
    const locked = { ...edited, seen: null }
    const request = toSave(edited)
    expect(request).toEqual({
      id: data.id,
      reader: 'import',
      source: 'sample',
      counts: [{ ...item, look: 'A', n: 1 }],
    })
    expect(JSON.stringify(toSave(locked))).toEqual(JSON.stringify(request))
    expect(toDownload(locked)).toEqual(toDownload(edited))
    expect(JSON.stringify(toDownload(edited))).not.toMatch(/private-clip|check|example|seconds|"seen":/i)
    expect(() => addVisit(locked, 'sample', 'import', 'new', item, note)).toThrow(/locked/)
    expect(() => replaceFirstLook(locked, 'private-clip', prior, 'import', 'B')).toThrow(/available/)
    const reply = { ...request, total: 1, created: 42 }
    expect(confirmed(locked, reply)).toEqual(reply)
    expect(() => confirmed(locked, { ...reply, total: 2 })).toThrow()
    expect(() => confirmed(locked, { ...reply, counts: data.counts })).toThrow()
  })

  it('preserves the 1000-visit limit while allowing an existing observation to change', () => {
    let data = addVisit(null, 'sample', 'operator', '0', item, note)
    for (let i = 1; i < 1000; i++) data = addVisit(data, 'sample', 'operator', String(i), item, note)
    const edited = replaceFirstLook(data, '99', data.seen!.get('99')!, 'operator', 'A')
    expect(edited.counts.map((row) => row.n)).toEqual([1, 999])
    expect(() => addVisit(edited, 'sample', 'operator', '1000', item, note)).toThrow(/adding more/)
  })
})

describe('replaying the selected opening', () => {
  it('retains only marks, presentation times and packet checks, including a late first frame', async () => {
    const png = new File(['private image'], 'private.mp4')
    const digest = await fingerprint(png)
    const guide = await prepareGuides(note.seconds.map((seconds) => ({ png, digest, seconds })))
    const A = { x: 0.25, y: 0.125, name: 'private' }
    const B = { x: 0.5, y: 0.8 }
    const out = rememberVisit(guide, { source: 'local', pins: { A, B } })
    A.x = 0
    expect(out).toEqual({
      source: 'local',
      seconds: note.seconds,
      look: guide.look.check,
      hand: guide.hand.check,
      pins: { A: { x: 0.25, y: 0.125 }, B },
    })
    expect(JSON.stringify(out)).not.toContain(digest)
    expect(JSON.stringify(out)).not.toContain('private')
    const text = JSON.stringify({ choice: 'A', check: guide.look.check })
    expect(readLookReply(guide.look, text)).toBe('A')
    expect(() => readLookReply(guide.hand, text)).toThrow(/opening/)
    expect(() => readLookReply(guide.look, text.replace('{', '{"choice":"B",'))).toThrow()
  })

  it('rejects the wrong sample, expired draft and mismatched file before decoding', async () => {
    const film = new File(['original'], 'original.mp4')
    const different = new File(['changed'], film.name)
    const id = await fingerprint(film)
    const data = addVisit(null, 'sample', 'import', id, item, note)
    const controller = new AbortController()
    const { signal } = controller
    await expect(verifiedVisitPart(data, film, signal, 'look', 1)).rejects.toThrow(/counted/)
    await expect(verifiedVisitPart(data, film, signal, 'look')).rejects.toThrow(/counted/)
    await expect(verifiedVisitPart(data, different, signal, 'look', 3)).rejects.toThrow(/counted/)
    await expect(verifiedVisitPart({ ...data, seen: null }, film, signal, 'look', 3)).rejects.toThrow(
      /locked/,
    )
    controller.abort()
    await expect(verifiedVisitPart(data, film, signal, 'look', 3)).rejects.toMatchObject({
      name: 'AbortError',
    })
  })
})

describe('rechecking a hand without the opening', () => {
  it('preserves the opening, all visit checks and every other visit', () => {
    const lookCodes = Object.keys(looks) as Visit['look'][]
    for (const look of lookCodes) {
      const old = { look, reach: 'A', item: 'U' } as Visit
      const one = addVisit(null, 'sample', 'import', 'same', old, note)
      const both = addVisit(one, 'sample', 'import', 'another', old, { ...note, example: 2 })
      const prior = both.seen!.get('same')!
      const before = toDownload(both)
      for (const reach of Object.keys(reaches) as Visit['reach'][]) {
        for (const item of Object.keys(items) as Visit['item'][]) {
          const reading = { look: look === 'X' ? 'A' : 'X', reach, item, debug: 'private' }
          const after = replaceHand(both, 'same', prior, 'import', reading)
          expect(after.seen!.get('same')).toEqual({ answer: { look, reach, item }, receipt: note })
          expect(after.seen!.get('another')).toBe(both.seen!.get('another'))
          expect(after.id).toBe(both.id)
          expect(visitSummary(after.counts).total).toBe(2)
          expect(after.counts.length).toBe(reach === old.reach && item === old.item ? 1 : 2)
          expect(toDownload(both)).toEqual(before)
          expect(JSON.stringify(toSave(after))).not.toMatch(
            /debug|private|receipt|seconds|example|look-check|hand-check/,
          )
        }
      }
    }
  })
  it('rejects stale, locked, mismatched or invalid edits', () => {
    const data = addVisit(null, 'sample', 'operator', 'same', item, note)
    const a = data.seen!.get('same')!
    expect(replaceHand(data, 'same', a, 'operator', item)).toBe(data)
    const updated = replaceHand(data, 'same', a, 'operator', { reach: 'N', item: 'S' })
    expect(() => replaceHand(updated, 'same', a, 'operator', item)).toThrow(/available/)
    expect(() => replaceHand({ ...data, seen: null }, 'same', a, 'operator', item)).toThrow(/available/)
    expect(() => replaceHand(data, 'same', a, 'import', item)).toThrow(/method/)
    expect(() =>
      replaceHand(data, 'same', a, 'operator', { reach: 'X' as Visit['reach'], item: 'R' }),
    ).toThrow()
    expect(() =>
      replaceHand(data, 'same', a, 'operator', { reach: 'A', item: 'N' as Visit['item'] }),
    ).toThrow()
  })
  it('accepts only a matching hand reply', async () => {
    const png = new Blob(['test'])
    const guide = await prepareGuides(
      note.seconds.map((seconds, i) => ({ png, digest: String(i), seconds })),
    )
    const ok = JSON.stringify({ choice: 'BR', check: guide.hand.check })
    expect(readHandReply(guide.hand, ok)).toEqual({ reach: 'B', item: 'R' })
    expect(() => readHandReply(guide.look, ok)).toThrow(/later/)
    expect(() => readHandReply(guide.hand, ok.replace('BR', 'B'))).toThrow()
    expect(() => readHandReply(guide.hand, ok.replace(guide.hand.check, guide.look.check))).toThrow(
      /selection/,
    )
  })
})
