import { describe, expect, it } from 'vitest'
import scene from '../demo/scene.json'
import type { Layout, Point } from './api'
import { gridSnapshot, readGrid, type ShelfGrid } from './shelfGrid'

const [left, top, right, bottom] = scene.layout.head
const layout: Layout = {
  ...scene.layout,
  head: [left, top, right, bottom],
  corners: scene.layout.corners.map(([x, y]) => [x, y]),
}
const size = { width: 1280, height: 720 }
const sample: ShelfGrid = {
  schema: 'sightline-grid-v1',
  rows: layout.rows,
  cols: layout.cols,
  ...size,
  corners: layout.corners,
}
const file = (...parts: BlobPart[]) => new File(parts, 'grid.json', { type: 'application/json' })
const json = JSON.stringify(sample)

describe('reusable shelf grid', () => {
  it('copies only the sample geometry, with no names, head, targets, method or photo data', async () => {
    const source = { ...layout, method: 'manual', targets: ['A2'] }
    const photo = { ...size, image: 'private', digest: 'private' }
    const grid = gridSnapshot(source, photo)
    expect(grid).toStrictEqual(sample)
    expect(await readGrid(file(JSON.stringify(grid, null, 2)))).toStrictEqual(sample)
    grid.corners[0][0] = 0
    expect(layout.corners[0][0]).toBe(0.327143)
  })

  it('preserves full precision and inclusive limits on a skewed outline', async () => {
    const corners: Point[] = [
      [0, 0.01736498901234567],
      [0.9123456789012345, 0],
      [1, 0.9895614230012345],
      [0.00351468123456789, 1],
    ]
    const grid = gridSnapshot({ ...layout, rows: 1, cols: 4, corners }, { width: 96, height: 1280 })
    expect(grid.corners).toStrictEqual(corners)
    expect(await readGrid(file(JSON.stringify(grid).padEnd(8192)))).toStrictEqual(grid)
  })

  it('checks the same geometry before download', () => {
    expect(() => gridSnapshot({ ...layout, rows: 5 }, size)).toThrow()
    expect(() => gridSnapshot({ ...layout, corners: [...layout.corners].reverse() }, size)).toThrow()
    expect(() => gridSnapshot(layout, { ...size, height: NaN })).toThrow()
  })

  it('rejects extra, missing and repeated fields, including Unicode escapes', async () => {
    for (const field of ['names', 'head', 'method', 'image', 'digest', 'targets', '__proto__']) {
      await expect(readGrid(file(JSON.stringify({ ...sample, [field]: null })))).rejects.toThrow()
    }
    for (const field of Object.keys(sample))
      await expect(readGrid(file(JSON.stringify({ ...sample, [field]: undefined })))).rejects.toThrow()
    for (const key of ['rows', 'r\\u006fws'])
      await expect(readGrid(file('{"' + key + '":4,' + json.slice(1)))).rejects.toThrow(/duplicate/)
    await expect(readGrid(file(json.replace('"rows"', '"r\\u006fws"')))).resolves.toEqual(sample)
  })

  it('rejects invalid numbers, dimensions and grid shapes', async () => {
    const [a, b, c, d] = sample.corners
    for (const patch of [
      { schema: 'sightline-grid-v2' },
      { width: 95 },
      { width: 1281 },
      { height: 719.5 },
      { height: '720' },
      { rows: 0 },
      { rows: '2' },
      { cols: 5 },
      { cols: 1.5 },
      { corners: null },
      { corners: [a, b, c] },
      { corners: [a, b, c, d, a] },
      { corners: [d, c, b, a] },
      { corners: [a, c, b, d] },
      { corners: [a, a, c, d] },
      { corners: sample.corners.map(([x, y]) => [x / 10, y / 10]) },
      ...[null, {}, [0], [0, 0, 1], ['0', 0], [-0.01, 0], [0, 1.01]].map((p) => ({
        corners: [p, b, c, d],
      })),
    ]) {
      await expect(readGrid(file(JSON.stringify({ ...sample, ...patch })))).rejects.toThrow()
    }
    await expect(readGrid(file(json.replace(String(a[0]), '1e999')))).rejects.toThrow()
  })

  it('rejects empty, oversized, malformed and non-UTF-8 input', async () => {
    await expect(readGrid(file())).rejects.toThrow(/8 KiB/)
    await expect(readGrid(file(json.padEnd(8193)))).rejects.toThrow(/8 KiB/)
    for (const source of ['null', '[]', '{}', json + json, json.slice(1)])
      await expect(readGrid(file(source))).rejects.toThrow()
    await expect(readGrid(file('{"', new Uint8Array([0xc0, 0x80]), '":0}'))).rejects.toThrow(/UTF-8/)
  })
})
