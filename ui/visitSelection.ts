import { VisitMoments, type VisitProposal } from './visitMoments'

type Pixels = Pick<ImageData, 'width' | 'height' | 'data'>

// A compact appearance for each instant. Subtract the per-channel mean of
// the tiles so an additive exposure change does not look like a new pose.
function appearance({ data, width, height }: Pixels) {
  const side = Math.max(2, Math.ceil(Math.max(width, height) / 32))
  const n = Math.ceil(width / side) * Math.ceil(height / side)
  const out = new Int16Array(3 * n)
  const total = [0, 0, 0]
  let i = 0
  for (let y = 0; y < height; y += side)
    for (let x = 0; x < width; x += side) {
      let r = 0,
        g = 0,
        b = 0,
        k = 0
      for (let row = y; row < Math.min(y + side, height); row += 2) {
        for (let col = x; col < Math.min(x + side, width); col += 2) {
          const p = 4 * (row * width + col)
          r += data[p]
          g += data[p + 1]
          b += data[p + 2]
          k++
        }
      }
      out[i] = Math.round(r / k)
      out[i + 1] = Math.round(g / k)
      out[i + 2] = Math.round(b / k)
      for (let c = 0; c < 3; c++) total[c] += out[i++]
    }
  for (let c = 0; c < 3; c++) {
    const shift = Math.round(total[c] / n)
    for (let j = c; j < out.length; j += 3) out[j] -= shift
  }
  return out
}

function distance(a: Int16Array, b: Int16Array) {
  let sum = 0
  for (let j = 0; j < a.length; j += 3) {
    const d = Math.max(
      Math.abs(a[j] - b[j]),
      Math.abs(a[j + 1] - b[j + 1]),
      Math.abs(a[j + 2] - b[j + 2]),
    )
    sum += Math.min(48, Math.max(0, d - 3))
  }
  return sum
}

function represent(states: Int16Array[], seconds: number[], backup: VisitProposal): VisitProposal {
  const n = states.length,
    last = n - 1
  if (backup.warning || n < 7) return backup
  const gap = Math.min(0.32, (seconds[last] - seconds[0]) / 8)
  const d = Array.from({ length: n }, () => new Int32Array(n))
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < i; j++) d[i][j] = d[j][i] = distance(states[i], states[j])
  }
  // A single damaged frame is a poor summary, even if very different.
  const stable = (i: number) => d[i][i - 1] + d[i][i + 1]
  const chosen = [0, last]
  const error = d.map((row) => Math.min(row[0], row[last]))
  // Reward a view with support on both sides over the next quarter second.
  // The scale comes from this clip. A single-frame interruption gets no bonus.
  const scale = Math.max(1, Math.max(...error) * 0.05)
  const linger = d.map((row, i) => {
    let support = 0
    for (let j = 1; j <= 3 && i >= j && i + j < n; j++) {
      support += scale / (scale + Math.max(row[i - j], row[i + j]))
    }
    return support / 3
  })
  // Keep the two views that best explain the intervening pictures. A pause
  // while the hand is away from the shelf can matter even if nothing moves.
  for (let round = 0; round < 2; round++) {
    let best = -Infinity,
      pick = -1
    for (let i = 2; i < last; i++) {
      if (chosen.some((j) => Math.abs(seconds[i] - seconds[j]) < gap)) continue
      let gain = 0
      for (let j = 1; j < last; j++) gain += Math.max(0, error[j] - d[i][j])
      const score = gain * (1 + linger[i]) - stable(i)
      if (score > best) {
        pick = i
        best = score
      }
    }
    if (pick < 0) return backup
    chosen.push(pick)
    for (let j = 0; j < n; j++) error[j] = Math.min(error[j], d[pick][j])
  }
  chosen.sort((a, b) => a - b)
  // A half-way appearance may not exist on a curved trajectory. Use the
  // half-way point along that trajectory. A one-frame flash causes two
  // spikes, so smooth with five steps before accumulating distance.
  const near = chosen[1]
  const step = d.slice(1, near + 1).map((row, j) => row[j])
  const arc = step.map(
    (value, j) =>
      [step[j - 2] ?? 0, step[j - 1] ?? 0, value, step[j + 1] ?? 0, step[j + 2] ?? 0].sort(
        (a, b) => a - b,
      )[2],
  )
  const length = arc.reduce((a, b) => a + b, 0)
  let early = 1,
    cost = Infinity,
    position = 0
  for (let i = 1; i < near; i++) {
    position += arc[i - 1]
    const value = length ? Math.abs(position - length / 2) : Math.abs(i - near / 2)
    if (value < cost) {
      early = i
      cost = value
    }
  }
  chosen.splice(1, 0, early)
  return { indices: chosen, warning: null }
}

/** Select five pictures without a shelf location, a phase clock or labels.
 * The original motion series is retained as an independent comparator. */
export class VisitSelection {
  private motion = new VisitMoments()
  private states: Int16Array[] = []
  private seconds: number[] = []
  private result?: { motion: VisitProposal; proposal: VisitProposal }
  observe(frame: Pixels, seconds: number) {
    if (this.states.length >= 241) throw Error('The visit exceeds the sample limit.')
    this.motion.observe(frame, seconds)
    this.states.push(appearance(frame))
    this.seconds.push(seconds)
  }
  finish() {
    if (!this.result) {
      const motion = this.motion.finish()
      this.result = { motion, proposal: represent(this.states, this.seconds, motion) }
      this.states = []
      this.seconds = []
    }
    return this.result
  }
}
