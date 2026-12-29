import { describe, episode, findPictures, flip, type Product } from './customer'

export type SceneChange = 'item' | 'look'

export function contrastFor(opening: Product, target: Product, change: SceneChange) {
  const first = episode(opening + '-reach' + target)
  const second =
    change === 'item' ? episode(opening + '-grip' + target) : episode(flip(opening) + '-reach' + target)
  const visits = [first, second].map((e) => ({
    clip: e,
    views: findPictures(e),
    answers: describe(e.split),
  }))
  const different = visits[0].views.map((p, i) => p.rgb !== visits[1].views[i].rgb)
  const changedIndex = different.indexOf(true)
  return { visits, different, changedIndex }
}

// Same field of view for each side. The windows are in the original stage coordinates.
// By the final picture, the hand has moved away from the can.
export function cropAt(index: number, target: Product) {
  if (index === 0) return { x: 435, y: 205, width: 440 }
  if (index === 4) return { x: 678, y: 430, width: 900 }
  return { x: 730, y: target === 'A' ? 283 : 455, width: 430 }
}
