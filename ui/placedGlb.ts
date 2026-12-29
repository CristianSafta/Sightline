import type { Basis } from './domain'
import { shelfAsset, type PhotoShelfMap } from './glb'
import type { V3 } from './pose'

export type PlacedPose = {
  domain_id: string
  fixture: string
  revision: string
  basis: Basis
}

// Use the same ID and survey coordinate limits as the location input.
const validId = (id: string) =>
  typeof id === 'string' &&
  !!id &&
  id.length <= 128 &&
  id.trim() === id &&
  !/[\p{C}\p{Zl}\p{Zp}]/u.test(id)

function vector(v: V3): V3 {
  if (!Array.isArray(v) || v.length !== 3) throw Error('Each placement vector needs three coordinates.')
  const copy: V3 = [v[0], v[1], v[2]]
  if (!copy.every((n) => Number.isFinite(n) && Math.abs(n) <= 1_000_000))
    throw Error('Check the placement coordinates in metres.')
  return copy
}

function domainFromShelf(basis: Basis) {
  const origin = vector(basis.origin)
  const axes = [basis.right, basis.up, basis.aisle].map(vector)
  const [right, up, aisle] = axes
  // Test the Gram matrix and the sign of the determinant separately. A reflected
  // aisle axis can fit every point on the front face while reversing the backing.
  const dot = (u: V3, v: V3) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2]
  const rigid = axes.every((u, i) => axes.every((v, j) => Math.abs(dot(u, v) - Number(i === j)) <= 1e-6))
  const [a, b, c] = right
  const [x, y, z] = up
  if (!rigid || dot([b * z - c * y, c * x - a * z, a * y - b * x], aisle) <= 0)
    throw Error('Use orthonormal, right-handed placement axes.')
  // glTF 2.0 §5.25.4 stores the four columns consecutively.
  return [...right, 0, ...up, 0, ...aisle, 0, ...origin, 1]
}

/** The caller checks the physical placement and supplies non-personal layout IDs. */
export async function placedGlb(shelf: PhotoShelfMap, pose: PlacedPose): Promise<Blob> {
  if (shelf.unit !== 'photos') throw Error('Placement requires aggregate photo counts.')
  const { domain_id, fixture, revision, basis } = pose
  if (![domain_id, fixture, revision].every(validId))
    throw Error(
      'Supply a domain ID, fixture and revision without surrounding spaces or control characters.',
    )
  const matrix = domainFromShelf(basis)
  const { json, pack } = await shelfAsset(shelf, 'ids')
  const { method: _, ...totals } = json.scenes[0].extras
  const children = json.nodes.map((node) => {
    if (!('extras' in node)) return node // Backing
    const { name, mesh, extras } = node
    if (!('count' in extras)) throw Error('Placement requires aggregate photo counts.')
    const { id, count, share_of_photos } = extras
    return { name, mesh, extras: { id, count, share_of_photos } }
  })
  const root = {
    name: 'domain_from_shelf',
    matrix,
    children: children.map((_, i) => i + 1),
    extras: { domain_id, fixture, revision, verification: 'caller-declared' },
  }
  return pack({
    ...json,
    scenes: [{ nodes: [0], extras: { ...totals, schema: 'sightline-placed-shelf/1' } }],
    nodes: [root, ...children],
  })
}
