// Length-prefixed binary data in, one line of JSON out. The picker sees
// pixels, shape and relative time only. Reuse one bounded RGBA buffer.
import { readSync, writeSync } from 'node:fs'
import { buildSelector } from '../customer/select.mjs'

const width = 320
const height = 237
const bytes = 4 * width * height
const header = Buffer.alloc(2 + 241 * 2)
const image = Buffer.allocUnsafe(241 * bytes)
const select = await buildSelector()

function receive(buffer, n) {
  for (let i = 0; i < n;) {
    const read = readSync(0, buffer, i, n - i)
    if (!read) throw Error('Unexpected end of video samples')
    i += read
  }
}

while (true) {
  receive(header, 2)
  const n = header.readUInt16LE()
  if (!n) break
  if (n < 5 || n > 241) throw Error('Unexpected sample count')
  receive(header, 2 * n)
  receive(image, n * bytes)
  const frames = Array.from({ length: n }, (_, i) => ({
    width,
    height,
    seconds: header.readUInt16LE(2 * i) / 30,
    data: image.subarray(i * bytes, (i + 1) * bytes),
  }))
  writeSync(1, JSON.stringify(select(frames)) + '\n')
}
