import { berry, orange } from './packCheck'

// Two fixed EAN-13 test patterns. The practice task passes the resulting PNG
// to the exact same photo reader as a chosen file, never the digits below.
const patterns = {
  [berry]:
    '10101100010011011010011100011010100111000110101010111001011100101110010111001011001101100110101',
  [orange]:
    '10101100010011011010011100011010100111000110101010111001011100101110010111001011011001001000101',
}
export type PracticeCode = keyof typeof patterns
export function drawSample(canvas: HTMLCanvasElement, code: PracticeCode) {
  const c = canvas.getContext('2d')
  if (!c) return
  canvas.width = 500
  canvas.height = 238
  c.fillStyle = '#fff'
  c.fillRect(0, 0, canvas.width, canvas.height)
  c.fillStyle = '#101624'
  for (const [i, bar] of [...patterns[code]].entries())
    if (bar === '1') c.fillRect(60 + 4 * i, 16, 4, [0, 2, 46, 48, 92, 94].includes(i) ? 164 : 152)
  c.font = '38px monospace'
  c.textAlign = 'center'
  ;[...code].forEach((v, i) =>
    c.fillText(v, !i ? 34 : i < 7 ? 86 + (i - 1) * 28 : 274 + (i - 7) * 28, 215),
  )
}
export async function labelFile(canvas: HTMLCanvasElement) {
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/png'))
  if (!blob) throw Error('Could not create a test image. Enter the digits by hand.')
  return new File([blob], 'practice.png', { type: 'image/png' })
}
