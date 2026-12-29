/** Receive only a query list and packed 320x180 RGB frames on stdin. */
import { ProductTracker, selectProductFrames } from '../../ui/productTrack.ts'
import { readFileSync } from 'node:fs'
import { strict as assert } from 'node:assert'
import { performance } from 'node:perf_hooks'

const width = 320
const height = 180
const side = 12
const stride = 3 * width * height
const clamp = (n, max) => Math.max(0, Math.min(max - side, Math.round(n - side / 2)))
const query = JSON.parse(process.argv[2])
assert(Array.isArray(query) && query.length > 0 && query.length <= 100)
const raw = readFileSync(0)
assert(raw.length % stride === 0)
const count = raw.length / stride
const results = []
const cost = []
let init = 0
for (const [q, x, y] of query) {
  assert(Number.isInteger(q) && q >= 0 && q < count && Number.isFinite(x) && Number.isFinite(y))
  const start = performance.now()
  const tracker = new ProductTracker({
    x: clamp(x, width) / width,
    y: clamp(y, height) / height,
    width: side / width,
    height: side / height,
  })
  const samples = []
  for (let i = q; i < count; i += 2) {
    const frame = { width, height, data: raw.subarray(i * stride, (i + 1) * stride) }
    const begin = performance.now()
    const obs = tracker.observe(frame)
    const end = performance.now()
    if (i === q) init += end - start
    else cost.push(end - begin)
    samples.push(obs)
  }
  const observations = samples.map((s) =>
    s.status === 'observed'
      ? [s.status, Math.round(width * s.dx), Math.round(height * s.dy)]
      : [s.status],
  )
  const picks = samples.length < 5 ? [] : selectProductFrames(samples)
  results.push({ observations, picks })
}
process.stdout.write(JSON.stringify({ results, cost, init }))
