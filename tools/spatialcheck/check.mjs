/** Replay the six synthetic surface probes, with optional local upstream verification. */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { parseArgs } from 'node:util'
import { Matrix4, Raycaster, Vector3 } from 'three'
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js'
import domain from '../../docs/domain-example.json' with { type: 'json' }
import input from './probes.json' with { type: 'json' }
import recorded from './responses.json' with { type: 'json' }

const {
  values: { upstream },
} = parseArgs({ options: { upstream: { type: 'string' } } })
const obj = readFileSync(new URL('shelf.obj', import.meta.url), 'utf8')
const { shelf } = domain
const { probes } = input
function near(a, b) {
  assert.ok(
    Number.isFinite(a) && Number.isFinite(b) && Math.abs(a - b) < 1e-9,
    `Expected ${b}, got ${a}`,
  )
}

// Interpolate the example's four measured corners, splitting each row into thirds.
function verifyPlacement() {
  assert.equal(domain.synthetic, true)
  assert.equal(input.synthetic, true)
  assert.equal(input.schema, 'sightline-surface-probes/1')
  assert.equal(input.fixture, shelf.fixture)
  assert.equal(input.revision, shelf.revision)
  assert.equal(shelf.coordinate_frame, 'right-handed-metres')
  assert.equal(shelf.rows, 2)
  assert.equal(probes.length, 6)
  const [tl, tr, br, bl] = shelf.corners_m.map((p) => new Vector3(...p))
  near(tl.distanceTo(tr), shelf.width_m)
  near(tl.distanceTo(bl), shelf.height_m)
  const right = tr.clone().sub(tl).normalize()
  const up = tl.clone().sub(bl).normalize()
  const outward = right.clone().cross(up).normalize()
  const [x, y, d] = shelf.aisle.shelf_m
  near(d, 0.24)
  const aisle = bl.clone().addScaledVector(right, x).addScaledVector(up, y).addScaledVector(outward, d)
  near(aisle.distanceTo(new Vector3(...shelf.aisle.domain_m)), 0)

  for (const [i, { zone, expected_m, request }] of probes.entries()) {
    assert.equal(zone, `${i < 3 ? 'A' : 'B'}${1 + (i % 3)}`)
    assert.equal(request.domainId, shelf.domain_id)
    const u = ((i % 3) + 0.5) / 3
    const v = (Math.floor(i / 3) + 0.5) / 2
    const centre = tl.clone().lerp(tr, u).lerp(bl.clone().lerp(br, u), v)
    assert.equal(expected_m.length, 3)
    centre.toArray().forEach((value, j) => near(expected_m[j], value))
    const pose = new Matrix4().makeBasis(right.clone().negate(), up, outward.clone().negate())
    pose.setPosition(centre.addScaledVector(outward, d))
    assert.ok(Array.isArray(request.ray) && request.ray.length === 16)
    pose
      .transpose()
      .toArray()
      .forEach((value, j) => near(request.ray[j], value))
  }
}

// Independent path: use the viewer's OBJ loader and read the two columns directly.
function localCast(text) {
  const scene = new OBJLoader().parse(text)
  return ({ ray }) => {
    const origin = new Vector3(ray[3], ray[7], ray[11])
    const direction = new Vector3(ray[2], ray[6], ray[10])
    const hits = new Raycaster(origin, direction).intersectObject(scene).map((hit) => ({
      name: hit.object.name,
      faceIndex: hit.faceIndex,
      point: hit.point,
      normal: hit.face.normal,
      distance: hit.distance,
    }))
    return JSON.parse(JSON.stringify({ message: 'Success', data: { hits } }))
  }
}

async function check(prepare) {
  const cast = prepare(obj)
  const results = {}
  for (const { zone, expected_m, request } of probes) {
    const body = await cast(request)
    assert.equal(body.data.hits.length, 2, `Expected a cell and backing at ${zone}`)
    const [front, backing] = body.data.hits
    assert.equal(front.name, `${zone}:0`)
    assert.equal(front.faceIndex, 0)
    assert.deepEqual([front.point.x, front.point.y, front.point.z], expected_m)
    assert.deepEqual(front.normal, { x: 1, y: 0, z: 0 })
    near(front.distance, 0.24)
    assert.equal(backing.name, 'backing:0')
    assert.ok(front.distance < backing.distance)
    results[zone] = body
  }
  assert.deepEqual(results, recorded)

  // The wrong matrix order or a ray toward the aisle misses this shelf entirely.
  const { request } = probes[0]
  const transposed = new Matrix4().fromArray(request.ray).transpose().toArray()
  // Negate the right and forward columns together to keep a proper rotation.
  const reversed = request.ray.map((n, i) => (i % 2 === 0 ? -n : n))
  for (const ray of [transposed, reversed]) {
    assert.deepEqual((await cast({ ...request, ray })).data.hits, [])
  }
  // Move the backing in front. A search for any matching hit would still find A1.
  const blocked = prepare(obj.replaceAll('v 7.88 ', 'v 8.12 '))
  const { data } = await blocked(request)
  assert.deepEqual(
    data.hits.map((hit) => hit.name),
    ['backing:0', 'A1:0'],
  )
}

verifyPlacement()
await check(localCast)
console.log('Six cell centres and three controls passed with local OBJLoader replay.')
if (upstream !== undefined) {
  assert.ok(upstream, 'Expected a local source directory after --upstream')
  const { loadRoute } = await import('./upstream.mjs')
  await check(loadRoute(upstream))
  console.log('All results matched the pinned Auki raycast route with in-memory domain data.')
}
