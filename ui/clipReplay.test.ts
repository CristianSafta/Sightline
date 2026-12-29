import { expect, it } from 'vitest'
import archive from '../docs/clip-results.json'
import { replay, type ClipExample } from './clipReplay'
import { packet, type ProductPacket } from './trackPacket'

async function sample(example: ClipExample, strategy: 'motion' | 'even') {
  const row = archive.rows.find(
    (r) => r.scene === (example === 'cycle' ? 'third' : example) && r.method === strategy,
  )!
  const [x, y, w, h] = row.area
  const factor = example === 'cycle' ? 3 : 4
  const guide = await packet({
    strategy,
    area: { x, y, w, h },
    detail: { x: 190 * factor, y: 54 * factor, w: 12 * factor, h: 11 * factor },
    tiles: row.pngs.map((digest, i) => ({ png: new Blob(), index: row.frames[i] / 2, digest })),
  })
  expect(guide.check).toEqual(row.check)
  expect(guide.prompt).toEqual(row.prompt)
  return guide
}

it('only shows the recorded reader on the six exact sample sets', async () => {
  for (const route of ['AA', 'AB', 'cycle'] as const) {
    for (const method of ['motion', 'even'] as const) {
      const guide = await sample(route, method)
      const result = replay(route, guide)!
      const cite = route === 'AB' ? 5 : route === 'AA' || method === 'motion' ? 3 : null
      expect(result.cited).toBe(cite)
      expect(result.choice).toBe(cite === null ? 'unknown' : cite === 5 ? 'elsewhere5' : 'back3')
      expect(JSON.parse(result.raw)).toEqual({ check: guide.check, choice: result.choice })
      expect(replay(null, guide)).toBeNull()
    }
  }
})
it('rejects mismatched source, method, frame, digest, patch, prompt, area and content check', async () => {
  const g = await sample('cycle', 'motion')
  expect(replay('AA', g)).toBeNull()
  const wrong: Partial<ProductPacket>[] = [
    { strategy: 'even' },
    { check: '0'.repeat(16) },
    { prompt: g.prompt.trim() },
    { area: { ...g.area, x: g.area.x + 1 } },
    { detail: { ...g.detail, h: g.detail.h - 1 } },
    { tiles: g.tiles.slice(1) },
    { tiles: g.tiles.map((t, i) => (i === 1 ? { ...t, index: t.index + 1 } : t)) },
    { tiles: g.tiles.map((t, i) => (i === 2 ? { ...t, digest: 'a'.repeat(64) } : t)) },
  ]
  for (const patch of wrong) expect(replay('cycle', { ...g, ...patch })).toBeNull()
})
