import archive from '../docs/clip-results.json'
import { importReview, type ProductPacket } from './trackPacket'

export type ClipExample = 'AA' | 'AB' | 'cycle'
export function replay(example: ClipExample | null, guide: ProductPacket) {
  if (!example) return null
  const scene = example === 'cycle' ? 'third' : example
  const row = archive.rows.find((r) => r.scene === scene && r.method === guide.strategy)
  if (
    !row ||
    guide.check !== row.check ||
    guide.prompt !== row.prompt ||
    guide.tiles.length !== 5 ||
    !guide.tiles.every((tile, i) => tile.digest === row.pngs[i] && tile.index * 2 === row.frames[i]) ||
    ![guide.area.x, guide.area.y, guide.area.w, guide.area.h].every((v, i) => v === row.area[i])
  )
    return null

  const scale = example === 'cycle' ? 3 : 4
  const { x, y, w, h } = guide.detail
  if (x !== 190 * scale || y !== 54 * scale || w !== 12 * scale || h !== 11 * scale) return null
  const choice = importReview(guide, row.reply)
  const cited = choice === 'unknown' ? null : Number(choice.slice(-1))
  return { choice, cited, raw: row.reply }
}
