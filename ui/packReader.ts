import { prepareZXingModule, purgeZXingModule, readBarcodes } from 'zxing-wasm/reader'
import reader from 'zxing-wasm/reader/zxing_reader.wasm?url&inline'
import { decodeBase64 } from './portable'

/** UPC-A and its zero-prefixed EAN-13 identify the same pack. Keep leading zeros. */
export function gtin(value: string): string | null {
  if (typeof value !== 'string' || !/^[0-9]{12,13}$/.test(value)) return null
  const code = value.padStart(13, '0')
  let sum = 0
  for (let i = 0; i < 13; i++) sum += Number(code[i]) * (i % 2 ? 3 : 1)
  return sum > 0 && sum % 10 === 0 ? code : null
}

const damaged = 'This photo is damaged or has the wrong file type. Try another JPEG, PNG or WebP.'
const multiple = 'Choose one still photo. Animated and multi-picture files cannot be scanned.'
const unavailable = 'The local reader is unavailable. Enter the code by hand.'

function checkSize(width: number, height: number) {
  if (!width || !height) throw Error(damaged)
  if (width * height > 26_000_000 || Math.max(width, height) > 8192)
    throw Error('Resize this photo to at most 26 megapixels and 8192 pixels per side.')
}

function tag(view: DataView, i: number) {
  return String.fromCharCode(
    view.getUint8(i),
    view.getUint8(i + 1),
    view.getUint8(i + 2),
    view.getUint8(i + 3),
  )
}

// Some browsers ignore PNG checksum failures even when pixels are damaged.
const crcTable = Uint32Array.from({ length: 256 }, (_, n) => {
  for (let bit = 0; bit < 8; bit++) n = (n >>> 1) ^ (n & 1 ? 0xedb88320 : 0)
  return n
})

// Check container boundaries and dimensions before allocating a bitmap.
function checkPng(v: DataView) {
  if (v.getUint32(0) !== 0x89504e47 || v.getUint32(4) !== 0x0d0a1a0a) throw Error(damaged)
  let pixels = false
  for (let i = 8; i + 12 <= v.byteLength;) {
    const size = v.getUint32(i)
    const kind = tag(v, i + 4)
    if (i === 8) {
      if (kind !== 'IHDR' || size !== 13) throw Error(damaged)
      checkSize(v.getUint32(16), v.getUint32(20))
    } else if (kind === 'IHDR') throw Error(damaged)
    if (kind === 'acTL' || kind === 'fcTL' || kind === 'fdAT') throw Error(multiple)
    if (kind === 'IDAT' && size) pixels = true
    const end = i + 8 + size
    if (end + 4 > v.byteLength) throw Error(damaged)
    let crc = -1
    for (let p = i + 4; p < end; p++) crc = crcTable[(crc ^ v.getUint8(p)) & 255] ^ (crc >>> 8)
    if (~crc !== v.getInt32(end)) throw Error(damaged)
    i = end + 4
    if (kind === 'IEND') {
      if (pixels && !size && i === v.byteLength) return
      break
    }
  }
  throw Error(damaged)
}

function checkWebp(v: DataView) {
  if (tag(v, 0) !== 'RIFF' || tag(v, 8) !== 'WEBP' || v.getUint32(4, true) + 8 !== v.byteLength)
    throw Error(damaged)
  let pixels = false
  for (let i = 12; i < v.byteLength;) {
    const kind = tag(v, i)
    const size = v.getUint32(i + 4, true)
    const start = i + 8
    i = start + size + (size & 1)
    if (i > v.byteLength) throw Error(damaged)
    if (kind === 'ANIM' || kind === 'ANMF') throw Error(multiple)
    if (kind === 'VP8X') {
      if (size !== 10 || start !== 20) throw Error(damaged)
      if (v.getUint8(start) & 2) throw Error(multiple)
      const side = (p: number) => 1 + v.getUint16(p, true) + (v.getUint8(p + 2) << 16)
      checkSize(side(start + 4), side(start + 7))
    }
    if (kind !== 'VP8 ' && kind !== 'VP8L') continue
    if (pixels) throw Error(multiple)
    pixels = true
    if (kind === 'VP8L') {
      if (size < 5 || v.getUint8(start) !== 0x2f) throw Error(damaged)
      const packed = v.getUint32(start + 1, true)
      checkSize(1 + (packed & 0x3fff), 1 + ((packed >>> 14) & 0x3fff))
    } else {
      if (size < 10 || (v.getUint32(start + 2) & 0xffffff) !== 0x9d012a) throw Error(damaged)
      checkSize(v.getUint16(start + 6, true) & 0x3fff, v.getUint16(start + 8, true) & 0x3fff)
    }
  }
  if (!pixels) throw Error(damaged)
}

function checkJpeg(v: DataView) {
  if (v.getUint16(0) !== 0xffd8) throw Error(damaged)
  const bytes = new Uint8Array(v.buffer)
  let frame = false,
    scan = false
  for (let i = 2; i < bytes.length;) {
    if (scan) i = bytes.indexOf(0xff, i)
    if (i === -1 || bytes[i++] !== 0xff) throw Error(damaged)
    while (bytes[i] === 0xff) i++
    const marker = bytes[i++]
    // Escaped bytes and restart markers belong to the current scan.
    if (scan && (!marker || (marker >= 0xd0 && marker <= 0xd7))) continue
    if (marker === 0xd9) {
      if (i !== bytes.length) throw Error(multiple)
      if (frame && scan) return
      break
    }
    const size = v.getUint16(i)
    if (size < 2 || i + size > bytes.length) throw Error(damaged)
    if (marker === 0xd8 || (marker === 0xe2 && size >= 6 && tag(v, i + 2) === 'MPF\0'))
      throw Error(multiple)
    if (marker >= 0xc0 && marker <= 0xc2) {
      if (frame) throw Error(multiple)
      if (size < 8) throw Error(damaged)
      checkSize(v.getUint16(i + 5), v.getUint16(i + 3))
      frame = true
    }
    // Progressive JPEG has several scans of a single frame.
    scan = marker === 0xda
    if (scan && !frame) throw Error(damaged)
    i += size
  }
  throw Error(damaged)
}

async function openPhoto(file: File) {
  if (
    !['image/jpeg', 'image/png', 'image/webp'].includes(file.type) ||
    !file.size ||
    file.size > 16 * 1024 * 1024
  )
    throw Error('Choose a JPEG, PNG or WebP photo up to 16 MiB.')
  const bytes = await file.arrayBuffer().catch(() => {
    throw Error(damaged)
  })
  try {
    const view = new DataView(bytes)
    if (file.type === 'image/png') checkPng(view)
    else if (file.type === 'image/webp') checkWebp(view)
    else checkJpeg(view)
  } catch (e) {
    if (e instanceof RangeError) throw Error(damaged)
    throw e
  }
  if (typeof createImageBitmap !== 'function')
    throw Error('This browser cannot open photos. Enter the code by hand.')
  return createImageBitmap(file, { imageOrientation: 'from-image' }).catch(() => {
    throw Error(damaged)
  })
}

// For shadowed labels on bright packaging, compare each pixel to its local
// brightness. Sample one pixel in nine to estimate the mean of each tile.
function thresholdShadows({ data, width, height }: ImageData) {
  const light = (i: number) => data[i] + 2 * data[i + 1] + data[i + 2]
  const tile = 48
  for (let row = 0; row < height; row += tile) {
    for (let col = 0; col < width; col += tile) {
      const bottom = Math.min(row + tile, height),
        right = Math.min(col + tile, width)
      let sum = 0,
        count = 0
      for (let y = row; y < bottom; y += 3)
        for (let x = col; x < right; x += 3) {
          sum += light(4 * (y * width + x))
          count++
        }
      const threshold = (0.8 * sum) / count
      for (let y = row; y < bottom; y++)
        for (let i = 4 * (y * width + col); i < 4 * (y * width + right); i += 4)
          data[i] = data[i + 1] = data[i + 2] = light(i) < threshold ? 0 : 255
    }
  }
}

/** Scan in memory. Always check all orientations for a second, different code. */
export async function readPack(file: File): Promise<string[]> {
  const image = await openPhoto(file)
  try {
    const { width, height } = image
    checkSize(width, height)
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d', { alpha: false, willReadFrequently: true })
    const prefix = 'data:application/wasm;base64,'
    if (!ctx || !reader.startsWith(prefix)) throw Error(unavailable)
    // Supplying the bytes directly bypasses URL loading even under connect-src 'none'.
    const overrides = {
      wasmBinary: decodeBase64(reader.slice(prefix.length)).buffer,
      locateFile: () => '',
    }
    const codes = new Set<string>()
    const minLines = 4
    // ZXing covers quarter turns. Narrow bars need intermediate angles too.
    for (const degrees of [0, 30, -30, 15, -15, 45]) {
      if (degrees) await new Promise((resolve) => setTimeout(resolve, 0))
      const angle = (degrees * Math.PI) / 180
      const adaptive = degrees % 30 !== 0
      const cos = Math.cos(angle),
        sin = Math.abs(Math.sin(angle))
      const w = width * cos + height * sin,
        h = width * sin + height * cos
      const scale = Math.min(1, (adaptive ? 2560 : 2048) / Math.max(w, h))
      canvas.width = Math.ceil(w * scale)
      canvas.height = Math.ceil(h * scale)
      // Neutral margins keep the rotated frame from overwhelming the reader's
      // brightness estimate. Composite transparent label artwork over white.
      ctx.fillStyle = '#777'
      ctx.fillRect(0, 0, canvas.width, canvas.height)
      ctx.translate(canvas.width / 2, canvas.height / 2)
      ctx.rotate(angle)
      ctx.scale(scale, scale)
      ctx.fillStyle = 'white'
      ctx.fillRect(-width / 2, -height / 2, width, height)
      ctx.imageSmoothingQuality = 'high'
      ctx.drawImage(image, -width / 2, -height / 2)
      const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height)
      if (adaptive) thresholdShadows(pixels)
      prepareZXingModule({ overrides })
      const results = await readBarcodes(pixels, {
        binarizer: adaptive ? 'BoolCast' : 'LocalAverage',
        formats: ['EAN13', 'UPCA'],
        minLineCount: minLines,
        // Let a repeated checksum failure suppress a weaker, overlapping read.
        returnErrors: true,
        tryRotate: true,
        textMode: 'Plain',
      }).catch(() => {
        throw Error(unavailable)
      })
      for (const result of results) {
        if (!result.isValid || (result.format !== 'EAN13' && result.format !== 'UPCA')) continue
        // A blurred bar can give a few scattered scanlines the same wrong digit.
        // Discount agreement by the fraction of lines supporting that reading.
        const { topLeft, topRight, bottomLeft } = result.position
        const span = topLeft.y === topRight.y ? topLeft.y - bottomLeft.y : topLeft.x - bottomLeft.x
        if (result.lineCount ** 2 < minLines * (1 + Math.abs(span))) continue
        const code = gtin(result.text)
        if (code) codes.add(code)
      }
    }
    return [...codes].sort()
  } finally {
    image.close()
    purgeZXingModule()
  }
}
