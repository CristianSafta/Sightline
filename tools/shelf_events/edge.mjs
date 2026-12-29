// Read only the sample clock and 160 x 118 luminance planes, in camera order.
import { readFileSync } from 'node:fs'
import { edgePictures, edgeTrace, passages } from '../../ui/edgeMotion.ts'

const input = readFileSync(0)
const count = input.readUInt32LE(),
  width = 160,
  height = 118,
  bytes = width * height
if (count < 5 || count > 6000 || input.length !== 4 + count * (4 + bytes))
  throw Error('Invalid recording')
const ticks = Array.from({ length: count }, (_, i) => input.readUInt32LE(4 + i * 4))
const seconds = ticks.map((t) => (t - 1) / 30)
const samples = ticks.map((_, i) => {
  const offset = 4 * (count + 1) + i * bytes
  return { width, height, data: input.subarray(offset, offset + bytes) }
})
const output = {}
for (const lip of [36, 41, 46, 51, 56]) {
  const trace = edgeTrace(samples, { side: 'top', position: lip / 100 })
  output[lip] = passages(trace, seconds).map((pair) => {
    const { picked, clipped } = edgePictures(pair, seconds)
    return {
      cue: ticks[pair.inbound],
      backward: ticks[pair.outbound],
      picked: picked.map((i) => ticks[i]),
      clipped,
    }
  })
}
process.stdout.write(JSON.stringify(output) + '\n')
