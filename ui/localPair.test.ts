import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, type Layout } from './api'
import { pairedEstimate, UnavailablePhoto } from './headBatch'
import { prepareShot, type PhotoItem, type PhotoResult } from './photo'
import { pairTargets } from './useLocalPair'

vi.mock('./api', async (original) => ({ ...(await original<typeof import('./api')>()), api: vi.fn() }))
vi.mock('./photo', async (original) => ({
  ...(await original<typeof import('./photo')>()),
  prepareShot: vi.fn(),
}))

const grid: Layout = {
  rows: 1,
  cols: 2,
  head: [0, 0, 0.2, 0.2],
  names: { A1: 'private label' },
  corners: [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ],
}
const frame = { digest: 'original', width: 800, height: 600 }
const shot = { ...frame, image: 'pixels' }
const file = new File(['test'], 'private.jpg')
const local: PhotoResult = {
  method: 'gaze',
  model: 'Gaze-LLE',
  version: 'local v1',
  token: 'local token',
  zone: 'off',
  reason: 'Outside the shelf',
  point: [0.25, 0.33],
  score: 0.5,
  elapsed_ms: 3,
  cost_usd: null,
}
const accepted: PhotoItem = {
  ...frame,
  file,
  head: [0.45, 0.15, 0.65, 0.47],
  result: {
    ...local,
    method: 'manual',
    model: 'Manual import',
    version: 'import v2',
    token: 'manual token',
    reason: 'private answer',
    zone: 'unknown',
    point: null,
    score: null,
  },
}
const signal = new AbortController().signal

beforeEach(() => {
  vi.mocked(prepareShot).mockReset().mockResolvedValue(shot)
  vi.mocked(api).mockReset().mockResolvedValue(local)
})

describe('second estimate on accepted manual answers', () => {
  it('retains original indices for withheld answers, partial retries and later imports', () => {
    const items: PhotoItem[] = [
      { file, queued: 'binding' },
      { file, draft: 'draft' },
      accepted,
      { file, result: local },
      { ...accepted, digest: 'other' },
      { file },
    ]
    expect(pairTargets(items, [])).toEqual([2, 4])
    const previous = [undefined, undefined, { ...local, zone: 'unknown' }]
    expect(pairTargets(items, previous)).toEqual([4])
    items[0] = { ...accepted, digest: 'new' }
    items[2] = { ...accepted }
    expect(pairTargets(items, previous)).toEqual([0, 4])
  })

  it('sends only the reread image, saved correction and nameless grid to local prediction', async () => {
    const before = JSON.stringify(accepted)
    const extra = { ...grid, targets: ['A1'], answer: 'private answer' }
    expect(await pairedEstimate(accepted, extra, signal)).toEqual(local)
    expect(prepareShot).toHaveBeenCalledWith(file)
    expect(api).toHaveBeenCalledExactlyOnceWith(
      '/api/photos/predict',
      'POST',
      {
        image: shot.image,
        layout: { rows: 1, cols: 2, corners: grid.corners, head: accepted.head, names: {} },
        method: 'gaze',
        permission: true,
        consent: false,
        answer: '',
      },
      signal,
    )
    expect(JSON.stringify(accepted)).toBe(before)
  })

  it('never uses a default, unapproved, pending or nonmanual box', async () => {
    const rejected: Partial<PhotoItem>[] = [
      { result: undefined },
      { result: local },
      { result: { ...local, method: 'astra' } },
      { queued: 'binding' },
      { draft: 'draft' },
      { head: undefined },
      { head: [0, 0, 1.1, 1] },
      { head: [0, 0, 0.01, 0.2] },
      { previousHead: grid.head },
      { digest: undefined },
      { width: undefined },
      { height: undefined },
    ]
    for (const fields of rejected)
      await expect(pairedEstimate({ ...accepted, ...fields }, grid, signal)).rejects.toThrow(/approved/)
    expect(prepareShot).not.toHaveBeenCalled()
    expect(api).not.toHaveBeenCalled()
  })

  it('reopens and rechecks both dimensions and digest on each attempt', async () => {
    vi.mocked(prepareShot).mockRejectedValueOnce(Error('unavailable'))
    await expect(pairedEstimate(accepted, grid, signal)).rejects.toThrow(/changed/)
    for (const fields of [{ width: 801 }, { height: 601 }, { digest: 'changed' }]) {
      vi.mocked(prepareShot).mockResolvedValueOnce({ ...shot, ...fields })
      await expect(pairedEstimate(accepted, grid, signal)).rejects.toThrow(/changed/)
    }
    expect(api).not.toHaveBeenCalled()
    await expect(pairedEstimate(accepted, grid, signal)).resolves.toEqual(local)
    expect(prepareShot).toHaveBeenCalledTimes(5)
  })

  it('only marks missing approvals and invalid source images as skippable', async () => {
    const attempt = (fields: Partial<PhotoItem> = {}) =>
      pairedEstimate({ ...accepted, ...fields }, grid, signal, local)
    await expect(attempt({ head: undefined })).rejects.toBeInstanceOf(UnavailablePhoto)
    await expect(attempt({ digest: undefined })).rejects.toBeInstanceOf(UnavailablePhoto)
    vi.mocked(prepareShot).mockRejectedValueOnce(Error('unavailable'))
    await expect(attempt()).rejects.toBeInstanceOf(UnavailablePhoto)
    await expect(attempt({ digest: 'different' })).rejects.toBeInstanceOf(UnavailablePhoto)
    await expect(attempt({ width: 900 })).rejects.toBeInstanceOf(UnavailablePhoto)
    expect(api).not.toHaveBeenCalled()
    await expect(attempt()).resolves.toEqual(local)

    const failure = new Error('server unavailable')
    vi.mocked(api).mockRejectedValueOnce(failure)
    await expect(attempt()).rejects.toBe(failure)
    for (const fields of [{ zone: 'invalid' }, { model: 'other' }, { version: 'other' }]) {
      vi.mocked(api).mockResolvedValueOnce({ ...local, ...fields })
      await expect(attempt()).rejects.not.toBeInstanceOf(UnavailablePhoto)
    }
  })

  it('refuses a changed local estimator or malformed response', async () => {
    for (const fields of [{ model: 'different' }, { version: 'different' }])
      await expect(pairedEstimate(accepted, grid, signal, { ...local, ...fields })).rejects.toThrow(
        /estimator/,
      )
    for (const fields of [
      { method: 'manual' },
      { method: 'astra' },
      { zone: 'B1' },
      { token: '' },
      { version: ' ' },
      { model: 1 },
      { score: NaN },
      { point: [0, 2] },
      { reason: {} },
      { elapsed_ms: -1 },
      { cost_usd: 0.1 },
    ]) {
      vi.mocked(api).mockResolvedValueOnce({ ...local, ...fields })
      await expect(pairedEstimate(accepted, grid, signal)).rejects.toThrow(/verify/)
    }
    vi.mocked(api).mockResolvedValueOnce({ ...local, zone: 'unknown', point: null })
    await expect(pairedEstimate(accepted, grid, signal, local)).resolves.toMatchObject({
      zone: 'unknown',
    })
  })

  it('does not submit or commit late work after cancellation', async () => {
    const aborted = { name: 'AbortError' }
    await expect(pairedEstimate(accepted, grid, AbortSignal.abort())).rejects.toMatchObject(aborted)
    expect(prepareShot).not.toHaveBeenCalled()
    const opening = new AbortController()
    const read = pairedEstimate(accepted, grid, opening.signal)
    opening.abort()
    await expect(read).rejects.toMatchObject(aborted)
    expect(api).not.toHaveBeenCalled()
    const request = new AbortController()
    vi.mocked(api).mockImplementationOnce(async () => {
      request.abort()
      return local
    })
    await expect(pairedEstimate(accepted, grid, request.signal)).rejects.toMatchObject(aborted)
  })
})
