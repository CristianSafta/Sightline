import { edgePictures, edgeTrace, passages, type Edge, type Trace } from './edgeMotion'
import { type Sequence } from './shelfScan'

/** Keep the same clock, line search, peak suppression and five views as suggestViews. */
export function inspectMotion({ previews, clock }: Sequence, edge: Edge) {
  const trace = edgeTrace(previews, edge)
  const cues = passages(trace, clock)
  const suggestions = cues.map((c) => edgePictures(c, clock))
  const strongest = cues.reduce(
    (best, c, i) => (best < 0 || c.strength > cues[best].strength ? i : best),
    -1,
  )
  return { trace, suggestions, strongest }
}

export type MotionScan = ReturnType<typeof inspectMotion>

// Seven 6 px tiles spaced four pixels apart. The orthogonal dimension
// keeps the same order when orient() rotates or reflects the shelf.
export function responseBand(span: number, location: number) {
  if (!Number.isInteger(span) || span < 60 || span > 160 || !(location >= 0 && location <= 1))
    return null
  const columns = Math.floor((span - 22) / 4) + 1
  const offset = 8 + Math.round(location * (columns - 7)) * 4
  return { offset: (100 * offset) / span, size: 3000 / span }
}

export function lineCue(sample: Trace | undefined, span: number, direction?: boolean) {
  if (!sample || Math.max(sample.inward, sample.outward) < 0.005) return null
  const toward = direction ?? sample.inward >= sample.outward
  const band = responseBand(span, toward ? sample.inColumn : sample.outColumn)
  return band && { ...band, toward }
}

export function relativePaths(samples: Trace[]) {
  const max = samples.reduce((a, x) => Math.max(a, x.inward, x.outward), 0.005)
  return (['inward', 'outward'] as const).map((key, i) => {
    const sign = i === 0 ? -1 : 1
    const coords = samples.map((v, j) => j + ' ' + ((sign * 20 * v[key]) / max).toFixed(2)).join(' L')
    return 'M0 0 L' + coords + ' L' + (samples.length - 1) + ' 0 Z'
  })
}
