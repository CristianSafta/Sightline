/** Top left and size of one visible shelf label or product print, as frame fractions. */
export type ProductPatch = { x: number; y: number; width: number; height: number }
/** Packed RGB or RGBA in row order. Canvas ImageData can be passed directly. */
export type ProductFrame = { width: number; height: number; data: Uint8Array | Uint8ClampedArray }

type Gap = 'untextured' | 'ambiguous' | 'missing'
/** Centre and displacement from the first observation, in fractions of the frame.
 * Confidence measures RGB match quality in [0, 1] without probability calibration. */
export type ProductObservation =
  | { status: 'observed'; x: number; y: number; dx: number; dy: number; confidence: number }
  | { status: Gap; x: null; y: null; dx: null; dy: null; confidence: 0 }

function gap(status: Gap): ProductObservation {
  return { status, x: null, y: null, dx: null, dy: null, confidence: 0 }
}

function template(frame: ProductFrame, patch: ProductPatch, channels: number) {
  const { width, height, data } = frame
  const left = Math.round(patch.x * width)
  const top = Math.round(patch.y * height)
  const w = Math.round((patch.x + patch.width) * width) - left
  const h = Math.round((patch.y + patch.height) * height) - top
  if (w < 8 || h < 8) throw Error('Choose a product detail at least 8 × 8 pixels in the analysis frame.')

  // Up to 256 regularly spaced samples. Retain only the original print, never a
  // previous frame or an updated template that could drift onto a moving cover.
  const cols = Math.min(16, w)
  const rows = Math.min(16, h)
  const count = cols * rows
  // Try modest changes of apparent size around the same pixel centre. A
  // two-pixel change is too coarse on a small print, so keep its size fixed.
  const scales = Math.min(w, h) < 16 ? [0] : [0, 1, -1]
  const grids = scales.map((sign) => {
    const padX = sign * Math.round(w / 20)
    const padY = sign * Math.round(h / 20)
    const offsets = new Int32Array(count)
    for (let i = 0; i < count; i++) {
      const x = Math.floor((((i % cols) + 0.5) * (w + 2 * padX)) / cols) - padX
      const y = Math.floor(((Math.floor(i / cols) + 0.5) * (h + 2 * padY)) / rows) - padY
      offsets[i] = y * width + x
    }
    return { offsets, padX, padY }
  })
  const rgb = new Float64Array(count * 3)
  const means = [0, 0, 0]
  for (let i = 0; i < count; i++) {
    const k = (top * width + left + grids[0].offsets[i]) * channels
    for (let c = 0; c < 3; c++) {
      rgb[3 * i + c] = data[k + c]
      means[c] += data[k + c] / count
    }
  }
  let energy = 0
  for (let i = 0; i < rgb.length; i++) {
    rgb[i] -= means[i % 3]
    energy += rgb[i] * rgb[i]
  }
  const radius = Math.max(12, Math.round(Math.max(width, height) / 8))
  const scores = new Float32Array((2 * radius + 1) ** 2)
  return { width, height, left, top, w, h, count, grids, rgb, means, energy, radius, scores }
}

type Template = ReturnType<typeof template>

// Concordance of the RGB patterns around their per-channel means. Different
// contrast and a large colour shift both reduce the score, even for similar type.
function scoreAt(
  t: Template,
  offsets: Int32Array,
  data: ProductFrame['data'],
  channels: number,
  start: number,
) {
  let red = 0,
    green = 0,
    blue = 0,
    squares = 0,
    dot = 0
  for (let i = 0; i < t.count; i++) {
    const k = (start + offsets[i]) * channels
    const r = data[k],
      g = data[k + 1],
      b = data[k + 2]
    red += r
    green += g
    blue += b
    squares += r * r + g * g + b * b
    dot += r * t.rgb[3 * i] + g * t.rgb[3 * i + 1] + b * t.rgb[3 * i + 2]
  }
  const energy = squares - (red * red + green * green + blue * blue) / t.count
  const shift =
    (red / t.count - t.means[0]) ** 2 +
    (green / t.count - t.means[1]) ** 2 +
    (blue / t.count - t.means[2]) ** 2
  return (2 * dot) / (t.energy + energy + 0.5 * t.count * shift)
}

/** Start a new tracker for each fixed-camera clip or selection. Supply frames in
 * time order. A flat or ambiguous first print requires a new selection. */
export class ProductTracker {
  private readonly patch: ProductPatch
  private model?: Template
  private left = 0
  private top = 0
  private rejected?: Gap

  constructor(patch: ProductPatch) {
    const { x, y, width, height } = patch
    if (!(x >= 0 && y >= 0 && width > 0 && height > 0 && x + width <= 1 && y + height <= 1))
      throw Error('Choose a rectangle inside the first frame.')
    this.patch = { ...patch }
  }

  observe(frame: ProductFrame): ProductObservation {
    const { width, height, data } = frame
    const channels = data.length / (width * height)
    if (
      !Number.isInteger(width) ||
      !Number.isInteger(height) ||
      Math.min(width, height) < 8 ||
      Math.max(width, height) > 480 ||
      (channels !== 3 && channels !== 4)
    )
      throw Error('Supply a small RGB or RGBA frame with each side between 8 and 480 pixels.')
    const first = !this.model
    if (!this.model) {
      this.model = template(frame, this.patch, channels)
      this.left = this.model.left
      this.top = this.model.top
      if (this.model.energy < this.model.count * 3 * 10 ** 2) this.rejected = 'untextured'
    }
    const t = this.model
    if (width !== t.width || height !== t.height) throw Error('The analysis frame size changed.')
    if (this.rejected) return gap(this.rejected)

    // Search only near the last *observed* centre. A gap never moves or expands
    // this window. All comparisons require the entire rectangle to be in frame.
    const x0 = Math.max(0, this.left - t.radius)
    const x1 = Math.min(width - t.w, this.left + t.radius)
    const y0 = Math.max(0, this.top - t.radius)
    const y1 = Math.min(height - t.h, this.top + t.radius)
    // The operator supplies the first location. Check it for competing prints
    // without letting a locally tied score shift the origin.
    let best = first ? 1 : 0,
      left = this.left,
      top = this.top
    t.scores.fill(0)
    for (const { offsets, padX, padY } of t.grids) {
      const xmax = Math.min(x1, width - t.w - padX)
      const ymax = Math.min(y1, height - t.h - padY)
      for (let y = Math.max(y0, padY); y <= ymax; y++) {
        for (let x = Math.max(x0, padX); x <= xmax; x++) {
          const score = scoreAt(t, offsets, data, channels, y * width + x)
          const index = (y - y0) * (x1 - x0 + 1) + x - x0
          if (score > t.scores[index]) t.scores[index] = score
          if (!first && score > best) {
            best = score
            left = x
            top = y
          }
        }
      }
    }
    if (best < 0.72) return gap('missing')

    // Ignore neighbouring samples of this peak. A second comparable peak at
    // a different location makes the choice unsafe, even if one is closer.
    let n = 0
    for (let y = y0; y <= y1; y++) {
      for (let x = x0; x <= x1; x++) {
        if (
          t.scores[n++] >= best - 0.07 &&
          (Math.abs(x - left) >= t.w / 2 || Math.abs(y - top) >= t.h / 2)
        ) {
          if (first) this.rejected = 'ambiguous'
          return gap('ambiguous')
        }
      }
    }
    this.left = left
    this.top = top
    return {
      status: 'observed',
      x: (left + t.w / 2) / width,
      y: (top + t.h / 2) / height,
      dx: (left - t.left) / width,
      dy: (top - t.top) / height,
      confidence: Math.min(1, best),
    }
  }
}

/** Return five distinct indices into the supplied observations, in source order.
 * Endpoints, peak observed displacement and a representative gap take priority. */
export function selectProductFrames(samples: readonly ProductObservation[]): number[] {
  const last = samples.length - 1
  if (last < 4) throw Error('At least five samples are required.')
  const chosen = [0, last]
  // If the last sample is already the farthest point, keep the interior
  // budget for the path leading up to it.
  const end = samples[last]
  let peak = 0,
    distance = end.status === 'observed' ? Math.hypot(end.dx, end.dy) : 0,
    run = 0,
    longest = 0,
    middle = 0
  for (let i = 1; i < last; i++) {
    const s = samples[i]
    if (s.status === 'observed') {
      run = 0
      const d = Math.hypot(s.dx, s.dy)
      if (d > distance) {
        peak = i
        distance = d
      }
    } else if (++run > longest) {
      longest = run
      middle = i - Math.floor(run / 2)
    }
  }
  if (peak) chosen.push(peak)
  if (middle) chosen.push(middle)

  // Spread remaining choices in time, preferring observed positions that
  // haven't yet been represented. With no motion, this is temporal spacing.
  while (chosen.length < 5) {
    let best = -1,
      next = 0
    for (let i = 1; i < last; i++) {
      if (chosen.includes(i)) continue
      const s = samples[i]
      let time = last,
        space = distance
      for (const j of chosen) {
        time = Math.min(time, Math.abs(i - j))
        const other = samples[j]
        if (s.status === 'observed' && other.status === 'observed')
          space = Math.min(space, Math.hypot(s.dx - other.dx, s.dy - other.dy))
      }
      const score = s.status === 'observed' ? time * (distance ? 1 + space / distance : 1) : time / last
      if (score > best) {
        best = score
        next = i
      }
    }
    chosen.push(next)
  }
  return chosen.sort((a, b) => a - b)
}
