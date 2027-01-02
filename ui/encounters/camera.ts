import { playbackTime, videoPath } from './data'

// Work in a fixed preview grid so the threshold is relative to the frame, even
// for portrait clips. Never extrapolate a shopper's motion to the image corners.
const width = 128
const height = 96
const side = 10
type Shift = { x: number; y: number; dx: number; dy: number }

function difference(a: Uint8Array, b: Uint8Array, p: number, delta: number, limit: number) {
  let total = 0
  for (let row = 0; row < side; row++, p += width) {
    for (let i = p; i < p + side; i++) total += Math.abs(a[i] - b[i + delta])
    if (total >= limit) break
  }
  return total
}

// Keep well-matched patches that are substantially better than staying put.
// In particular, flat areas, compression noise and small shakes get no vote.
function match(a: Uint8Array, b: Uint8Array, x: number, y: number): Shift | undefined {
  const p = y * width + x
  const still = difference(a, b, p, 0, Infinity)
  if (still < 7 * side * side) return
  let sum = 0
  let squares = 0
  for (let row = 0; row < side; row++) {
    const start = p + row * width
    for (let i = start; i < start + side; i++) {
      sum += a[i]
      squares += a[i] ** 2
    }
  }
  const area = side * side
  if (squares / area - (sum / area) ** 2 < 10 ** 2) return
  let best = Math.min(16 * side * side, still * 0.55)
  let nearby = still
  let dx = 0
  let dy = 0
  for (let v = Math.max(-y, -24); v <= Math.min(height - side - y, 24); v++) {
    for (let u = Math.max(-x, -32); u <= Math.min(width - side - x, 32); u++) {
      const small = (u / width) ** 2 + (v / height) ** 2 <= 0.04 ** 2
      const cost = difference(a, b, p, v * width + u, small ? nearby : best)
      if (small) {
        nearby = Math.min(cost, nearby)
        if (!nearby) return
      }
      if (cost < best) {
        best = cost
        dx = u
        dy = v
      }
    }
  }
  if ((dx || dy) && best < nearby * 0.7) return { x, y, dx, dy }
}

export function sceneShift(first: Uint8Array, next: Uint8Array) {
  const shifts: Shift[] = []
  for (let y = 3; y < height - side; y += 16)
    for (let x = 3; x < width - side; x += 16) {
      const shift = match(first, next, x, y)
      if (shift) shifts.push(shift)
    }
  // Six similar displacements spread across the view. A moving hand or
  // package can supply many matches in one region without moving the shelf.
  return shifts.some((s) => {
    const group = shifts.filter((t) => Math.hypot(t.dx - s.dx, t.dy - s.dy) <= 2)
    if (group.length < 6) return false
    const xs = group.map((t) => t.x)
    const ys = group.map((t) => t.y)
    return (
      Math.max(...xs) - Math.min(...xs) >= width / 2 && Math.max(...ys) - Math.min(...ys) >= height / 3
    )
  })
}

// Recheck only flagged reports, including old ones. A separate decoder keeps
// the main player and the stored model responses untouched.
export function checkMovement(mediaId: string, duration: number, confirmed: () => void) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) return
  const video = document.createElement('video')
  video.muted = true
  video.playsInline = true
  video.preload = 'auto'
  let first: Uint8Array | undefined
  let shifts = 0
  let index = 0
  const last = Math.round((duration * 12) / 1000) - 1
  const stop = () => {
    video.onloadedmetadata = video.onseeked = video.onerror = null
    video.removeAttribute('src')
    video.load()
  }
  const advance = () => {
    if (index >= 12) return stop()
    const frame = Math.round((index++ * last) / 11)
    video.currentTime = playbackTime(Math.round((frame * 1000) / 12), duration)
  }
  video.onloadedmetadata = advance
  video.onerror = stop
  video.onseeked = () => {
    if (!video.videoWidth || !video.videoHeight) return stop()
    ctx.drawImage(video, 0, 0, width, height)
    const pixels = ctx.getImageData(0, 0, width, height).data
    const gray = new Uint8Array(width * height)
    for (let i = 0; i < gray.length; i++)
      gray[i] = (pixels[4 * i] + 2 * pixels[4 * i + 1] + pixels[4 * i + 2]) >> 2
    if (!first) first = gray
    else if (sceneShift(first, gray) && ++shifts >= 2) {
      stop()
      confirmed()
      return
    }
    advance()
  }
  video.src = videoPath(mediaId)
  return stop
}
