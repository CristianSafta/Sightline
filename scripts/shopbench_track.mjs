// A single visit, no scenario metadata. Each front unit gets the same fixed patch.
// Node 24 reads the TypeScript implementation used by the app directly.
import { readFileSync } from 'node:fs'
import { ProductTracker, selectProductFrames } from '../ui/productTrack.ts'

const width = 320,
  height = 180,
  stride = width * height * 3
const seeds = JSON.parse(process.argv[2])
const pixels = readFileSync(0)
if (pixels.length % stride || pixels.length < 5 * stride || !seeds.length)
  throw Error('Expected at least five complete RGB frames and one opening position.')

const tracks = seeds.map(([x, y]) => {
  const patch = { x: x - 5 / width, y: y - 6 / height, width: 10 / width, height: 12 / height }
  const tracker = new ProductTracker(patch)
  const samples = []
  let peak = 0
  for (let i = 0; i < pixels.length; i += stride) {
    const s = tracker.observe({ width, height, data: pixels.subarray(i, i + stride) })
    samples.push(s)
    if (s.status === 'observed') peak = Math.max(peak, Math.hypot(s.dx * width, s.dy * height))
  }
  return {
    peak,
    selected: selectProductFrames(samples),
    points: samples.map((s) =>
      s.status === 'observed' ? [Math.round(s.x * width), Math.round(s.y * height)] : s.status,
    ),
  }
})

// One five-frame budget for the entire movie. The largest observed motion wins.
// The first seed wins ties, including visits where no tracker ever found a match.
let winner = 0
for (let i = 1; i < tracks.length; i++) if (tracks[i].peak > tracks[winner].peak) winner = i
process.stdout.write(JSON.stringify({ winner, tracks }))
