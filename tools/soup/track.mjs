// Feed the exact browser matcher RGB only. No geometry inputs are passed.
import { ProductTracker, selectProductFrames } from '../../ui/productTrack.ts'
import { readFileSync } from 'node:fs'
const [area, file] = process.argv.slice(2)
const { left, top, w, h } = JSON.parse(area)
const frames = readFileSync(file)
const width = 320,
  height = 240
const tracker = new ProductTracker({ x: left / 640, y: top / 480, width: w / 640, height: h / 480 })
const n = 3 * width * height
const samples = []
if (frames.length % n) throw Error('Truncated image stream')
for (let i = 0; i < frames.length; i += n)
  samples.push(tracker.observe({ data: frames.subarray(i, i + n), width, height }))
process.stdout.write(JSON.stringify({ samples, selected: selectProductFrames(samples) }))
