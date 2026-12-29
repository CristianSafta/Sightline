import { expect, it } from 'vitest'
import { unzipSync, strFromU8 } from 'fflate'
import { fingerprint } from './actionHandoff'
import {
  packet,
  packetArchive,
  productReplies,
  importReview,
  reviewCounts,
  preparePackets,
  type PacketInput,
} from './trackPacket'
import type { TrackSession } from './trackVideo'

const tile = new File(
  [
    Uint8Array.from(
      Buffer.from(
        'iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAADElEQVR4nGNgGB4AAADIAAGtQHYiAAAAAElFTkSuQmCC',
        'base64',
      ),
    ),
  ],
  'never-include-this-name.png',
  { type: 'image/png' },
)
const area = { x: 12, y: 14, w: 8, h: 8 }
async function fixture(): Promise<PacketInput> {
  const digest = await fingerprint(tile)
  return {
    area,
    detail: area,
    strategy: 'motion',
    tiles: [0, 3, 4, 7, 8].map((index) => ({ png: tile, index, digest })),
  }
}
it('gives only the target crop and 5 images in time order without timing hints', async () => {
  const input = await fixture()
  const guide = await packet(input)
  const zip = await packetArchive(guide)
  expect(strFromU8(zip)).not.toMatch(/never-include|\.mp4|\.webm/)
  const entries = unzipSync(zip)
  expect(Object.keys(entries)).toEqual(['read.txt', '1.png', '2.png', '3.png', '4.png', '5.png'])
  expect(strFromU8(entries['read.txt'])).toBe(guide.prompt)
  expect(guide.prompt).not.toMatch(/motion|timestamp|[0-9]\.[0-9]|route|transfer|even spacing/i)
  expect(guide.prompt).toContain('x = 0 to 7, y = 0 to 7')
  expect(guide.check).toMatch(/^[a-f0-9]{16}$/)
  expect(entries['1.png']).toEqual(new Uint8Array(await tile.arrayBuffer()))
  const next = await packet({ ...input, area: { x: 8, y: 8, w: 22, h: 25 } })
  expect(next.prompt).toContain('x = 4 to 11, y = 6 to 13')
  await expect(packetArchive(next)).rejects.toThrow(/image changed/)
})
it('binds the selected indexes, strategy, digest, crop, detail and instructions', async () => {
  const a = await fixture()
  const original = await packet(a)
  const moved = { ...area, x: 15, y: 15 }
  const wider = { x: 0, y: 0, w: 32, h: 32 }
  const alternatives: PacketInput[] = [
    { ...a, strategy: 'even' },
    { ...a, area: wider },
    { ...a, area: wider, detail: moved },
    { ...a, detail: moved, area: moved },
    { ...a, tiles: a.tiles.map((t, i) => (i === 2 ? { ...t, index: 5 } : t)) },
    { ...a, tiles: a.tiles.map((t, i) => (i === 2 ? { ...t, digest: '9'.repeat(64) } : t)) },
  ]
  const changed = await Promise.all(alternatives.map(packet))
  expect(new Set([...changed, original].map((g) => g.check)).size).toBe(7)
  await expect(packetArchive(changed[5])).rejects.toThrow(/image changed/)
  await expect(packetArchive({ ...original, prompt: 'Changed' })).rejects.toThrow(/instructions/)
  await expect(packet({ ...a, tiles: a.tiles.slice(1) })).rejects.toThrow()
  await expect(packet({ ...a, tiles: a.tiles.slice().reverse() })).rejects.toThrow()
  await expect(packet({ ...a, detail: moved })).rejects.toThrow()
})
it('accepts an exact choice only for its own set and blocks repeated fields', async () => {
  const a = await fixture()
  const guide = await packet(a),
    other = await packet({ ...a, strategy: 'even' })
  const { check } = guide
  for (const choice of Object.keys(productReplies)) {
    const body = JSON.stringify({ check, choice })
    expect(importReview(guide, body)).toBe(choice)
    expect(() => importReview(other, body)).toThrow(/different selection/)
  }
  for (const bad of [
    JSON.stringify({ check, choice: 'toString' }),
    JSON.stringify({ check, choice: 'back4', summary: 'confirmed' }),
    '{"check":"' + check + '","choice":"back3","ch\\u006fice":"unknown"}',
    JSON.stringify({ check, choice: 'elsewhere5.wrong' }),
    'x'.repeat(2049),
  ])
    expect(() => importReview(guide, bad)).toThrow()
})
it('keeps identifiers, images and original times out of the counts', async () => {
  const a = await fixture()
  const session: TrackSession = {
    width: 320,
    height: 180,
    durationSeconds: 0.66,
    selected: [0, 3, 4, 7, 8],
    samples: Array.from({ length: 9 }, (_, i) => ({
      png: tile,
      requestedSeconds: i / 12,
      actualSeconds: i / 12,
      observation: { status: 'ambiguous', x: null, y: null, dx: null, dy: null, confidence: 0 },
    })),
  }
  const data = reviewCounts(session, { motion: 'unknown', even: 'back4' })
  expect(data).toEqual({
    schema: 'sightline-print-shift/1',
    source: 'local image matching',
    samples: 9,
    matches: { observed: 0, ambiguous: 9, missing: 0, untextured: 0 },
    review: 'unverified manual import',
    answers: [
      { method: 'motion', choice: 'unknown' },
      { method: 'even', choice: 'back4' },
    ],
    shared_samples: 3,
  })
  const signal = AbortSignal.abort()
  await expect(preparePackets(session, a.detail, a.area, signal)).rejects.toMatchObject({
    name: 'AbortError',
  })
})
