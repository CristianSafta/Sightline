import { describe, expect, it, vi } from 'vitest'
import { nextUnanalysed, photoStatus, selectionCounts, type PhotoItem, type PhotoResult } from './photo'
import { validatePhotoResult } from './photoBatch'

const build = vi.hoisted(() => ({ portable: false }))
vi.mock('./portable', () => build)

const grid = { rows: 2, cols: 1 }
const result: PhotoResult = {
  method: 'manual',
  model: 'Manual import (unverified)',
  version: 'v1',
  token: 'receipt',
  reason: 'Head direction',
  zone: 'A1',
  elapsed_ms: 0,
  point: null,
  score: null,
  cost_usd: null,
}

describe('photo responses', () => {
  it('rejects malformed estimates before the first result can lock the check', () => {
    for (const patch of [
      { method: 'gaze' },
      { model: ' ' },
      { version: '\t' },
      { zone: 'A2' },
      { zone: null },
      { token: '' },
      { reason: {} },
      { elapsed_ms: -1 },
      { cost_usd: 1 },
      { point: [0, 1.1] },
      { score: Infinity },
    ]) {
      expect(() => validatePhotoResult({ ...result, ...patch } as PhotoResult, grid, 'manual')).toThrow(
        /Could not verify/,
      )
    }
  })

  it('accepts grid cells, outside and unknown responses, including portable imports without receipts', () => {
    for (const zone of ['A1', 'B1', 'off', 'unknown'])
      validatePhotoResult({ ...result, zone }, grid, 'manual')
    validatePhotoResult({ ...result, method: 'gaze', point: [0, 1], score: 0 }, grid, 'gaze')
    validatePhotoResult({ ...result, method: 'astra', cost_usd: 0.04 }, grid, 'astra')
    build.portable = true
    try {
      validatePhotoResult({ ...result, token: '' }, grid, 'manual')
    } finally {
      build.portable = false
    }
  })
})

it('a check keeps its locked size even with an empty batch, while a survey can change size', () => {
  const file = new File(['fixture'], 'example.png')
  const frame = { width: 320, height: 180 }
  const items: PhotoItem[] = [
    { file, ...frame, digest: 'one' },
    { file, ...frame, digest: 'two', height: 240 },
    { file },
  ]
  expect(nextUnanalysed(items, 0)).toBe(1)
  const check = items.map((item) => ({ ...item, lockedFrame: frame }))
  expect(nextUnanalysed(check, 0)).toBe(2)
  expect(selectionCounts(check)).toMatchObject({ pending: 2, different_size: 1 })
  items[0].queued = 'guide'
  expect(photoStatus(items, items[1])).toBe('different size')
  items[0].queued = undefined
  expect(photoStatus(items, items[1])).toBe('pending')
})
