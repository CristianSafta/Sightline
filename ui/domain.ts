/** Offline join between a surveyed shelf, a lookup context and the unmodified
 * SKU -> {x,y,z} position map. This module also runs directly under Node. */
import type { V3 } from './pose'

type Binding = { domain_id: string; fixture: string; revision: string }
type Position = { x?: number; y?: number; z?: number }
export type Reference = Binding & {
  coordinate_frame: 'right-handed-metres' | 'unknown'
  width_m: number
  height_m: number
  rows: number
  columns: number
  // Independently surveyed front face TL,TR,BR,BL and one off-plane landmark.
  corners_m: [V3, V3, V3, V3]
  aisle: { shelf_m: V3; domain_m: V3 } | null
}
export type Mapping = {
  schema: 'sightline-location-input/1'
  synthetic: boolean
  shelf: Reference | null
  lookup: Binding & {
    sku: string
    position_reference: 'display-front' | 'unknown'
    margin_m: number
    on_navmesh: { x: number; z: number; y?: number; yaw?: number } | null
  }
  positions: Record<string, Position | null>
}

export const reasons = {
  ready: 'The product point lies inside one shelf zone.',
  anchor: 'Locate the display in the domain before assigning a row.',
  frame: 'Confirm the domain axes, units and which point on the product the coordinates describe.',
  binding:
    'Check the domain, fixture and plan revision. The lookup and shelf must refer to the same layout.',
  missing: 'No position was returned for the requested SKU. A robot stop cannot supply it.',
  incomplete: 'The raw position is missing a coordinate. Do not substitute zero.',
  geometry: 'The measured corners do not fit the stated shelf dimensions.',
  witness: 'Verify a point in front of the shelf. Four corners cannot rule out reversed depth.',
  outside: 'The point lies outside this display or too far from its front face.',
  boundary: 'The margin reaches a zone boundary. Check the position before choosing a slot.',
} as const
export type Reason = keyof typeof reasons

// The trial is intentionally conservative. These tolerances are engineering
// choices for the example, not accuracy claims about a real deployment.
export const limits = { corner_m: 0.01, witness_m: 0.02, min_aisle_m: 0.1, front_m: 0.05 }
const controls = /[\p{C}\p{Zl}\p{Zp}]/u
const own = (x: object, key: string) => Object.hasOwn(x, key)
function object(x: unknown): asserts x is Record<string, unknown> {
  if (x === null || typeof x !== 'object' || Array.isArray(x)) throw Error('Expected a JSON object.')
}
function layout(x: unknown, required: string, optional = '') {
  object(x)
  const keys = required ? required.split(' ') : []
  const allowed = new Set([...keys, ...(optional ? optional.split(' ') : [])])
  if (keys.some((k) => !own(x, k)) || Object.keys(x).some((k) => !allowed.has(k)))
    throw Error('Unexpected or missing fields. Check the example input.')
}
function identifier(x: unknown) {
  if (typeof x !== 'string' || !x || x.length > 128 || x.trim() !== x || controls.test(x))
    throw Error('Use an explicit ID without surrounding spaces or control characters.')
}
const finite = (n: unknown, lo = -1_000_000, hi = 1_000_000): n is number =>
  typeof n === 'number' && Number.isFinite(n) && n >= lo && n <= hi
function vector(p: V3) {
  if (!Array.isArray(p) || p.length !== 3 || !p.every((n) => finite(n)))
    throw Error('Every survey point needs three finite coordinates.')
}
function binding(p: Binding) {
  identifier(p.domain_id)
  identifier(p.fixture)
  identifier(p.revision)
}
function position(p: Position, nav = false) {
  if (nav) layout(p, 'x z', 'y yaw')
  else layout(p, '', 'x y z')
  if (!Object.values(p).every((n) => finite(n))) throw Error('Expected finite numeric coordinates.')
}
export function validate(input: unknown): Mapping {
  layout(input, 'schema synthetic shelf lookup positions')
  const p = input as Mapping
  if (p.schema !== 'sightline-location-input/1' || typeof p.synthetic !== 'boolean')
    throw Error('Use a Sightline location input file.')
  const { lookup, shelf, positions } = p
  layout(lookup, 'domain_id fixture revision sku position_reference margin_m on_navmesh')
  binding(lookup)
  identifier(lookup.sku)
  if (
    !['display-front', 'unknown'].includes(lookup.position_reference) ||
    !finite(lookup.margin_m, 0.001, 1)
  )
    throw Error('Declare a position reference and a margin between 0.001 and 1 metre.')
  if (lookup.on_navmesh !== null) position(lookup.on_navmesh, true)
  if (shelf !== null) {
    layout(
      shelf,
      'domain_id fixture revision coordinate_frame width_m height_m rows columns corners_m aisle',
    )
    binding(shelf)
    if (
      !['right-handed-metres', 'unknown'].includes(shelf.coordinate_frame) ||
      ![shelf.width_m, shelf.height_m].every((n) => finite(n, 0.1, 20)) ||
      ![shelf.rows, shelf.columns].every((n) => Number.isInteger(n) && n >= 1 && n <= 4)
    )
      throw Error('Check the declared frame, display dimensions and 1–4 rows and columns.')
    if (!Array.isArray(shelf.corners_m) || shelf.corners_m.length !== 4)
      throw Error('Include all four measured corners, starting at upper left.')
    shelf.corners_m.forEach(vector)
    if (shelf.aisle !== null) {
      layout(shelf.aisle, 'shelf_m domain_m')
      vector(shelf.aisle.shelf_m)
      vector(shelf.aisle.domain_m)
    }
  }
  object(positions)
  if (Object.keys(positions).length > 512) throw Error('Include at most 512 returned positions.')
  for (const [sku, point] of Object.entries(positions)) {
    identifier(sku)
    if (point !== null) position(point)
  }
  return p
}
export const maxLookupBytes = 128 * 1024
export function readMapJson(bytes: Uint8Array): unknown {
  if (!bytes.length || bytes.length > maxLookupBytes)
    throw Error('Choose a location JSON up to 128 KiB.')
  try {
    const raw = new TextDecoder('utf-8', { fatal: true }).decode(bytes)
    const data = JSON.parse(raw)
    const count = (s: string) => s.match(/"(?:[^"\\]|\\.)*"/g)?.length ?? 0
    // Duplicate object keys disappear during parsing, including escaped spellings.
    if (count(raw) !== count(JSON.stringify(data))) throw Error()
    return data
  } catch {
    throw Error('Choose a valid UTF-8 JSON file without duplicate fields.')
  }
}

const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
const times = (p: V3, f: number): V3 => [p[0] * f, p[1] * f, p[2] * f]
const cross = ([a, b, c]: V3, [x, y, z]: V3): V3 => [b * z - c * y, c * x - a * z, a * y - b * x]
function unit(a: V3): V3 | null {
  const d = Math.hypot(...a)
  return d > 1e-6 ? times(a, 1 / d) : null
}
const decimal = (v: number) => Math.round(v * 1e9) / 1e9
const point = (v: V3): V3 => [decimal(v[0]), decimal(v[1]), decimal(v[2])]
const distance = (a: V3, b: V3) => Math.hypot(...sub(a, b))
export type Basis = { origin: V3; right: V3; up: V3; aisle: V3 }
export function inShelf(b: Basis, v: V3): V3 {
  const offset = sub(v, b.origin)
  return [dot(offset, b.right), dot(offset, b.up), dot(offset, b.aisle)]
}
export function inDomain(b: Basis, [x, y, z]: V3): V3 {
  const shift = (i: number) => b.origin[i] + b.right[i] * x + b.up[i] * y + b.aisle[i] * z
  return [shift(0), shift(1), shift(2)]
}
export function derive(s: Reference): Basis | null {
  const [tl, , br, origin] = s.corners_m
  const right = unit(sub(br, origin))
  if (!right) return null
  const rise = sub(tl, origin)
  const up = unit(sub(rise, times(right, dot(rise, right))))
  if (!up) return null
  return { origin, right, up, aisle: cross(right, up) }
}
export type LocationResult = {
  schema: 'sightline-location-result/1'
  synthetic: boolean
  sku: string
  domain_id: string
  fixture: string
  revision: string
  decision: Reason
  zone: string | null
  product_m: V3 | null
  shelf_m: V3 | null
  corner_error_m: number | null
  witness_error_m: number | null
  clearance_m: number | null
  margin_m: number
}
export function locate(input: unknown): LocationResult {
  const { lookup: q, shelf: s, positions, synthetic } = validate(input)
  const out: LocationResult = {
    schema: 'sightline-location-result/1',
    synthetic,
    sku: q.sku,
    domain_id: q.domain_id,
    fixture: q.fixture,
    revision: q.revision,
    decision: 'anchor',
    zone: null,
    product_m: null,
    shelf_m: null,
    corner_error_m: null,
    witness_error_m: null,
    clearance_m: null,
    margin_m: q.margin_m,
  }
  const decide = (decision: Reason): LocationResult => ({ ...out, decision })
  if (!s) return decide('anchor')
  if (q.domain_id !== s.domain_id || q.fixture !== s.fixture || q.revision !== s.revision)
    return decide('binding')
  if (q.position_reference !== 'display-front' || s.coordinate_frame !== 'right-handed-metres')
    return decide('frame')
  // Only the original SKU-keyed map contains the input to this decision.
  // A client object with missing axes already filled with zero loses information.
  const p = own(positions, q.sku) ? positions[q.sku] : undefined
  if (!p) return decide('missing')
  if (p.x === undefined || p.y === undefined || p.z === undefined) return decide('incomplete')
  out.product_m = [p.x, p.y, p.z]
  const b = derive(s)
  if (!b) return decide('geometry')
  const w = s.width_m,
    h = s.height_m
  const corners: V3[] = [
    [0, h, 0],
    [w, h, 0],
    [w, 0, 0],
    [0, 0, 0],
  ]
  const err = Math.max(...s.corners_m.map((pt, i) => distance(pt, inDomain(b, corners[i]))))
  out.corner_error_m = decimal(err)
  if (err > limits.corner_m + 1e-9) return decide('geometry')
  const a = s.aisle
  if (!a || a.shelf_m[2] < limits.min_aisle_m) return decide('witness')
  const check = distance(a.domain_m, inDomain(b, a.shelf_m))
  out.witness_error_m = decimal(check)
  if (check > limits.witness_m + 1e-9) return decide('witness')
  const local = inShelf(b, out.product_m)
  out.shelf_m = point(local)
  const [x, y, z] = local
  const margin = q.margin_m + Math.max(err, check)
  out.margin_m = decimal(margin)
  if (x < -1e-9 || y < -1e-9 || x > w + 1e-9 || y > h + 1e-9 || Math.abs(z) > limits.front_m + 1e-9)
    return decide('outside')
  const width = w / s.columns,
    height = h / s.rows
  const dx = x / width,
    dy = (h - y) / height
  const clearance = Math.min(
    Math.abs(dx - Math.round(dx)) * width,
    Math.abs(dy - Math.round(dy)) * height,
    limits.front_m - Math.abs(z),
  )
  out.clearance_m = decimal(Math.max(0, clearance))
  if (clearance <= margin + 1e-9) return decide('boundary')
  out.zone = String.fromCharCode(65 + Math.floor(dy)) + (1 + Math.floor(dx))
  return decide('ready')
}
