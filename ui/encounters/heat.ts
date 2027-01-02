import type { Sample } from './data'

// Same kernel, accumulation and palette across both providers. A lone sample is cyan,
// two overlapping centers become yellow, and a cluster of three or more is red.
const palette = [
  [0, 56, 83, 255, 0],
  [0.24, 37, 119, 255, 81],
  [0.8, 19, 233, 245, 163],
  [1.2, 54, 246, 169, 182],
  [1.85, 255, 232, 54, 212],
  [2.4, 255, 120, 26, 221],
  [3, 251, 45, 62, 232],
]
function color(value: number) {
  for (let i = 1; i < palette.length; i++) {
    const before = palette[i - 1],
      after = palette[i]
    if (value > after[0]) continue
    const f = (value - before[0]) / (after[0] - before[0])
    return after.slice(1).map((end, c) => Math.round(before[c + 1] + (end - before[c + 1]) * f))
  }
  return palette.at(-1)!.slice(1)
}
const colors = Array.from({ length: 301 }, (_, i) => color(i / 100))
export function heatPixels(width: number, height: number, gaze: Sample[], includeInferred = true) {
  const field = new Float32Array(width * height)
  // A longer schedule must not turn every brief glance red. Keep missing frames
  // in the denominator so weak coverage cannot inflate the remaining points.
  const weight = 12 / Math.max(12, gaze.length)
  const sigma = Math.min(width, height) * 0.048,
    reach = Math.ceil(3 * sigma)
  for (const s of gaze) {
    if (!includeInferred && s.basis === 'inferred') continue
    if (s.state !== 'target' || s.x === null || s.y === null) continue
    const cx = s.x * (width - 1),
      cy = s.y * (height - 1)
    for (let y = Math.max(0, Math.floor(cy) - reach); y <= Math.min(height - 1, cy + reach); y++) {
      for (let x = Math.max(0, Math.floor(cx) - reach); x <= Math.min(width - 1, cx + reach); x++) {
        const distance = (x - cx) ** 2 + (y - cy) ** 2
        field[y * width + x] += weight * Math.exp(-distance / (2 * sigma * sigma))
      }
    }
  }
  const pixels = new Uint8ClampedArray(width * height * 4)
  for (let i = 0; i < field.length; i++) {
    const index = Math.min(300, Math.round(field[i] * 100))
    if (index > 0) pixels.set(colors[index], 4 * i)
  }
  return pixels
}
