/** A timing aid for a short fixed-camera clip. The indices carry no action labels. */
export type VisitProposal = {
  indices: number[]
  warning: 'too-short' | 'low-motion' | 'unstable' | null
}

type Pixels = Pick<ImageData, 'width' | 'height' | 'data'>
type Sample = { seconds: number; change: number; departure: number; broad: boolean }

// Compare opposite blocks of an at-most 40 × 40 grid. Only their signed
// contrasts survive this call. An additive exposure shift cancels in each pair.
function describe({ width, height, data }: Pixels) {
  const block = Math.max(2, Math.ceil(Math.max(width, height) / 40))
  const stride = Math.ceil(block / 8)
  const blocks = Math.ceil(width / block) * Math.ceil(height / block)
  const contrasts = new Int16Array(3 * Math.floor(blocks / 2))
  let cell = 0
  for (let y = 0; y < height; y += block) {
    for (let x = 0; x < width; x += block, cell++) {
      const opposite = blocks - 1 - cell
      if (cell === opposite) continue
      const p = 3 * Math.min(cell, opposite)
      const sign = cell < opposite ? 1 : -1
      let r = 0,
        g = 0,
        b = 0,
        count = 0
      for (let j = y; j < Math.min(height, y + block); j += stride) {
        for (let i = x; i < Math.min(width, x + block); i += stride) {
          const k = 4 * (width * j + i)
          r += data[k]
          g += data[k + 1]
          b += data[k + 2]
          count++
        }
      }
      contrasts[p] += sign * Math.round(r / count)
      contrasts[p + 1] += sign * Math.round(g / count)
      contrasts[p + 2] += sign * Math.round(b / count)
    }
  }
  return contrasts
}

function difference(current: Int16Array, prior: Int16Array) {
  const pairs = current.length / 3
  let energy = 0,
    active = 0
  for (let i = 0; i < current.length; i += 3) {
    const value = Math.max(
      Math.abs(current[i] - prior[i]),
      Math.abs(current[i + 1] - prior[i + 1]),
      Math.abs(current[i + 2] - prior[i + 2]),
    )
    // Ignore small fluctuations and cap each pair's contribution.
    energy += Math.min(1, Math.max(0, value - 4) / 32)
    if (value >= 6) active++
  }
  return { change: energy / (2 * pairs), broad: active / pairs > 0.25 }
}

function median(values: number[]) {
  values.sort((a, b) => a - b)
  return values[Math.floor(values.length / 2)]
}

function minimum(start: number, end: number, cost: (i: number) => number) {
  // For a flat pause, take its middle rather than an edge near motion.
  let left = start,
    right = start,
    best = cost(start)
  for (let i = start + 1; i <= end; i++) {
    const value = cost(i)
    if (value < best) {
      best = value
      left = right = i
    } else if (i === right + 1 && value === best) right = i
  }
  return Math.round((left + right) / 2)
}

function spread(samples: Sample[], warning: VisitProposal['warning']): VisitProposal {
  const last = samples.length - 1
  if (last < 5) return { indices: samples.map((_, i) => i), warning }
  const start = samples[0].seconds
  const step = (samples[last].seconds - start) / 4
  const indices = [0]
  for (let k = 1; k <= 3; k++) {
    const target = start + k * step
    indices.push(
      minimum(indices[k - 1] + 1, last - (4 - k), (i) => Math.abs(samples[i].seconds - target)),
    )
  }
  return { indices: [...indices, last], warning }
}

function select(samples: Sample[]): VisitProposal {
  const last = samples.length - 1
  if (last < 6) return spread(samples, 'too-short')
  const broad = samples.filter((s) => s.broad).length
  if (broad >= last / 5) return spread(samples, 'unstable')
  const intervals = samples.slice(1).map((s, i) => s.seconds - samples[i].seconds)
  const step = median([...intervals])
  const speed = samples.map((s, i) => (!i || s.broad ? 0 : (s.change * step) / intervals[i - 1]))
  // A one-frame obstruction makes two large consecutive differences. A
  // five-sample median needs at least three supporting transitions.
  const motion = speed.map((_, i) =>
    median([speed[i - 2] ?? 0, speed[i - 1] ?? 0, speed[i], speed[i + 1] ?? 0, speed[i + 2] ?? 0]),
  )
  const peak = Math.max(...motion)
  if (peak < 0.001) return spread(samples, 'low-motion')
  // A brief camera bump or large, isolated obstruction may have little
  // integrated motion but still spoil the exact image selected for review.
  const transient = (i: number) =>
    samples[i].broad || (speed[i] > peak * 2 && speed[i + 1] > peak * 2) ? 1 : 0

  // Integrate motion above the clip's background level. A sustained change
  // has weight even if the entire clip lacks a quiet period.
  const baseline = [...motion].sort((a, b) => a - b)[Math.floor(last / 5)]
  const floor = Math.max(peak * 0.1, Math.min(peak * 0.5, baseline * 1.5))
  let total = 0
  const mass = motion.map((value, i) => {
    if (i) total += Math.max(0, value - floor) * intervals[i - 1]
    return total
  })
  const progress = mass.map((value) => value / total)
  const busy = (i: number) => Math.max(motion[i], motion[i + 1]) / peak
  const departure = samples.map((s, i) =>
    median([
      samples[i - 1]?.departure ?? s.departure,
      s.departure,
      samples[i + 1]?.departure ?? s.departure,
    ]),
  )
  const largest = Math.max(0.001, ...departure)

  // Anchor the lead-in just before sustained movement. Prefer an interior
  // pause and a later visible departure from the opening state. All targets
  // are in cumulative movement, independent of where the activity occurs.
  let before = Math.min(last - 4, progress.findIndex((p) => p >= 0.03) - 1)
  while (before > 0 && (motion[before] > floor || transient(before))) before--
  const near = minimum(
    before + 2,
    last - 2,
    (i) => transient(i) + Math.abs(progress[i] - 0.4) + 0.18 * busy(i),
  )
  const approach = minimum(
    before + 1,
    near - 1,
    (i) => transient(i) + Math.abs(progress[i] - (progress[before] + progress[near]) / 2),
  )
  const later = minimum(
    near + 1,
    last - 1,
    (i) =>
      transient(i) +
      Math.abs(progress[i] - (progress[near] + 1) / 2) +
      0.14 * busy(i) -
      (0.14 * departure[i]) / largest,
  )
  return { indices: [before, approach, near, later, last], warning: null }
}

/** Supply decoded samples in presentation order. The caller may immediately
 * reuse each RGBA buffer. finish() releases the two temporary descriptors. */
export class VisitMoments {
  private width = 0
  private height = 0
  private first?: Int16Array
  private previous?: Int16Array
  private samples: Sample[] = []
  private finished = false

  observe(frame: Pixels, seconds: number) {
    if (this.finished) throw Error('This clip has already been measured.')
    const { width, height, data } = frame
    if (
      !Number.isInteger(width) ||
      !Number.isInteger(height) ||
      Math.min(width, height) < 8 ||
      data.length !== 4 * width * height ||
      (this.previous && (this.width !== width || this.height !== height))
    )
      throw Error('Use RGBA samples of the same dimensions.')
    if (!Number.isFinite(seconds) || seconds < 0 || seconds <= (this.samples.at(-1)?.seconds ?? -1))
      throw Error('Supply strictly increasing presentation times in seconds.')
    this.width = width
    this.height = height
    const current = describe(frame)
    const delta = this.previous ? difference(current, this.previous) : { change: 0, broad: false }
    const departure = this.first ? difference(current, this.first).change : 0
    this.samples.push({ seconds, departure, ...delta })
    this.first ??= current
    this.previous = current
  }

  finish(): VisitProposal {
    this.finished = true
    this.first = this.previous = undefined
    return select(this.samples)
  }
}
