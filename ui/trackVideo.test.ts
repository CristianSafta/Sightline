import { afterEach, describe, expect, it, vi } from 'vitest'
import { inspectTrackVideo, trackVideo, TRACK_VIDEO_LIMITS } from './trackVideo'

const patch = { x: 0.1, y: 0.1, width: 0.2, height: 0.2 }
const file = new File(['....ftypisom'], 'local.mp4')
const signal = () => new AbortController().signal

// Controlled media clock for faults that are difficult to trigger reliably in
// a real decoder. scripts/check-track-video.mjs separately exercises Chrome.
function decoder({
  width = 160,
  height = 90,
  duration = 1,
  fps = 24,
  pngBytes = 12,
  stalled = false,
  timestamp = (us: number, _attempt: number) => us,
  changeAt = -1,
  codedChangeAt = -1,
} = {}) {
  let attempts = 0
  const close = vi.fn()
  const revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
  const open = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:local')
  const video = new (class extends EventTarget {
    videoWidth = width
    videoHeight = height
    duration = duration
    readyState = 2
    seeking = false
    time = 0
    muted = false
    pause = vi.fn()
    removeAttribute = vi.fn()
    load = vi.fn()
    set src(_source: string) {
      if (!stalled) queueMicrotask(() => this.dispatchEvent(new Event('loadedmetadata')))
    }
    set currentTime(time: number) {
      this.time = time
      queueMicrotask(() => this.dispatchEvent(new Event('seeked')))
    }
  })()
  vi.stubGlobal(
    'VideoFrame',
    class {
      codedWidth = width
      codedHeight = height
      displayWidth = width
      displayHeight = height
      duration = Math.round(1e6 / fps)
      timestamp: number
      close = close
      constructor() {
        attempts++
        if (attempts === changeAt) this.displayWidth++
        if (attempts === codedChangeAt) this.codedHeight++
        this.timestamp = timestamp(Math.round((Math.floor(video.time * fps) * 1e6) / fps), attempts)
      }
    },
  )
  const png = new Blob(['image'], { type: 'image/png' })
  Object.defineProperty(png, 'size', { value: pngBytes })
  const canvas = {
    width: 0,
    height: 0,
    getContext: () => ({
      drawImage: vi.fn(),
      // Identical images at different real timestamps are valid held pictures.
      getImageData: () => ({
        width: canvas.width,
        height: canvas.height,
        data: new Uint8ClampedArray(canvas.width * canvas.height * 4),
      }),
    }),
    toBlob: (done: (blob: Blob) => void) => done(png),
  }
  vi.stubGlobal('document', { createElement: (tag: string) => (tag === 'video' ? video : canvas) })
  function cleaned() {
    expect(video.muted).toBe(true)
    expect(video.pause).toHaveBeenCalledOnce()
    expect(video.removeAttribute).toHaveBeenCalledWith('src')
    expect(video.load).toHaveBeenCalledOnce()
    expect(revoke).toHaveBeenCalledWith('blob:local')
    expect(close).toHaveBeenCalledTimes(attempts)
  }
  return { cleaned, close, open }
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('local track video guardrails', () => {
  it('rejects playlists before handing any data to a decoder', async () => {
    const { open } = decoder()
    const playlist = new File(['#EXTM3U\nhttps://example.invalid/test'], 'clip.mp4')
    await expect(inspectTrackVideo(playlist, signal())).rejects.toThrow(/decodable/)
    expect(open).not.toHaveBeenCalled()
  })

  it.each([0, 0.599, 20.001, Infinity, NaN])('rejects unsupported duration %s', async (duration) => {
    const { cleaned } = decoder({ duration })
    await expect(inspectTrackVideo(file, signal())).rejects.toThrow(/seconds/)
    cleaned()
  })

  it.each([
    [3841, 2160],
    [2161, 3840],
    [3000, 3000],
    [0, 720],
    [1280, 12],
  ])('rejects unsupported dimensions %i × %i', async (width, height) => {
    const { cleaned, close } = decoder({ width, height })
    await expect(inspectTrackVideo(file, signal())).rejects.toThrow()
    expect(close).not.toHaveBeenCalled()
    cleaned()
  })

  it('accepts a short portrait clip and returns one analysis image', async () => {
    const { cleaned, close } = decoder({ duration: 0.6, width: 2160, height: 3840 })
    const preview = await inspectTrackVideo(file, signal())
    expect(preview).toMatchObject({ width: 180, height: 320, durationSeconds: 0.6 })
    expect(preview.png.type).toBe('image/png')
    expect(close).toHaveBeenCalledOnce()
    cleaned()
  })

  it('bounds a maximum-duration held clip, keeps verified timestamps and reports progress', async () => {
    const { cleaned } = decoder({ duration: 20, fps: 60 })
    const progress = vi.fn()
    const { samples, selected } = await trackVideo(file, patch, signal(), progress)
    expect(samples).toHaveLength(241)
    expect(samples[0].actualSeconds).toBe(0)
    expect(samples.at(-1)?.actualSeconds).toBeCloseTo(1199 / 60, 5)
    for (const [i, s] of samples.entries()) {
      expect(s.actualSeconds).toBeGreaterThan(samples[i - 1]?.actualSeconds ?? -1)
      expect(s.observation.status).toBe('untextured')
      expect(s.observation.x).toBeNull()
    }
    expect(progress).toHaveBeenCalledTimes(241)
    expect(progress).toHaveBeenLastCalledWith(241, 241)
    expect(selected).toEqual([0, 60, 120, 180, 240])
    cleaned()
  })

  it('recovers from one stale frame without duplicating that sample', async () => {
    const { cleaned, close } = decoder({ timestamp: (us, i) => (i === 3 ? 0 : us) })
    const { samples } = await trackVideo(file, patch, signal())
    expect(close).toHaveBeenCalledTimes(samples.length + 1)
    expect(samples[1].actualSeconds).toBeGreaterThan(0)
    cleaned()
  })

  it('can retry the nearer next picture on a 15 fps clip after a stale seek', async () => {
    let stale = true
    const { cleaned } = decoder({
      duration: 1.6,
      fps: 15,
      timestamp: (us) => {
        if (us === 266667 && stale) {
          stale = false
          return 200000
        }
        return us
      },
    })
    const { samples } = await trackVideo(file, patch, signal())
    expect(samples[3].actualSeconds).toBeCloseTo(4 / 15, 5)
    cleaned()
  })

  it('bounds retries for a frozen decoder and returns no partial session', async () => {
    const { cleaned, close } = decoder({ timestamp: (us, i) => (i >= 3 ? 0 : us) })
    await expect(trackVideo(file, patch, signal())).rejects.toThrow(/times/)
    expect(close).toHaveBeenCalledTimes(5)
    cleaned()
  })

  it('rejects stale terminal images whose timestamps fall near the end but expire before it', async () => {
    const { cleaned } = decoder({ timestamp: (us, i) => (i === 2 || i === 3 ? 916667 : us) })
    const { samples } = await trackVideo(file, patch, signal())
    expect(samples.at(-1)?.actualSeconds).toBeCloseTo(23 / 24, 5)
    cleaned()
  })

  it('rejects a resolution change during tracking and closes the mismatched frame', async () => {
    const { cleaned } = decoder({ changeAt: 4 })
    await expect(trackVideo(file, patch, signal())).rejects.toThrow(/changed/)
    cleaned()
  })

  it('rejects a change in coded dimensions behind a constant display size', async () => {
    const { cleaned } = decoder({ codedChangeAt: 3 })
    await expect(trackVideo(file, patch, signal())).rejects.toThrow(/changed/)
    cleaned()
  })

  it('caps aggregate encoded memory', async () => {
    const { cleaned } = decoder({ pngBytes: TRACK_VIDEO_LIMITS.maxPngBytes / 2 + 1 })
    await expect(trackVideo(file, patch, signal())).rejects.toThrow(/48 MiB/)
    cleaned()
  })

  it('honours cancellation from the final progress callback', async () => {
    const { cleaned } = decoder()
    const controller = new AbortController()
    await expect(
      trackVideo(file, patch, controller.signal, (done, total) => {
        if (done === total) controller.abort()
      }),
    ).rejects.toMatchObject({ name: 'AbortError' })
    cleaned()
  })

  it('releases a stalled decoder when the deadline expires', async () => {
    vi.useFakeTimers()
    const { cleaned } = decoder({ stalled: true })
    const pending = expect(inspectTrackVideo(file, signal())).rejects.toThrow(/timed out/)
    await vi.advanceTimersByTimeAsync(60_001)
    await pending
    cleaned()
  })
})
