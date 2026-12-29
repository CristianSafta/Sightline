import type { Layout } from './api'
import { downloadJson } from './portable'
import { validQuad } from './utils'

const schema = 'sightline-grid-v1'
const fields = ['schema', 'rows', 'cols', 'width', 'height', 'corners']
type Size = { width: number; height: number }
export type ShelfGrid = Size & Pick<Layout, 'rows' | 'cols' | 'corners'> & { schema: typeof schema }

const integer = (n: number, min: number, max: number) => Number.isInteger(n) && n >= min && n <= max
const coordinate = (n: number) => Number.isFinite(n) && n >= 0 && n <= 1

export function checkedGrid(value: unknown): ShelfGrid {
  const grid = value as ShelfGrid
  if (
    !grid ||
    typeof grid !== 'object' ||
    Array.isArray(grid) ||
    Object.keys(grid).length !== fields.length ||
    !fields.every((key) => Object.hasOwn(grid, key)) ||
    grid.schema !== schema
  )
    throw Error('Choose a Grid JSON file exported from Sightline.')
  const { rows, cols, width, height, corners } = grid
  if (!integer(rows, 1, 4) || !integer(cols, 1, 4))
    throw Error('The shelf must have 1 to 4 rows and 1 to 4 columns.')
  if (!integer(width, 96, 1280) || !integer(height, 96, 1280))
    throw Error('Each image dimension must be between 96 and 1280 pixels.')
  if (
    !Array.isArray(corners) ||
    corners.length !== 4 ||
    !Array.from(corners).every(
      (p) => Array.isArray(p) && p.length === 2 && coordinate(p[0]) && coordinate(p[1]),
    ) ||
    !validQuad(corners)
  )
    throw Error('The four corners must form a clockwise shelf outline inside the photo.')
  return { schema, rows, cols, width, height, corners: corners.map(([x, y]) => [x, y]) }
}

export function gridSnapshot({ rows, cols, corners }: Layout, { width, height }: Size): ShelfGrid {
  return checkedGrid({ schema, rows, cols, width, height, corners })
}

export async function readGrid(file: File): Promise<ShelfGrid> {
  if (!file.size || file.size > 8 * 1024) throw Error('Choose a non-empty Grid JSON file up to 8 KiB.')
  let source: string
  let data: unknown
  try {
    source = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
    data = JSON.parse(source)
  } catch {
    throw Error('Could not read this grid. Choose a UTF-8 JSON file.')
  }
  const grid = checkedGrid(data)
  // JSON.parse keeps the last copy of a repeated key, including escaped spellings.
  // The validated format contains just six keys and one string value (the schema).
  if (source.match(/"(?:[^"\\]|\\.)*"/g)?.length !== fields.length + 1)
    throw Error('This grid contains duplicate fields. Choose an unmodified Grid JSON file.')
  return grid
}

export function downloadGrid(layout: Layout, size: Size): void {
  downloadJson(gridSnapshot(layout, size), 'sightline-grid.json')
}
