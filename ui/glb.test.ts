import { afterEach, describe, expect, it, vi } from 'vitest'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { ShelfOrbit } from './ShelfOrbit'
import { photoShelfMap } from './photoShelf'
import type { PhotoReport } from './photo'
import { makeShelfGlb, shelfFace, type ShelfMap } from './glb'

// Capture logical labels. scripts/check-glb.mjs separately exercises real canvas
// PNG encoding and an independent WebGL viewer with the Khronos validator.
function canvas(failure?: 'canvas' | 'png') {
  const labels: string[] = []
  const pen = {
    save() {},
    restore() {},
    scale() {},
    translate() {},
    beginPath() {},
    clip() {},
    rotate() {},
    rect() {},
    fillRect() {},
    drawImage: vi.fn(),
    measureText: (str: string) => ({ width: str.length * 25 }),
    fillText: (s: string) => labels.push(s),
  }
  const createElement = vi.fn(() => ({
    getContext: () => (failure === 'canvas' ? null : pen),
    toBlob: (done: (blob: Blob | null) => void) =>
      done(failure === 'png' ? null : new Blob([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10, 0])])),
  }))
  vi.stubGlobal('document', { createElement })
  return { labels, createElement, drawImage: pen.drawImage }
}

function example(rows = 2, cols = 3): ShelfMap {
  return {
    width: 1.44,
    height: 0.76,
    rows,
    cols,
    method: 'Test estimator',
    synthetic: true,
    zones: Array.from({ length: rows * cols }, (_, i) => ({
      id: 'ABCD'[Math.floor(i / cols)] + (1 + (i % cols)),
      name: i ? '' : 'Crème brûlée · very long label 🧃',
      duration_ms: i * 250,
    })).reverse(),
    duration_ms: 45000,
    off_ms: 5000,
    unknown_ms: 40000 - rows * cols * (rows * cols - 1) * 125,
  }
}

async function parse(blob: Blob) {
  expect(blob.type).toEqual('model/gltf-binary')
  const data = new DataView(await blob.arrayBuffer())
  const get = (pos: number) => data.getUint32(pos, true)
  const bin = 20 + get(12)
  expect([get(0), get(4), get(8), get(16)]).toEqual([0x46546c67, 2, data.byteLength, 0x4e4f534a])
  expect(bin % 4).toEqual(0)
  expect(get(bin + 4)).toEqual(0x004e4942)
  expect(bin + 8 + get(bin)).toEqual(data.byteLength)
  const text = new TextDecoder().decode(new Uint8Array(data.buffer, 20, get(12)))
  const file = JSON.parse(text)
  expect(file.buffers).toEqual([{ byteLength: get(bin) }])
  const floats = (index: number) => {
    const accessor = file.accessors[index]
    const view = file.bufferViews[accessor.bufferView]
    expect(view.byteOffset % 4).toEqual(0)
    expect(accessor.componentType).toEqual(5126)
    const stride = accessor.type === 'VEC3' ? 3 : 2
    expect(view.byteLength).toEqual(accessor.count * stride * 4)
    return Array.from({ length: accessor.count }, (_, i) =>
      Array.from({ length: stride }, (_, j) =>
        data.getFloat32(bin + 8 + view.byteOffset + (i * stride + j) * 4, true),
      ),
    )
  }
  const image = file.bufferViews[file.images[0].bufferView]
  expect(image.byteOffset % 4).toBe(0)
  expect(image.byteLength).toBe(9)
  expect(data.getUint32(bin + 8 + image.byteOffset)).toEqual(0x89504e47)
  expect(get(bin) - image.byteOffset - image.byteLength).toEqual(3)
  expect(data.getUint8(data.byteLength - 1)).toEqual(0)
  return { file, text, floats }
}

afterEach(() => vi.unstubAllGlobals())

describe('Spatial shelf export', () => {
  it('previews the same atlas with a centred label strip on extreme aspect ratios', () => {
    const { labels, drawImage } = canvas()
    const grid = example()
    const regular = shelfFace(grid)
    expect([regular.width, regular.height]).toEqual([2048, 1024])
    expect(labels).toContain('1.25 s')
    expect(drawImage).not.toHaveBeenCalled()
    for (const [width, height] of [
      [0.1, 20],
      [20, 0.1],
    ]) {
      drawImage.mockClear()
      const canvas = shelfFace({ ...grid, width, height })
      const horizontal = width > height
      let end = 0
      for (const call of drawImage.mock.calls) {
        const offset = horizontal ? 5 : 6
        expect(call[offset]).toEqual(end)
        end += call[offset + 2]
      }
      expect(end).toEqual(horizontal ? canvas.width : canvas.height)
    }
    expect(() => shelfFace({ ...grid, width: NaN })).toThrow('dimensions')
  })
  it('takes an immutable aggregate snapshot, keeping unrelated keys and media out', async () => {
    const { labels } = canvas()
    const source = {
      ...example(),
      camera: 'private-camera',
      mediaId: 'private-id',
      corners: [[0, 0]],
      digest: 'private-hash',
    }
    Object.assign(source.zones[0], { sample: 'private-head' })
    const job = makeShelfGlb(source)
    source.method = 'private-method'
    source.zones[0].name = 'private-name'
    const { file, text } = await parse(await job)
    expect(text).not.toMatch(/private|corners|"uri"|camera|head|digest|reference/)
    expect(file.images).toEqual([{ mimeType: 'image/png', bufferView: expect.any(Number) }])
    expect(file.scenes[0].extras).toMatchObject({
      schema: 'sightline-shelf/1',
      method: 'Test estimator',
      width_m: 1.44,
      height_m: 0.76,
      synthetic: true,
      duration_ms: 45000,
      on_shelf_ms: 3750,
      off_ms: 5000,
      unknown_ms: 36250,
      unresolved: false,
      scale: { maximum_share: 1250 / 45000 },
    })
    expect(file.nodes[0].extras).toEqual({
      id: 'A1',
      name: 'Crème brûlée · very long label 🧃',
      duration_ms: 0,
      share_of_clip: 0,
    })
    expect(file.nodes[5].extras.share_of_clip).toBe(1250 / 45000)
    expect(labels).toContain('1.25 s')
    expect(labels).toContain('2.8%')
    expect(labels.some((v) => v.endsWith('…'))).toBe(true)
  })

  it.each([
    [1, 1, 0.1, 0.1],
    [2, 3, 1.44, 0.76],
    [4, 4, 1.44, 0.76],
    [4, 1, 20, 0.1],
    [1, 4, 0.1, 20],
  ])(
    'faces the aisle and covers the exact %i × %i grid on a %f m × %f m shelf',
    async (rows, cols, width, height) => {
      canvas()
      const input = { ...example(rows, cols), width, height }
      const { file, floats } = await parse(await makeShelfGlb(input))
      let total = 0
      for (let i = 0; i < file.nodes.length; i++) {
        const { mesh, name } = file.nodes[i]
        const { attributes } = file.meshes[mesh].primitives[0]
        const positions = floats(attributes.POSITION)
        const normals = floats(attributes.NORMAL)
        const front = name !== 'Backing'
        if (front) {
          const r = Math.floor(i / cols),
            c = i % cols
          expect(name).toBe('ABCD'[r] + (c + 1))
          const bounds = (k: number) => [
            Math.min(...positions.map((p) => p[k])),
            Math.max(...positions.map((p) => p[k])),
          ]
          expect(bounds(0)).toEqual([(width * c) / cols, (width * (c + 1)) / cols].map(Math.fround))
          expect(bounds(1)).toEqual(
            [(height * (rows - r - 1)) / rows, (height * (rows - r)) / rows].map(Math.fround),
          )
          expect(bounds(2)).toEqual([0, 0])
          const uv = floats(attributes.TEXCOORD_0)
          expect(uv[0]).toEqual([c / cols, r / rows].map(Math.fround))
          expect(uv[uv.length - 2]).toEqual([(c + 1) / cols, (r + 1) / rows].map(Math.fround))
        } else {
          expect(
            positions.every(
              ([x, y, z]) =>
                x >= 0 && x <= Math.fround(width) && y >= 0 && y <= Math.fround(height) && z <= 0,
            ),
          ).toBe(true)
          expect(positions.some((p) => p[2] < 0)).toBe(true)
        }
        for (let v = 0; v < positions.length; v += 3) {
          const a = positions[v],
            b = positions[v + 1].map((n, i) => n - a[i]),
            c = positions[v + 2].map((n, i) => n - a[i])
          const cross = [b[1] * c[2] - b[2] * c[1], b[2] * c[0] - b[0] * c[2], b[0] * c[1] - b[1] * c[0]]
          expect(cross.reduce((n, x, k) => n + x * normals[v][k], 0)).toBeGreaterThan(0)
          if (front) total += cross[2] / 2
        }
      }
      expect(total).toBeCloseTo(width * height, 5)
    },
  )

  it('distinguishes no target estimate from a measured look away', async () => {
    const { labels } = canvas()
    const shelf = example(1, 1)
    const { file } = await parse(await makeShelfGlb({ ...shelf, off_ms: 0, unknown_ms: 45000 }))
    expect(file.scenes[0].extras.unresolved).toBe(true)
    expect(labels).toContain('Unresolved')
    expect(labels).not.toContain('0.0 s')
    labels.length = 0
    const away = await parse(await makeShelfGlb({ ...shelf, off_ms: 45000, unknown_ms: 0 }))
    expect(away.file.scenes[0].extras.unresolved).toBe(false)
    expect(labels).toContain('0.0 s')
    expect(labels).toContain('0.0%')
  })

  it('preserves short final intervals and does not round them away', async () => {
    const { labels } = canvas()
    const shelf = { ...example(1, 2), off_ms: 0, unknown_ms: 0 }
    shelf.zones[0].duration_ms = 1
    shelf.zones[1].duration_ms = 44999
    await makeShelfGlb(shelf)
    expect(labels).toEqual(expect.arrayContaining(['0.001 s', '<0.1%', '44.999 s', '>99.9%']))
  })

  it('rejects invalid geometry, duplicate IDs, missing cells and inconsistent time before rendering', async () => {
    const { createElement } = canvas()
    const shelf = example()
    for (const patch of [
      { width: NaN },
      { height: Infinity },
      { height: 0 },
      { width: 20.1 },
      { rows: 0 },
      { cols: 1.5 },
      { zones: shelf.zones.slice(1) },
      { zones: shelf.zones.map((z) => ({ ...z, id: 'A1' })) },
      { duration_ms: 40000 },
      { unknown_ms: 36250.5 },
      { off_ms: -1 },
      { method: ' ' },
    ])
      await expect(makeShelfGlb({ ...shelf, ...patch })).rejects.toThrow()
    expect(createElement).not.toHaveBeenCalled()
  })

  it('reports a missing canvas or a failed PNG encoder cleanly', async () => {
    canvas('canvas')
    await expect(makeShelfGlb(example())).rejects.toThrow('canvas')
    canvas('png')
    await expect(makeShelfGlb(example())).rejects.toThrow('encode')
  })
})

function report(): PhotoReport {
  return {
    rows: 2,
    cols: 1,
    method: 'manual',
    model: 'Synthetic example · GPT-6.3 Astra in Codex',
    version: 'photo-grid-v1 · QR setup and detected heads',
    selection: { selected: 11, pending: 1, different_size: 1, duplicate: 1, unreadable: 0 },
    photos: 8,
    on_shelf: 4,
    off: 1,
    unknown: 3,
    zones: [
      { id: 'A1', name: 'Upper row', count: 4 },
      { id: 'B1', name: 'Lower row', count: 0 },
    ],
  }
}

describe('Spatial photo counts', () => {
  it('uses the eight analyzed photos for all shares, keeping skipped files out', async () => {
    const { labels } = canvas()
    const map = photoShelfMap(report(), 1.44, 0.76, 'sample')
    shelfFace(map)
    expect(labels).toEqual([
      'A1',
      'Upper row',
      '4 photos',
      '50.0%',
      'B1',
      'Lower row',
      '0 photos',
      '0.0%',
    ])
    const { file, text } = await parse(await makeShelfGlb(map))
    expect(file.scenes[0].extras).toEqual({
      schema: 'sightline-photo-shelf/1',
      unit: 'photos',
      rows: 2,
      cols: 1,
      width_m: 1.44,
      height_m: 0.76,
      origin: 'bottom left',
      axes: ['right facing display', 'up', 'into aisle'],
      synthetic: true,
      method: 'GPT-6.3 Astra in Codex · QR + detector',
      photos: 8,
      selected: 11,
      skipped: 3,
      on_shelf: 4,
      off: 1,
      unknown: 3,
      unresolved: false,
      scale: expect.objectContaining({
        maximum_share: 0.5,
        bars: 'Fraction of analyzed photos including unknown',
      }),
    })
    expect(file.nodes[0].extras).toEqual({ ...map.zones[0], share_of_photos: 0.5 })
    expect(file.nodes[1].extras).toEqual({ ...map.zones[1], share_of_photos: 0 })
    expect(text).not.toMatch(/_ms|duration|clip|pending|unreadable|different_size|duplicate|selection/)
  })

  it('labels the diagram with counts and shares and keeps every detail accessible on thin shelves', () => {
    const shelf = photoShelfMap(report(), 1.44, 0.76, 'sample')
    const view = (width: number) =>
      renderToStaticMarkup(
        createElement(ShelfOrbit, {
          shelf: { ...shelf, width },
          pose: null,
          selected: 'A1',
          pick: () => {},
          face: true,
        }),
      )
    expect(view(1.44)).toContain('>4 photos</text>')
    expect(view(1.44)).toContain('>A1 · 50.0%</text>')
    expect(view(0.1)).toContain('aria-label="A1 Upper row 4 photos · 50.0%"')
  })

  it('never promotes a file to synthetic or attributes a manual answer based on the model field', async () => {
    canvas()
    const source = report()
    source.selection = undefined
    source.period = {
      start: '2026-01-01T08:00',
      end: '2026-01-01T09:00',
      view: 'private view',
      display: 'private display',
      corners: [
        [0, 0],
        [1, 0],
        [1, 1],
        [0, 1],
      ],
      width: 1280,
      height: 720,
    }
    Object.assign(source.zones[0], { duration_ms: 1000, sample: 'private' })
    const map = photoShelfMap(source, 2.4, 1.2)
    expect(map.method).toEqual('Manual import (unverified)')
    expect(JSON.stringify(map)).not.toMatch(/private|corners|duration|2026|version|Astra/)
    Object.assign(map, { image: 'private', duration_ms: 1000 })
    Object.assign(map.zones[0], { sample: 'private', duration_ms: 1000 })
    const job = makeShelfGlb(map)
    map.zones[0].count = 2
    map.method = 'private'
    const { file, text } = await parse(await job)
    expect(file.scenes[0].extras.synthetic).toBeNull()
    expect(file.nodes[0].extras.count).toEqual(4)
    expect(text).not.toMatch(
      /private|corners|duration|2026-01-01|selected|skipped|Astra|"sample"|_ms|jpeg|"uri"/,
    )
    expect(photoShelfMap(source, 2, 1, 'practice')).toMatchObject({
      synthetic: true,
      method: 'Manual import (unverified)',
    })
    expect(photoShelfMap({ ...source, method: 'gaze' }, 2, 1, 'survey').method).toEqual('Gaze-LLE')
    expect(photoShelfMap({ ...source, method: 'astra' }, 2, 1).method).toContain('unverified')
  })

  it('distinguishes unknown from a zero count and uses singular and plural units', async () => {
    const { labels } = canvas()
    const map = photoShelfMap({ ...report(), selection: undefined }, 1.44, 0.76)
    map.zones[0].count = 0
    const unresolved = await parse(await makeShelfGlb({ ...map, on_shelf: 0, off: 0, unknown: 8 }))
    expect(unresolved.file.scenes[0].extras.unresolved).toBe(true)
    expect(labels).toContain('Unresolved')
    expect(labels).not.toContain('0 photos')
    labels.length = 0
    const away = await parse(await makeShelfGlb({ ...map, on_shelf: 0, off: 8, unknown: 0 }))
    expect(away.file.scenes[0].extras.unresolved).toBe(false)
    expect(labels).toContain('0 photos')
    map.zones[0].count = 1
    map.zones[1].count = 99
    shelfFace({ ...map, photos: 100, on_shelf: 100, off: 0, unknown: 0 })
    expect(labels).toEqual(expect.arrayContaining(['1 photo', '1.0%', '99 photos', '99.0%']))
  })

  it('rejects missing cells and inconsistent, fractional or out-of-range counts before painting', async () => {
    const { createElement } = canvas()
    const source = report()
    const map = photoShelfMap(source, 1.44, 0.76)
    for (const patch of [
      { photos: 0 },
      { photos: 101, selected: 101, unknown: 96 },
      { photos: 7 },
      { on_shelf: 3, unknown: 4 },
      { off: 0.5, unknown: 3.5 },
      { off: -1, unknown: 5 },
      { selected: 7 },
      { selected: 101 },
      { selected: 11.5 },
      { zones: [map.zones[0], map.zones[0]] },
      {
        zones: [
          { ...map.zones[0], count: 3.5 },
          { ...map.zones[1], count: 0.5 },
        ],
      },
      {
        zones: [
          { ...map.zones[0], count: 5 },
          { ...map.zones[1], count: -1 },
        ],
      },
    ])
      await expect(makeShelfGlb({ ...map, ...patch })).rejects.toThrow()
    source.selection!.pending++
    expect(() => photoShelfMap(source, 1.44, 0.76)).toThrow('selection')
    expect(createElement).not.toHaveBeenCalled()
  })
})
