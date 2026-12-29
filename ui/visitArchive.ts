import archive from '../docs/visit-replies.json'
import { readVisitReplies, type VisitGuide } from './visitReview'

const tasks: Record<string, { prompt: string; images: string[] }> = archive.manifest.tasks
const first = new Map(archive.replies.map((x) => [x.k, x]))

/** Preserve full packet identity, even when a different browser encodes the
 * same movie into different PNG data. Never transfer a reply across checks. */
export function practiceReplies(pack: VisitGuide) {
  const pair = [pack.look.check, pack.hand.check]
  const plans = Object.values(archive.manifest.index)
  const entry = plans
    .flatMap((v) => [v.poses, v.even])
    .find((v) => v.keys.every((k, i) => k === pair[i]))
  if (!entry) return null
  for (const p of [pack.look, pack.hand]) {
    const receipt = first.get(p.check)
    const item = tasks[p.check]
    if (
      !receipt ||
      !item ||
      !Object.values(receipt.flags).every(Boolean) ||
      receipt.views !== p.images.length ||
      item.prompt !== p.prompt + '\n' ||
      item.images.length !== p.images.length ||
      item.images.some((digest, i) => digest !== p.images[i].digest)
    )
      return null
  }
  const frames = [...pack.look.images, ...pack.hand.images]
  if (
    frames.length !== 5 ||
    entry.frames.some((n, i) => Math.abs(n / 24 - frames[i].seconds) > 0.000002)
  )
    return null
  const look = first.get(pair[0])!.first
  const hand = first.get(pair[1])!.first
  try {
    readVisitReplies(pack, look, hand)
    return { look, hand }
  } catch {
    return null
  }
}
