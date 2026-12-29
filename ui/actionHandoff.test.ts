import { describe, it, expect } from 'vitest'
import { strFromU8, unzipSync } from 'fflate'
import {
  actionGuide,
  actions,
  actionArchive,
  orderedCopies,
  parseActionReply,
  timedWindow,
  type ActionWindow,
  windows,
} from './actionHandoff'
import { ACTION_OFFSETS } from './actionSampler'

function synthetic() {
  const frames = ACTION_OFFSETS.map((offset, i) => ({
    digest: String(i).repeat(64),
    png: new Blob([String(i)], { type: 'image/png' }),
    requested: 1 + offset,
    actual: 1 + offset - 0.005,
  }))
  return { source: 'video', width: 320, height: 180, frames } satisfies ActionWindow
}

describe('Local action handoff', () => {
  it('sends only the intended frame indices without the centre in a two-frame read', async () => {
    const sample = synthetic()
    const guides = await Promise.all(windows.map((m) => actionGuide(sample, m, 'top')))
    expect(guides.map((g) => g.frames.map((f) => sample.frames.findIndex((x) => x === f)))).toEqual([
      [2],
      [0, 4],
      [0, 1, 2, 3, 4],
    ])
    expect(new Set(guides.map((x) => x.check)).size).toBe(3)
    expect(guides[1].prompt).toContain('0, 533')
    expect(guides[1].prompt).toContain('middle image is not shown')
    expect(guides[1].prompt).not.toContain('0.995')
    for (const guide of guides) {
      expect(guide.check).toMatch(/^[a-f0-9]{16}$/)
      expect(guide.prompt).toContain(guide.check)
      for (const choice of Object.keys(actions)) {
        expect(parseActionReply(JSON.stringify({ choice, check: guide.check }), guide)).toEqual({
          choice,
          check: guide.check,
        })
      }
    }
  })
  it('invalidates changed order, camera side, timing or image, and preserves the other selection', async () => {
    const data = synthetic()
    const query = async () => (await actionGuide(data, 'ends', 'right')).check
    const original = await query()
    expect(original).not.toBe((await actionGuide(data, 'ends', 'left')).check)
    data.frames[1].actual += 0.001
    expect(await query()).toBe(original)
    data.frames[0].requested += 0.001
    expect(await query()).not.toBe(original)
    const again = await query()
    data.frames[0].actual += 0.000001
    expect(await query()).not.toBe(again)
    const next = await query()
    data.frames[0].digest = 'f'.repeat(64)
    expect(await query()).not.toBe(next)
    const manual = {
      ...data,
      source: 'pictures' as const,
      frames: data.frames.map((f) => ({ ...f, requested: null, actual: null })),
    }
    expect(() => orderedCopies(data, 1, 1)).toThrow(/time order/)
    expect(() => orderedCopies(manual, 4, 1)).toThrow(/within/)
    const sorted = orderedCopies(manual, 0, 1)
    expect(sorted.frames[1]).toBe(manual.frames[0])
    const a = await actionGuide(manual, 'forward', 'right')
    expect(a.prompt).toContain('Timing has not been verified')
    expect((await actionGuide(sorted, 'forward', 'right')).check).not.toBe(a.check)
  })
  it('rejects mismatched, duplicated, out-of-range and prototype keys', async () => {
    const guide = await actionGuide(synthetic(), 'still', 'bottom')
    const { check } = guide
    for (const raw of [
      'null',
      '{}',
      'unknown',
      '[]',
      ' '.repeat(2050),
      JSON.stringify({ choice: 'unknown', check: 'bad' }),
      JSON.stringify({ choice: 'constructor', check }),
      JSON.stringify({ choice: 'reach', check, extra: 0 }),
      JSON.stringify({ choice: 'purchase', check }),
      JSON.stringify({ choice: 'unknown.note', check }),
      '{"check":"' + check + '","choice":"inside","choice":"withdraw"}',
      '{"check":"' + check + '","c\\u0068eck":"' + check + '","choice":"withdraw"}',
    ])
      expect(() => parseActionReply(raw, guide)).toThrow()
    await expect(actionArchive(guide)).rejects.toThrow(/PNG/)
  })

  it('packages clean numbered PNG files only, checks their digests and honors aborts', async () => {
    const bytes = Uint8Array.from(
      Buffer.from(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+x+eUAAAAASUVORK5CYII=',
        'base64',
      ),
    )
    const sample = {
      width: 1,
      height: 1,
      middleSeconds: 1,
      durationSeconds: 2,
      frames: ACTION_OFFSETS.map((offset) => ({
        png: new File([bytes], 'private-name.png', { type: 'image/png' }),
        requestedSeconds: 1 + offset,
        actualSeconds: 1 + offset,
      })),
    }
    const task = new AbortController()
    const set = await timedWindow(sample, task.signal)
    const guide = await actionGuide(set, 'ends', 'right')
    const zip = await actionArchive(guide)
    const records = unzipSync(zip)
    expect(Object.keys(records)).toEqual(['read.txt', '1.png', '2.png'])
    expect(strFromU8(records['read.txt'])).toBe(guide.prompt + '\n')
    expect(records['1.png']).toEqual(bytes)
    expect(strFromU8(zip)).not.toContain('private-name')
    guide.frames[0].digest = 'a'.repeat(64)
    await expect(actionArchive(guide)).rejects.toThrow(/PNG/)
    task.abort()
    await expect(timedWindow(sample, task.signal)).rejects.toMatchObject({ name: 'AbortError' })
  })
})
