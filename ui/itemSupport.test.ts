import { expect, test } from 'vitest'
import { itemReady, needsSupport, supportsBack, supportsOut } from './itemSupport'
import type { Exact, ReviewGuide } from './visitReview'

function exact(i: number): Exact {
  return { png: new Blob(['test-' + i]), seconds: i / 24, digest: String(i).padStart(64, '0') }
}
const images = [2, 3, 4, 5].map(exact)
const hand: ReviewGuide = { part: 'hand', images, prompt: 'hand', check: 'hand' }
const [, out, , back] = images

test('a returned item needs two ordered pictures from this hand packet', () => {
  for (const [i, a] of images.entries()) {
    expect(supportsOut(hand, 'R', a)).toBe(i < 3)
    expect(itemReady(hand, 'R', { out: a })).toBe(false)
    expect(itemReady(hand, 'H', { out: a })).toBe(true)
    for (const [j, b] of images.entries()) {
      expect(supportsBack(hand, a, b)).toBe(i < j)
      expect(itemReady(hand, 'R', { out: a, back: b })).toBe(i < j)
    }
  }
})

test('there is no default picture and inconclusive answers can still count', () => {
  for (const it of ['R', 'H', 'U', 'S'] as const) {
    expect(itemReady(hand, it, {})).toBe(!needsSupport(it))
  }
  expect(itemReady(hand, undefined, {})).toBe(false)
  expect(itemReady(hand, 'R', { back })).toBe(false)
  expect(itemReady(hand, 'R', { out, back })).toBe(true)
})

test('no use of an opening, incomplete packet or stale selections after a re-read', () => {
  expect(itemReady({ ...hand, part: 'look' }, 'H', { out })).toBe(false)
  expect(itemReady({ ...hand, images: images.slice(0, 3) }, 'H', { out })).toBe(false)
  expect(itemReady(hand, 'H', { out: exact(1) })).toBe(false)
  expect(itemReady(hand, 'R', { out: { ...out }, back })).toBe(false)
  expect(itemReady(hand, 'R', { out, back: { ...back } })).toBe(false)
})

test('two slots cannot stand for the same moment or the same picture', () => {
  for (const patch of [
    { seconds: out.seconds },
    { seconds: out.seconds - 0.1 },
    { seconds: NaN },
    { seconds: Infinity },
    { digest: out.digest },
    { digest: '' },
  ]) {
    const a = { ...back, ...patch }
    const p = { ...hand, images: [...images.slice(0, 3), a] }
    expect(itemReady(p, 'R', { out, back: a })).toBe(false)
  }
  const frozen = { ...hand, images: images.map((f) => ({ ...f, digest: out.digest })) }
  expect(frozen.images.some((f) => supportsOut(frozen, 'R', f))).toBe(false)
})
