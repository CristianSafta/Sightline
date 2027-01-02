import { expect, test } from 'vitest'
import { sceneShift } from './camera'

const width = 128
const height = 96
let seed = 17
const texture = Uint8Array.from({ length: width * height }, () => {
  seed = Math.imul(seed, 1664525) + 1013904223
  return seed >>> 24
})

function pan(dx: number, dy: number, frame = texture) {
  return frame.map((_, i) => {
    const x = (i % width) - dx
    const y = Math.floor(i / width) - dy
    return x >= 0 && x < width && y >= 0 && y < height ? frame[y * width + x] : 0
  })
}

test('small shakes and a one-pixel shift among repeating packages do not count as a pan', () => {
  const repeated = texture.map((_, i) => texture[i % 16])
  expect(sceneShift(repeated, pan(1, 0, repeated))).toBe(false)
  expect(sceneShift(texture, pan(1, -1))).toBe(false)
  expect(sceneShift(texture, pan(-5, 0))).toBe(false)
  expect(sceneShift(texture, pan(0, 3))).toBe(false)
})

test('a moving shopper over a steady shelf and an untextured view give no warning', () => {
  const next = pan(14, 1).map((value, i) => {
    const x = i % width
    return x >= 56 && x < 112 ? value : texture[i]
  })
  expect(sceneShift(texture, next)).toBe(false)
  expect(sceneShift(new Uint8Array(texture.length), texture)).toBe(false)
})

test('broad horizontal and vertical shifts over four percent are visible', () => {
  expect(sceneShift(texture, pan(-6, 0))).toBe(true)
  expect(sceneShift(texture, pan(0, 4))).toBe(true)
  expect(sceneShift(texture, pan(18, -11))).toBe(true)
})
