import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, type Layout } from './api'
import { prepareShot, selectionCounts, type PhotoItem, type PhotoResult } from './photo'
import { makeGuide } from './photoBatch'
import {
  processHead,
  reviewTargets,
  scanHead,
  scannedItems,
  suggestHead,
  type Candidate,
} from './headBatch'

vi.mock('./api', async (original) => ({ ...(await original<typeof import('./api')>()), api: vi.fn() }))
vi.mock('./photo', async (original) => ({
  ...(await original<typeof import('./photo')>()),
  prepareShot: vi.fn(),
}))
vi.mock('./photoBatch', () => ({ makeGuide: vi.fn() }))

const frame = { width: 1280, height: 720 }
const image = { ...frame, digest: 'one' }
const shot = { ...image, image: 'pixels' }
const file = new File(['picture'], 'unshared.jpg', { type: 'image/jpeg' })
const layout: Layout = {
  rows: 2,
  cols: 1,
  corners: [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ],
  head: [0.1, 0.1, 0.3, 0.4],
  names: {},
}
const signal = new AbortController().signal
const card: Candidate = {
  index: 0,
  image,
  head: [0.15, 0.17, 0.45, 0.47],
  preview: 'preview',
  original: false,
}
const result: PhotoResult = {
  token: 't',
  zone: 'A1',
  method: 'gaze',
  model: 'Gaze-LLE',
  version: 'v1',
  reason: 'head',
  point: null,
  score: null,
  elapsed_ms: 100,
  cost_usd: null,
}
const item: PhotoItem = { file, ...image }
const approve = { card, items: [item], layout, method: 'gaze' as const, signal }
const scan = { items: [item], layout, frame, signal, previous: [], index: 0 }

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(prepareShot).mockResolvedValue(shot)
  vi.mocked(api).mockResolvedValue(result)
  vi.mocked(makeGuide).mockResolvedValue({ guide: 'png', prompt: 'Set "check" to "0123456789abcdef".' })
})

describe('local group scan', () => {
  it('leaves protected work and known exclusions untouched', () => {
    const list: PhotoItem[] = [
      { ...item, result },
      { ...item },
      { file, draft: 'in progress' },
      { file, unreadable: true },
      { ...item, width: 200, digest: 'two' },
      { file, queued: 'ready', ...frame, digest: 'three' },
      { file },
    ]
    expect(reviewTargets(list)).toEqual([6])
    const updated = scannedItems(list, [
      { ...card, index: 0 },
      { ...card, index: 2 },
      { ...card, index: 5 },
    ])
    expect(updated).toEqual(list)
  })
  it('keeps an earlier copy out of the detector and never carries thumbnails into the report', async () => {
    const second = { ...scan, index: 1, items: [item, { file }], previous: [card] }
    const copy = await scanHead(second)
    expect(copy).toMatchObject({ index: 1, reason: 'Copy of photo 1', image })
    expect(api).not.toHaveBeenCalled()
    const list = scannedItems(second.items, [card, copy])
    expect(list[1]).toEqual({ ...image, file, unreadable: false })
    expect(list[0]).not.toHaveProperty('preview')
    expect(list[0]).not.toHaveProperty('head')
    expect(selectionCounts(list).pending).toBe(2)
    const saved = await processHead({ ...approve, items: list })
    expect(selectionCounts(saved).duplicate).toBe(1)
    await expect(processHead({ ...approve, items: saved, card: { ...card, index: 1 } })).rejects.toThrow(
      /check/,
    )
    expect(api).toHaveBeenCalledOnce()
  })
  it('records bad inputs without suggesting a head on the wrong pixels', async () => {
    vi.mocked(prepareShot).mockRejectedValueOnce(Error('bad'))
    const bad = await scanHead(scan)
    expect(scannedItems([item], [bad])[0].unreadable).toBe(true)
    expect(await scanHead({ ...scan, frame: { ...frame, width: 600 } })).toMatchObject({
      reason: 'Different image size',
    })
    expect(await scanHead({ ...scan, items: [{ ...item, digest: 'old' }] })).toMatchObject({
      reason: expect.stringMatching(/changed/),
    })
    expect(api).not.toHaveBeenCalled()
  })
  it('allows manual selection on missing, ambiguous and unusable heads', async () => {
    for (const status of ['missing', 'multiple', 'invalid']) {
      vi.mocked(api).mockResolvedValueOnce({ status, head: null })
      const r = await scanHead(scan)
      expect(r).toMatchObject({ canDraw: true })
      expect(r).not.toHaveProperty('head')
    }
  })
  it('rejects malformed boxes and stops before a cancelled scan', async () => {
    for (const head of [
      [0.2, 0.5, 0.1, 0.6],
      [1, 2, 3, 4],
      [0, 0, 1],
      [0, 0, 0.015, 0.5],
      [0, 0, 1, NaN],
      null,
    ]) {
      vi.mocked(api).mockResolvedValueOnce({ status: 'suggested', head })
      await expect(suggestHead(shot, layout)).rejects.toThrow(/bounds/)
    }
    await expect(scanHead({ ...scan, signal: AbortSignal.abort() })).rejects.toMatchObject({
      name: 'AbortError',
    })
    expect(prepareShot).not.toHaveBeenCalled()
  })
})

describe('one confirmed head', () => {
  it('only sends the reread JPEG and approved layout to the local estimator', async () => {
    const saved = await processHead(approve)
    expect(api).toHaveBeenCalledWith(
      '/api/photos/predict',
      'POST',
      {
        image: 'pixels',
        layout: { ...layout, head: card.head },
        permission: true,
        method: 'gaze',
        consent: false,
        answer: '',
      },
      signal,
    )
    expect(saved[0]).toEqual({ ...item, result, head: card.head })
    expect(item.result).toBeUndefined()
    await expect(processHead({ ...approve, items: saved })).rejects.toThrow()
    expect(api).toHaveBeenCalledOnce()
  })
  it('refuses a paid method, changed file, aborted work, stale dimensions and drafts', async () => {
    await expect(processHead({ ...approve, method: 'astra' as 'gaze' })).rejects.toThrow()
    await expect(processHead({ ...approve, signal: AbortSignal.abort() })).rejects.toThrow()
    await expect(processHead({ ...approve, items: [{ ...item, width: 400 }] })).rejects.toThrow()
    await expect(processHead({ ...approve, items: [{ ...item, draft: 'my work' }] })).rejects.toThrow()
    vi.mocked(prepareShot).mockResolvedValueOnce({ ...shot, digest: 'new' })
    await expect(processHead(approve)).rejects.toThrow(/changed/)
    expect(api).not.toHaveBeenCalled()
    expect(makeGuide).not.toHaveBeenCalled()
  })
  it('does not mix methods, estimator versions or out of grid results', async () => {
    const previous = { ...item, result: { ...result, version: 'v0' }, digest: 'other' }
    await expect(processHead({ ...approve, items: [item, previous] })).rejects.toThrow(/estimator/)
    await expect(processHead({ ...approve, expected: previous.result })).rejects.toThrow(/estimator/)
    await expect(processHead({ ...approve, items: [item, previous], method: 'manual' })).rejects.toThrow(
      /same method/,
    )
    for (const fields of [{ method: 'astra' }, { zone: 'C2' }, { token: '' }]) {
      vi.mocked(api).mockResolvedValueOnce({ ...result, ...fields })
      await expect(processHead(approve)).rejects.toThrow(/verify/)
    }
    expect(makeGuide).not.toHaveBeenCalled()
  })
  it('keeps only a guide binding and blocks collisions', async () => {
    const manual = { ...approve, method: 'manual' as const }
    const saved = await processHead(manual)
    expect(saved[0]).toEqual({ ...item, head: card.head, queued: '0123456789abcdef' })
    expect(makeGuide).toHaveBeenCalledWith(shot, { ...layout, head: card.head }, signal)
    await expect(
      processHead({ ...manual, items: [item, { ...saved[0], digest: 'other' }] }),
    ).rejects.toThrow(/already/)
    expect(api).not.toHaveBeenCalled()
  })
})
