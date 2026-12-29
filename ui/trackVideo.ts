import { previewClip } from './actionSampler'
import { VisitSelection } from './visitSelection'
import {
  ProductTracker,
  selectProductFrames,
  type ProductObservation,
  type ProductPatch,
} from './productTrack'

export const TRACK_VIDEO_LIMITS = {
  minSeconds: 0.6,
  maxSeconds: 20,
  maxBytes: 100 * 1024 ** 2,
  maxLongEdge: 3840,
  maxShortEdge: 2160,
  analysisEdge: 320,
  samplesPerSecond: 12,
  maxPngBytes: 48 * 1024 ** 2,
} as const
export const TRACK_VIDEO_HINT =
  'Local MP4 or WebM · 0.6–20 s · up to 100 MiB · up to 3840 × 2160 in either orientation'

type ClipInfo = { width: number; height: number; durationSeconds: number }
export type TrackPreview = ClipInfo & { png: Blob; sharp?: Blob }
export type TrackSample = {
  requestedSeconds: number
  /** Presentation timestamp of the same decoded image used for measurement and PNG. */
  actualSeconds: number
  png: Blob
  /** Higher resolution from a second decode of a chosen image, never from enlargement. */
  sharp?: Blob
  observation: ProductObservation
}
export type TrackSession = ClipInfo & {
  samples: TrackSample[]
  /** Indices into samples, in time order. The decoder may skip other source frames. */
  selected: number[]
  renderScale?: number
}

const limits = TRACK_VIDEO_LIMITS
const unavailable = 'This browser cannot verify video frame timing.'
const decode = 'Choose a decodable local H.264 MP4 or WebM video.'
const timing =
  'Frame times could not be verified across this clip. Try a steady video at 12 fps or higher.'
const changed = 'The video dimensions or duration changed during sampling.'
const microsecond = 1 / 1_000_000
const step = 1 / limits.samplesPerSecond
const rounding = 0.001

function dimensions(w: number, h: number, edge: number = limits.analysisEdge) {
  if (!Number.isInteger(w) || !Number.isInteger(h) || Math.min(w, h) <= 0) throw Error(decode)
  if (Math.max(w, h) > limits.maxLongEdge || Math.min(w, h) > limits.maxShortEdge)
    throw Error('Choose a clip up to 3840 × 2160 in either orientation.')
  const scale = Math.min(1, edge / Math.max(w, h))
  const width = Math.round(w * scale)
  const height = Math.round(h * scale)
  if (Math.min(width, height) < 8) throw Error('The video is too narrow to select a product detail.')
  return { width, height }
}

type Captured = Omit<TrackSample, 'observation'> & { pixels: ImageData }
type Pixels = Pick<Captured, 'pixels' | 'actualSeconds' | 'requestedSeconds'>
type Grab = (request: number, previous: number, scale?: number, expected?: number) => Promise<Pixels>
type Capture = (
  requestedSeconds: number,
  previous: number,
  enlargement?: number,
  expected?: number,
) => Promise<Captured>

export function spaced(n: number) {
  const last = n - 1
  return [0, Math.round(last / 4), Math.round(last / 2), Math.round((last * 3) / 4), last]
}

/** Reserve uncompressed RGBA and PNG overhead for every additional image and
 * its verification copy. The encoded byte cap is applied independently. */
export function reviewScale(
  width: number,
  height: number,
  available: number,
  images: number,
  used: number,
) {
  const free = limits.maxPngBytes - used
  for (let s = Math.min(available, 4); s > 1; s--) {
    if (images * (4 * width * height * (s * s + 1) + 32768) <= free) return s
  }
  return 1
}

export async function identicalPNG(a: Blob, b: Blob) {
  if (a.size !== b.size) return false
  const x = new Uint8Array(await a.arrayBuffer()),
    y = new Uint8Array(await b.arrayBuffer())
  return x.length === y.length && x.every((v, i) => v === y[i])
}

/** A paused, muted decoder and bounded canvases. No playback or remote source. */
async function withVideo<T>(
  file: File,
  external: AbortSignal,
  read: (
    info: ClipInfo,
    capture: Capture,
    signal: AbortSignal,
    available: number,
    grab: Grab,
  ) => Promise<T>,
  edge: number = limits.analysisEdge,
): Promise<T> {
  const cancelled = () => new DOMException('Video sampling cancelled.', 'AbortError')
  if (external.aborted) throw cancelled()
  if (!(file instanceof File) || !file.size) throw Error('Choose a local MP4 or WebM file.')
  if (file.size > limits.maxBytes) throw Error('Choose a video no larger than 100 MiB.')
  if (typeof VideoFrame !== 'function') throw Error(unavailable)
  const run = new AbortController()
  const { signal } = run
  const abort = () => run.abort(cancelled())
  const video = document.createElement('video')
  video.muted = true
  video.playsInline = true
  video.preload = 'metadata'
  video.addEventListener('error', () => run.abort(Error(decode)), { signal })
  external.addEventListener('abort', abort, { once: true })
  const timer = setTimeout(
    () => run.abort(Error('Video sampling timed out. Try a shorter clip.')),
    60_000,
  )

  function wait<V>(start: (resolve: (value: V) => void, reject: (error: Error) => void) => void) {
    return new Promise<V>((resolve, reject) => {
      signal.throwIfAborted()
      const stop = () => reject(signal.reason)
      signal.addEventListener('abort', stop, { once: true })
      start((value) => {
        signal.removeEventListener('abort', stop)
        resolve(value)
      }, reject)
    })
  }

  let url: string | undefined
  try {
    // Verify the container signature before giving any bytes to a media element.
    const local = await wait<Blob>((done, fail) =>
      previewClip(file, signal).then(done, () => fail(Error(decode))),
    )
    const source = URL.createObjectURL(local)
    url = source
    await wait<Event>((done) => {
      video.addEventListener('loadedmetadata', done, { once: true, signal })
      video.src = source
    })
    const { videoWidth, videoHeight, duration: durationSeconds } = video
    if (
      !Number.isFinite(durationSeconds) ||
      durationSeconds < limits.minSeconds ||
      durationSeconds > limits.maxSeconds
    )
      throw Error('Choose a video between 0.6 and 20 seconds long.')
    const { width, height } = dimensions(videoWidth, videoHeight, edge)
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d', { alpha: false, willReadFrequently: true })
    if (!ctx) throw Error('This browser cannot prepare video images.')
    ctx.imageSmoothingQuality = 'high'
    let bytes = 0
    let coded: { width: number; height: number } | undefined

    const encode = async (source: HTMLCanvasElement) => {
      const blob = await wait<Blob>((done, fail) => {
        source.toBlob((b) => {
          if (b?.type === 'image/png' && b.size) done(b)
          else fail(Error('This browser could not encode a PNG image.'))
        }, 'image/png')
      })
      bytes += blob.size
      if (bytes > limits.maxPngBytes)
        throw Error('The sampled images exceed 48 MiB. Try a shorter clip.')
      return blob
    }
    const available = Math.max(
      1,
      Math.min(4, Math.floor(videoWidth / width), Math.floor(videoHeight / height)),
    )
    let detail: HTMLCanvasElement | undefined
    const grab: Grab = async (requestedSeconds, previous, scale = 1, expected) => {
      const first = requestedSeconds === 0
      const end = requestedSeconds === durationSeconds - microsecond
      // A seek can briefly expose the previous picture. Re-seek within the
      // target's window, accepting only the timestamp on the actual VideoFrame.
      const tolerance = first ? rounding : (end ? step : step / 2) + rounding
      // At 12–24 fps the preceding picture may be too early. Keep two chances
      // to read the next one inside the same half-step time window.
      // Once the timestamp is known, re-seek just inside that exact frame.
      // Moving half a step ahead could skip it entirely at 30 or 60 fps.
      const offsets =
        expected !== undefined
          ? [0.00025, 0.0005, 0.00075].map((delta) => expected - requestedSeconds + delta)
          : first
            ? [microsecond, 0.00025, 0.0005]
            : end
              ? [0, -0.00025, -0.0005]
              : [rounding, step / 2 - rounding, step / 2 - microsecond]
      for (const [attempt, offset] of offsets.entries()) {
        // An immediate retry can observe the same stale compositor frame,
        // especially when seeking to the final WebM keyframe.
        if (attempt) await wait<void>((done) => setTimeout(done, 16 * attempt))
        const seekSeconds = Math.min(durationSeconds - microsecond, requestedSeconds + offset)
        await wait<Event>((done) => {
          video.addEventListener('seeked', done, { once: true, signal })
          video.currentTime = seekSeconds
        })
        if (
          video.videoWidth !== videoWidth ||
          video.videoHeight !== videoHeight ||
          video.duration !== durationSeconds
        )
          throw Error(changed)
        if (video.seeking || video.readyState < 2) continue
        let frame: VideoFrame
        try {
          frame = new VideoFrame(video)
        } catch {
          continue
        }
        let actualSeconds: number
        try {
          if (!coded) {
            dimensions(frame.codedWidth, frame.codedHeight)
            coded = { width: frame.codedWidth, height: frame.codedHeight }
          }
          if (
            frame.displayWidth !== videoWidth ||
            frame.displayHeight !== videoHeight ||
            frame.codedWidth !== coded.width ||
            frame.codedHeight !== coded.height
          )
            throw Error(changed)
          const timestamp = frame.timestamp
          actualSeconds = timestamp / 1_000_000
          if (
            !Number.isSafeInteger(timestamp) ||
            actualSeconds < 0 ||
            actualSeconds >= durationSeconds ||
            actualSeconds <= previous ||
            (expected !== undefined && expected !== actualSeconds) ||
            Math.abs(actualSeconds - requestedSeconds) > tolerance ||
            actualSeconds > seekSeconds + rounding ||
            (frame.duration !== null &&
              (!Number.isSafeInteger(frame.duration) ||
                frame.duration <= 0 ||
                (timestamp + frame.duration) / 1_000_000 + rounding < seekSeconds))
          )
            continue
          ctx.drawImage(frame, 0, 0, width, height)
          if (scale > 1) {
            if (!detail) {
              detail = document.createElement('canvas')
              detail.width = width * scale
              detail.height = height * scale
            }
            const large = detail.getContext('2d', { alpha: false, willReadFrequently: true })
            if (!large) throw Error('This browser could not prepare the review picture.')
            large.imageSmoothingQuality = 'high'
            large.drawImage(frame, 0, 0, detail.width, detail.height)
          }
        } finally {
          frame.close()
        }
        const pixels = ctx.getImageData(0, 0, width, height)
        return { requestedSeconds, actualSeconds, pixels }
      }
      throw Error(timing)
    }

    const capture: Capture = async (requestedSeconds, previous, scale = 1, expected) => {
      const sample = await grab(requestedSeconds, previous, scale, expected)
      const png = await encode(canvas)
      const sharp = scale > 1 && detail ? await encode(detail) : undefined
      return { ...sample, png, sharp }
    }
    const result = await read({ width, height, durationSeconds }, capture, signal, available, grab)
    signal.throwIfAborted()
    return result
  } finally {
    clearTimeout(timer)
    external.removeEventListener('abort', abort)
    run.abort()
    video.pause()
    video.removeAttribute('src')
    video.load()
    if (url) URL.revokeObjectURL(url)
  }
}

/** Read a short local clip. Use the measured timestamp to verify the same frame on a second pass. */
export function withCustomerFrames<T>(
  file: File,
  external: AbortSignal,
  read: (
    info: ClipInfo,
    grab: (time: number, prior: number, expected?: number) => Promise<Pixels>,
    signal: AbortSignal,
  ) => Promise<T>,
): Promise<T> {
  return withVideo(
    file,
    external,
    (info, _capture, signal, _available, grab) =>
      read(info, (time, prior, expected) => grab(time, prior, 1, expected), signal),
    1280,
  )
}

// Seek the interior samples on a fixed 12 Hz grid. Stretching that grid to
// the final presentation time can put seeks within a fraction of a millisecond
// of the next frame. The last interval can be half a step shorter or longer.
export function visitTimes(first: number, last: number) {
  const intervals = Math.round((last - first) * limits.samplesPerSecond)
  if (
    !Number.isFinite(intervals) ||
    intervals < 4 ||
    intervals > limits.maxSeconds * limits.samplesPerSecond
  )
    throw Error(timing)
  return Array.from({ length: intervals + 1 }, (_, i) => (i === intervals ? last : first + i * step))
}

/** A time-indexed contact sheet for one visit. The picker never stores a video. */
export function scanVisit(file: File, signal: AbortSignal, progress?: (fraction: number) => void) {
  return withVideo(file, signal, async (info, capture, run) => {
    const first = await capture(0, -1)
    const last = await capture(info.durationSeconds - microsecond, first.actualSeconds)
    const times = visitTimes(first.actualSeconds, last.actualSeconds)
    const intervals = times.length - 1
    const picker = new VisitSelection()
    const samples: Pick<TrackSample, 'actualSeconds' | 'requestedSeconds' | 'png'>[] = []
    for (let i = 0; i <= intervals; i++) {
      run.throwIfAborted()
      const previous = samples.at(-1)?.actualSeconds ?? -1
      const { pixels, png, actualSeconds, requestedSeconds } =
        i === 0 ? first : i === intervals ? last : await capture(times[i], previous)
      if (i && (actualSeconds <= previous || actualSeconds - previous > 2 * step + 2 * rounding))
        throw Error(timing)
      picker.observe(pixels, actualSeconds)
      samples.push({ png, actualSeconds, requestedSeconds })
      progress?.(samples.length / (intervals + 1))
    }
    return { ...info, samples, ...picker.finish() }
  })
}

export async function inspectTrackVideo(
  file: File,
  signal: AbortSignal,
  review = false,
): Promise<TrackPreview> {
  return withVideo(file, signal, async (info, capture, _, available) => {
    const { png, sharp } = await capture(0, -1, review ? available : 1)
    return { ...info, png, sharp }
  })
}

export async function trackVideo(
  file: File,
  patch: ProductPatch,
  signal: AbortSignal,
  progress?: (done: number, total: number) => void,
  review = false,
): Promise<TrackSession> {
  const tracker = new ProductTracker(patch)
  return withVideo(file, signal, async (info, capture, run, available) => {
    // Probe both endpoints first so the final requested interval never asks for
    // a second copy of a held last frame. Measure the images in time order.
    const first = await capture(0, -1)
    const last = await capture(info.durationSeconds - microsecond, first.actualSeconds)
    const span = last.actualSeconds - first.actualSeconds
    const intervals = Math.round(span * limits.samplesPerSecond)
    if (intervals < 4 || intervals > limits.samplesPerSecond * limits.maxSeconds) throw Error(timing)
    const samples: TrackSample[] = []
    for (let i = 0; i <= intervals; i++) {
      run.throwIfAborted()
      const previous = samples.at(-1)?.actualSeconds ?? -1
      const { requestedSeconds, actualSeconds, pixels, png } =
        i === 0
          ? first
          : i === intervals
            ? last
            : await capture(first.actualSeconds + (i * span) / intervals, previous)
      if (i && (actualSeconds <= previous || actualSeconds - previous > 2 * step + 2 * rounding))
        throw Error(timing)
      const observation = tracker.observe(pixels)
      samples.push({ requestedSeconds, actualSeconds, png, observation })
      progress?.(samples.length, intervals + 1)
    }
    const selected = selectProductFrames(samples.map((s) => s.observation))
    const indices = new Set([...selected, ...spaced(samples.length)])
    const gap = samples.findIndex((s) => s.observation.status !== 'observed')
    if (gap >= 0) indices.add(gap)
    const renderScale =
      review && samples[0].observation.status === 'observed'
        ? reviewScale(
            info.width,
            info.height,
            available,
            indices.size,
            samples.reduce((n, s) => n + s.png.size, 0),
          )
        : 1
    if (renderScale > 1) {
      for (const i of [...indices].sort((a, b) => a - b)) {
        run.throwIfAborted()
        const s = samples[i]
        const large = await capture(
          s.requestedSeconds,
          samples[i - 1]?.actualSeconds ?? -1,
          renderScale,
          s.actualSeconds,
        )
        if (!large.sharp || !(await identicalPNG(s.png, large.png)))
          throw Error('The source image changed during review. Try the clip again.')
        s.sharp = large.sharp
      }
    }
    return { ...info, samples, selected, renderScale }
  })
}
