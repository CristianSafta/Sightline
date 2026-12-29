import { crc32, deflateSync } from 'node:zlib'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { gtin, readPack } from './packReader'

afterEach(() => vi.unstubAllGlobals())

describe('package identifiers', () => {
  it('keeps significant zeros and canonicalizes equivalent labels', () => {
    expect(gtin('9520000000011')).toBe('9520000000011')
    expect(gtin('036000291452')).toBe('0036000291452')
    expect(gtin('0036000291452')).toBe('0036000291452')
    expect(gtin('000000000017')).toBe('0000000000017')
  })
  it('rejects a change to any one digit', () => {
    const code = '9520000000011'
    for (let i = 0; i < code.length; i++)
      for (let digit = 0; digit <= 9; digit++) {
        if (String(digit) === code[i]) continue
        expect(gtin(code.slice(0, i) + digit + code.slice(i + 1))).toBeNull()
      }
  })
  it('rejects other lengths, zeros, whitespace and non-ASCII digits', () => {
    for (const value of [
      '',
      '000000000000',
      '0000000000000',
      '03600029145',
      '09520000000011',
      ' 036000291452',
      '036000291452 ',
      '036000291452\n',
      '036000291452\r',
      '036000\t291452',
      '036000-291452',
      '０36000291452',
      '٠36000291452',
      '+036000291452',
    ])
      expect(gtin(value)).toBeNull()
  })
})

function photo(data: Uint8Array, type = 'image/png') {
  return new File([new Uint8Array(data)], '9520000000011.png', { type })
}

function chunk(type: string, payload = Buffer.alloc(0)) {
  const bytes = Buffer.alloc(12 + payload.length)
  bytes.writeUInt32BE(payload.length)
  bytes.write(type, 4)
  payload.copy(bytes, 8)
  bytes.writeUInt32BE(crc32(bytes.subarray(4, -4)), bytes.length - 4)
  return bytes
}

// Widths of alternating black and white runs, starting with the left guard.
const ean = '11112312212112332111123321111111321132113211321122212221111' // 9520000000011
const upc = '11132111411111432113211321111111212231122221113212312122111' // 036000291452
const wrong = '11112312212112332111123321111111321132113211321122212122111' // bad check digit
const zeros = '11132113211321132113211321111111321132113211321132113211111'
const code128 = '2112321141132212312122222122222122222221221141311232212133112331112' // same digits as ean

function raster(...labels: string[]) {
  const width = 320,
    height = labels.length * 96
  const data = new Uint8ClampedArray(width * height * 4).fill(255)
  for (const [index, runs] of labels.entries()) {
    let x = 35
    for (const [i, n] of [...runs].entries()) {
      const next = x + 2 * Number(n)
      if (i % 2 === 0)
        for (let y = index * 96 + 10; y < index * 96 + 86; y++)
          for (let p = y * width + x; p < y * width + next; p++) data.fill(0, p * 4, p * 4 + 3)
      x = next
    }
  }
  return { width, height, data }
}

function png({ width, height, data } = raster(ean)) {
  const header = Buffer.alloc(13)
  header.writeUInt32BE(width)
  header.writeUInt32BE(height, 4)
  header.set([8, 6], 8)
  const stride = width * 4
  const rows = Buffer.alloc((stride + 1) * height)
  for (let y = 0; y < height; y++)
    rows.set(data.subarray(y * stride, y * stride + stride), y * (stride + 1) + 1)
  return Buffer.concat([
    Buffer.from('89504e470d0a1a0a', 'hex'),
    chunk('IHDR', header),
    chunk('IDAT', deflateSync(rows)),
    chunk('IEND'),
  ])
}

describe('offline package photo reader', () => {
  it('rejects damaged, mislabeled and animated images before decoding pixels', async () => {
    const decode = vi.fn()
    vi.stubGlobal('createImageBitmap', decode)
    const good = png()
    const badCrc = Buffer.from(good)
    badCrc[badCrc.length - 1] ^= 1
    for (const file of [
      photo(good, 'image/jpeg'),
      photo(good, 'image/webp'),
      photo(Buffer.from('<svg/>')),
      photo(good.subarray(0, -12)),
      photo(badCrc),
      photo(Buffer.from([255, 216, 255]), 'image/jpeg'),
      photo(Buffer.from('RIFF'), 'image/webp'),
    ])
      await expect(readPack(file)).rejects.toThrow(/damaged/)
    const apng = Buffer.concat([good.subarray(0, 33), chunk('acTL', Buffer.alloc(8)), good.subarray(33)])
    const animated = Buffer.from('524946461600000057454250565038580a00000002000000000000000000', 'hex')
    const mpo = Buffer.from('ffd8ffe200064d504600ffd9', 'hex')
    for (const file of [photo(apng), photo(animated, 'image/webp'), photo(mpo, 'image/jpeg')])
      await expect(readPack(file)).rejects.toThrow(/still photo/)
    expect(decode).not.toHaveBeenCalled()
  })

  it('bounds compressed bytes and pixel dimensions before opening a file', async () => {
    const decode = vi.fn()
    vi.stubGlobal('createImageBitmap', decode)
    const huge = photo(png())
    Object.defineProperty(huge, 'size', { value: 16 * 1024 * 1024 + 1 })
    const read = vi.spyOn(huge, 'arrayBuffer')
    for (const file of [huge, photo(new Uint8Array()), photo(png(), 'image/svg+xml')])
      await expect(readPack(file)).rejects.toThrow(/16 MiB/)
    expect(read).not.toHaveBeenCalled()
    const large = png()
    large.writeUInt32BE(6000, 16)
    large.writeUInt32BE(5000, 20)
    const jpeg = Buffer.from('ffd8ffc00008081388177003ffd9', 'hex')
    const webp = Buffer.from('524946461600000057454250565038580a000000000000006f1700871300', 'hex')
    for (const file of [photo(large), photo(jpeg, 'image/jpeg'), photo(webp, 'image/webp')])
      await expect(readPack(file)).rejects.toThrow(/26 megapixels/)
    expect(decode).not.toHaveBeenCalled()
  })

  it('reports a failed native image decode without leaking the file name', async () => {
    vi.stubGlobal('createImageBitmap', vi.fn().mockRejectedValue(Error('private.jpg')))
    await expect(readPack(photo(png()))).rejects.toThrow(/^This photo is damaged/)
  })

  it('uses the bundled decoder, checks every label and ignores other symbologies', async () => {
    // Node has no browser canvas. Supply the painted RGBA rows to the real WASM reader.
    const fetch = vi.fn(() => {
      throw Error('Network disabled')
    })
    vi.stubGlobal('fetch', fetch)
    const cases: [string[], string[]][] = [
      [
        [ean, upc, ean],
        ['0036000291452', '9520000000011'],
      ],
      [[upc, upc], ['0036000291452']],
      [[code128, zeros, wrong], []],
      [[''], []],
    ]
    for (const [labels, expected] of cases) {
      const pixels = raster(...labels)
      const close = vi.fn()
      const open = vi.fn().mockResolvedValue({ ...pixels, close })
      const ctx = {
        fillRect() {},
        translate() {},
        rotate() {},
        scale() {},
        drawImage() {},
        getImageData: () => pixels,
      }
      vi.stubGlobal('createImageBitmap', open)
      vi.stubGlobal('document', { createElement: () => ({ getContext: () => ctx }) })
      const file = photo(png(pixels))
      expect(await readPack(file)).toEqual(expected)
      expect(open).toHaveBeenCalledWith(file, { imageOrientation: 'from-image' })
      expect(close).toHaveBeenCalledOnce()
    }
    expect(fetch).not.toHaveBeenCalled()
  })
})
