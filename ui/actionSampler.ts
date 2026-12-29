/** Local video in, five verified PNGs out. The caller owns the independent preview element. */
export const ACTION_OFFSETS = [-8 / 30, -4 / 30, 0, 4 / 30, 8 / 30] as const

export type ActionFrame = {
  requestedSeconds: number
  /** The presentation timestamp of the decoded image, not the player's seek position. */
  actualSeconds: number
  png: Blob
}

export type ActionSample = {
  middleSeconds: number
  durationSeconds: number
  width: number
  height: number
  frames: ActionFrame[]
}

export type ActionSampleOptions = { signal?: AbortSignal; timeoutMs?: number }

const unavailable = 'This browser cannot verify frame timing. Choose five ordered pictures instead.'
const timing =
  'The video could not supply five distinct frames at these times. Try a higher frame rate or five ordered pictures.'
const decode = 'This video could not be decoded. Try a local H.264 MP4, WebM or five ordered pictures.'
const boundary = 'Choose a middle time with at least 0.267 seconds of video on each side.'

// A frame must lie within half a sampling step of its target. The extra millisecond
// allows for container timestamp rounding (e.g. 30 fps stored in milliseconds).
const windowSeconds = 2 / 30 + 0.001

function verifiedMime(header: Uint8Array) {
  if (String.fromCharCode(...header.slice(4, 8)) === 'ftyp') return 'video/mp4'
  if ([0x1a, 0x45, 0xdf, 0xa3].every((v, i) => header[i] === v)) return 'video/webm'
  throw new Error(decode)
}

/** Check the container before giving the native, local preview a source. */
export async function previewClip(file: File, signal: AbortSignal) {
  const header = new Uint8Array(await file.slice(0, 12).arrayBuffer())
  signal.throwIfAborted()
  return file.slice(0, file.size, verifiedMime(header))
}

function dimensions(video: HTMLVideoElement) {
  const { videoWidth: w, videoHeight: h } = video
  if (!w || !h) throw new Error(decode)
  const scale = Math.min(1, 1280 / Math.max(w, h))
  return { width: Math.max(1, Math.round(w * scale)), height: Math.max(1, Math.round(h * scale)) }
}

function drawFrame(
  video: HTMLVideoElement,
  ctx: CanvasRenderingContext2D,
  requested: number,
  previous: number,
) {
  // Snapshot pixels and timestamp together. currentTime is just the requested
  // position and a paused seek can race a stale compositor callback.
  let frame: VideoFrame
  try {
    frame = new VideoFrame(video)
  } catch {
    throw new Error(unavailable)
  }
  try {
    const actual = frame.timestamp / 1_000_000
    if (
      !Number.isSafeInteger(frame.timestamp) ||
      actual < 0 ||
      actual >= video.duration ||
      actual <= previous ||
      Math.abs(actual - requested) > windowSeconds
    )
      throw new Error(timing)
    ctx.drawImage(frame, 0, 0, ctx.canvas.width, ctx.canvas.height)
    return actual
  } finally {
    frame.close()
  }
}

/** A private, paused decoder. No preview seeks, playback, remote sources or uploads. */
export async function sampleActionFrames(
  file: File,
  middleSeconds: number,
  { signal: external, timeoutMs = 20_000 }: ActionSampleOptions = {},
): Promise<ActionSample> {
  const cancelled = () => new DOMException('Frame sampling cancelled.', 'AbortError')
  if (external?.aborted) throw cancelled()
  if (!(file instanceof File) || !file.size) throw new Error('Choose a local MP4 or WebM video.')
  if (!Number.isFinite(middleSeconds) || middleSeconds < ACTION_OFFSETS[4]) throw new Error(boundary)
  if (!Number.isFinite(timeoutMs) || timeoutMs < 1 || timeoutMs > 2_147_483_647) {
    throw new Error('Choose a positive sampling timeout in milliseconds.')
  }
  if (typeof VideoFrame !== 'function') throw new Error(unavailable)

  const video = document.createElement('video')
  video.preload = 'auto'
  video.muted = true
  video.playsInline = true
  const run = new AbortController()
  const { signal } = run
  const abort = () => run.abort(cancelled())
  external?.addEventListener('abort', abort, { once: true })
  const timer = setTimeout(
    () => run.abort(new Error('Frame sampling timed out. Try a shorter local clip.')),
    timeoutMs,
  )
  video.addEventListener('error', () => run.abort(new Error(decode)), { signal })

  // The same deadline and abort path cover file reads, decoder events and PNG encoding.
  function wait<T>(start: (done: (value: T) => void, fail: (error: Error) => void) => void) {
    return new Promise<T>((resolve, reject) => {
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
    // Reject playlists and mislabeled text before invoking a native media handler.
    const header = new Uint8Array(
      await wait<ArrayBuffer>((done, fail) => file.slice(0, 12).arrayBuffer().then(done, fail)),
    )
    const source = URL.createObjectURL(file.slice(0, file.size, verifiedMime(header)))
    url = source
    await wait<Event>((done) => {
      video.addEventListener('loadeddata', done, { once: true, signal })
      video.src = source
    })
    const durationSeconds = video.duration
    if (!Number.isFinite(durationSeconds) || durationSeconds <= 0) throw new Error(decode)
    if (middleSeconds + ACTION_OFFSETS[4] >= durationSeconds) throw new Error(boundary)
    const { width, height } = dimensions(video)
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d', { alpha: false, willReadFrequently: true })
    if (!ctx) throw new Error('This browser cannot prepare PNG images.')
    ctx.imageSmoothingQuality = 'high'

    const frames: ActionFrame[] = []
    const seen: Uint32Array[] = []
    for (const offset of ACTION_OFFSETS) {
      const requestedSeconds = middleSeconds + offset
      if (requestedSeconds > 0) {
        await wait<Event>((done) => {
          video.addEventListener('seeked', done, { once: true, signal })
          // Round up to a decoder microsecond so an exact 30 fps boundary
          // cannot get truncated into the preceding frame.
          video.currentTime = Math.min(
            durationSeconds,
            Math.ceil(requestedSeconds * 1_000_000) / 1_000_000,
          )
        })
      }
      const size = dimensions(video)
      if (video.seeking || video.readyState < 2 || size.width !== width || size.height !== height)
        throw new Error(decode)
      const actualSeconds = drawFrame(video, ctx, requestedSeconds, frames.at(-1)?.actualSeconds ?? -1)

      // Distinct PTS alone cannot reveal a freeze or repeated encoded pictures.
      const pixels = new Uint32Array(ctx.getImageData(0, 0, width, height).data.buffer)
      if (seen.some((previous) => previous.every((value, i) => pixels[i] === value))) {
        throw new Error(
          'Two sampled pictures are identical. A still subject or a repeated video frame can cause this. No action was recorded. Try a different time.',
        )
      }
      seen.push(pixels)
      const png = await wait<Blob>((done, fail) => {
        canvas.toBlob((blob) => {
          if (blob?.type === 'image/png' && blob.size > 0) done(blob)
          else fail(new Error('This browser could not encode a PNG image.'))
        }, 'image/png')
      })
      frames.push({ requestedSeconds, actualSeconds, png })
    }
    return { middleSeconds, durationSeconds, width, height, frames }
  } finally {
    clearTimeout(timer)
    external?.removeEventListener('abort', abort)
    run.abort()
    video.pause()
    video.removeAttribute('src')
    video.load()
    if (url) URL.revokeObjectURL(url)
  }
}
