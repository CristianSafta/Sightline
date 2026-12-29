/** Motion across an operator-marked shelf edge. This only proposes times to inspect. */
export type ShelfSide = 'top' | 'right' | 'bottom' | 'left'
export type Edge = { side: ShelfSide; position: number }
export type Gray = { width: number; height: number; data: Uint8Array }
export type Trace = { inward: number; outward: number; inColumn: number; outColumn: number }
export type Passage = { inbound: number; outbound: number; column: number; strength: number }

export function previewGray({
  width,
  height,
  data,
}: Pick<ImageData, 'width' | 'height' | 'data'>): Gray {
  if (
    !Number.isInteger(width) ||
    !Number.isInteger(height) ||
    width < 2 ||
    height < 2 ||
    data.length !== width * height * 4
  )
    throw Error('A complete RGB preview is required.')
  const w = Math.floor(width / 2),
    h = Math.floor(height / 2),
    out = new Uint8Array(w * h)
  const luma = (p: number) => data[p] + 2 * data[p + 1] + data[p + 2]
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const a = 8 * (y * width + x),
        b = a + 4 * width
      out[y * w + x] = Math.floor((luma(a) + luma(a + 4) + luma(b) + luma(b + 4) + 8) / 16)
    }
  return { width: w, height: h, data: out }
}

// Six-pixel square. Compare stationary, shelfward and outward displacements
// on the same grid. Small wins over a stationary patch get little weight.
function match(a: Uint8Array, b: Uint8Array, p: number, w: number) {
  let stationary = 0
  for (let y = 0; y < 6; y++) {
    const q = p + y * w
    for (let x = q; x < q + 6; x++) stationary += Math.min(50, Math.abs(a[x] - b[x]))
  }
  if (stationary < 36 * 6) return 0
  let up = stationary,
    upY = 0,
    down = stationary,
    downY = 0
  for (let v = -10; v <= 10; v += 2)
    for (let u = -8; u <= 8; u += 2) {
      if (!u && !v) continue
      const offset = v * w + u
      let cost = (Math.abs(u) + Math.abs(v)) * 10
      for (let y = 0; y < 6; y++) {
        const q = p + y * w
        for (let x = q; x < q + 6; x++) cost += Math.min(50, Math.abs(a[x] - b[x + offset]))
        if (cost >= Math.max(up, down)) break
      }
      if (v <= 0 && cost < up) {
        up = cost
        upY = v
      }
      if (v >= 0 && cost < down) {
        down = cost
        downY = v
      }
    }
  return Math.max(-4, Math.min(4, up < down ? upY : downY)) * Math.abs(down - up)
}

// Orient every picture as a shelf at the top. Only the current and previous
// images are needed. Reversing time exchanges the two motion estimates.
function orient({ data, width, height }: Gray, side: ShelfSide) {
  if (side === 'top') return data
  const result = new Uint8Array(data.length)
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      const p =
        side === 'left'
          ? x * height + y
          : side === 'right'
            ? (width - 1 - x) * height + y
            : (height - 1 - y) * width + x
      result[p] = data[y * width + x]
    }
  return result
}

export function edgeTrace(samples: Gray[], edge: Edge) {
  if (samples.length < 2) return []
  const { width, height } = samples[0]
  const { side, position } = edge
  if (
    !['top', 'right', 'bottom', 'left'].includes(side) ||
    !Number.isFinite(position) ||
    position < 0 ||
    position > 1
  )
    throw Error('Put the shelf edge inside the picture.')
  if (
    !Number.isInteger(width) ||
    !Number.isInteger(height) ||
    Math.min(width, height) < 60 ||
    Math.max(width, height) > 160 ||
    samples.some((s) => s.width !== width || s.height !== height || s.data.length !== width * height)
  )
    throw Error('Use matching previews. Both sides must be at least 120 pixels.')
  const horizontal = side === 'top' || side === 'bottom'
  const span = horizontal ? width : height
  const depth = horizontal ? height : width
  const lip = Math.round((depth - 1) * (side === 'bottom' || side === 'right' ? 1 - position : position))
  const start = lip - 14
  if (start < 10 || start + 32 + 6 + 10 > depth)
    throw Error('Leave more room on both sides of the shelf edge.')
  // At each column sum nine blocks at staggered depths. Then pool in time
  // over three consecutive frame pairs and laterally over seven columns.
  const cols = Math.floor((span - 14 - 8) / 4) + 1
  const pairs: Int32Array[] = [new Int32Array(cols)]
  let previous = orient(samples[0], side)
  for (let i = 1; i < samples.length; i++) {
    const image = orient(samples[i], side),
      row = new Int32Array(cols)
    for (let y = start; y <= start + 32; y += 4)
      for (let c = 0; c < cols; c++) {
        const p = y * span + 8 + 4 * c
        row[c] += match(image, previous, p, span) - match(previous, image, p, span)
      }
    pairs.push(row)
    previous = image
  }
  return pairs.map((row, i) => {
    let inward = 0,
      outward = 0,
      inColumn = 0,
      outColumn = 0
    if (i > 0 && i < pairs.length - 1) {
      for (let col = 0; col <= cols - 7; col++) {
        let total = 0
        for (let j = col; j < col + 7; j++) total += pairs[i - 1][j] + row[j] + pairs[i + 1][j]
        const value = total / (3 * 7 * 9 * 36 * 20 * 4)
        if (value > inward) {
          inward = value
          inColumn = col / (cols - 7)
        }
        if (-value > outward) {
          outward = -value
          outColumn = col / (cols - 7)
        }
      }
    }
    return { inward, outward, inColumn, outColumn }
  })
}

// Suppress nearby peaks of the same and opposite signs, then pair one approach
// with a later movement in the opposite direction in a similar area.
type Peak = { index: number; enter: boolean; score: number; column: number }
export function passages(trace: Trace[], clock: number[]): Passage[] {
  if (
    trace.length !== clock.length ||
    clock.some((n, i) => !Number.isFinite(n) || n < 0 || (i > 0 && n <= clock[i - 1]))
  )
    throw Error('Use a complete, increasing camera clock.')
  const possible: Peak[] = []
  for (let i = 4; i < trace.length - 4; i++) {
    const { inward, outward, inColumn, outColumn } = trace[i]
    if (inward >= 0.005) possible.push({ index: i, enter: true, score: inward, column: inColumn })
    if (outward >= 0.005) possible.push({ index: i, enter: false, score: outward, column: outColumn })
  }
  const kept: Peak[] = []
  for (const a of possible.sort((a, b) => b.score - a.score)) {
    if (
      kept.every(
        (b) => Math.abs(clock[a.index] - clock[b.index]) + 1e-8 >= (a.enter === b.enter ? 1 : 0.45),
      )
    )
      kept.push(a)
  }
  const pairs: Passage[] = []
  let previous: Peak | undefined
  for (const b of kept.sort((a, b) => a.index - b.index)) {
    if (b.enter) previous = b
    else if (
      previous &&
      clock[b.index] - clock[previous.index] <= 15 + 1e-8 &&
      Math.abs(b.column - previous.column) <= 0.25
    ) {
      pairs.push({
        inbound: previous.index,
        outbound: b.index,
        column: previous.column,
        strength: Math.min(b.score, previous.score),
      })
      previous = undefined
    }
  }
  return pairs
}

function nearest(clock: number[], target: number, lo: number, hi: number) {
  let best = lo
  for (let i = lo + 1; i <= hi; i++)
    if (Math.abs(clock[i] - target) < Math.abs(clock[best] - target) - 1e-8) best = i
  return best
}

export function edgePictures(
  { inbound: a, outbound: b }: Pick<Passage, 'inbound' | 'outbound'>,
  clock: number[],
) {
  if (
    !Number.isInteger(a) ||
    !Number.isInteger(b) ||
    a < 1 ||
    b - a < 2 ||
    b >= clock.length - 1 ||
    clock.some((t, i) => !Number.isFinite(t) || t < 0 || (i > 0 && t <= clock[i - 1]))
  )
    throw Error('The suggested pictures need five ordered moments.')
  const first = clock[a] - 1,
    last = clock[b] + 1
  const picked = [
    nearest(clock, first, 0, a - 1),
    a,
    nearest(clock, (clock[a] + clock[b]) / 2, a + 1, b - 1),
    b,
    nearest(clock, last, b + 1, clock.length - 1),
  ]
  return { picked, clipped: first < clock[0] - 1e-8 || last > clock[clock.length - 1] + 1e-8 }
}
