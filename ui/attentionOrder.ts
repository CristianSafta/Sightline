import frozen from '../docs/attention-order.json'

export type Trace = (typeof frozen.runs)[number]
export type Reader = 'astra' | 'local'
export type Scale = 'row' | 'cell'

const names = ['A1', 'A2', 'A3', 'B1', 'B2', 'B3']
export const zone = (v: string) => /^[1-6]$/.test(v)
export const nameOf = (v: string, level: Scale) =>
  zone(v)
    ? names[Number(v) - 1].slice(0, level === 'row' ? 1 : 2)
    : v === 'x'
      ? 'Off'
      : v === '?'
        ? '?'
        : '–'

// A seeded shuffle changes only the order of positive shelf responses within
// each session. The underlying list, missing labels and abstentions stay put.
export function scramble(input: string, draw: number, session: number) {
  if (draw === 0) return input
  let seed = (0x72ac3f1d + Math.imul(draw, 2654435761) + session) >>> 0
  const sample = () => {
    seed = (seed + 0x6d2b79f5) >>> 0
    let t = seed
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
  const picks = Array.from(input).filter(zone)
  for (let p = picks.length - 1; p > 0; p--) {
    const q = Math.floor(sample() * (p + 1))
    ;[picks[p], picks[q]] = [picks[q], picks[p]]
  }
  let j = 0
  return input.replace(/[1-6]/g, () => picks[j++])
}

export function classify(trace: Trace, prediction: string, level: Scale, index: number) {
  const pair = (s: string) => Array.from(s.slice(index, index + 2)).map((v) => nameOf(v, level))
  const answer = pair(prediction)
  const ref = pair(trace.target)
  const on = (s: string) => /^[1-6]{2}$/.test(s.slice(index, index + 2))
  const eligible = on(trace.target)
  const supplied = on(prediction)
  const claim = supplied && answer[0] !== answer[1]
  const change = eligible && ref[0] !== ref[1]
  const correct = eligible && supplied && answer[0] === ref[0] && answer[1] === ref[1]
  const absent = ref.includes('–')
  return { answer, ref, eligible, supplied, claim, change, correct, absent, gap: trace.between[index] }
}

export function scores(reader: Reader, level: Scale, draw: number) {
  const runs = frozen.runs.map((trace, i) => scramble(trace[reader], draw, i))
  const pairs = frozen.runs.flatMap((trace, i) =>
    Array.from({ length: trace.target.length - 1 }, (_, j) => ({
      ...classify(trace, runs[i], level, j),
      session: i,
      index: j,
    })),
  )
  const exact = pairs.filter((x) => x.correct).length
  const moves = pairs.filter((x) => x.change && x.correct).length
  const stated = pairs.filter((x) => x.claim)
  const calls = stated.length
  const unscored = stated.filter((x) => x.absent).length
  const off = stated.filter((x) => !x.eligible && !x.absent).length
  const wrong = stated.filter((x) => x.change && !x.correct).length
  const extra = stated.filter((x) => x.eligible && !x.change).length
  const repeated = pairs.filter((x) => x.gap === '!')
  return { runs, pairs, exact, moves, calls, off, wrong, extra, unscored, repeated }
}
