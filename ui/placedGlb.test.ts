import { createRequire } from 'node:module'
import { afterEach, describe, expect, it, vi } from 'vitest'
import plans from '../docs/fixture-plans.json'
import visits from '../docs/visits.json'
import { inDomain, inShelf, type Basis } from './domain'
import type { PhotoShelfMap } from './glb'
import { photoShelfMap } from './photoShelf'
import { placedGlb, type PlacedPose } from './placedGlb'
import type { V3 } from './pose'
import { placeCounts, storePose, storeRecord, surfaceProbes } from './storePlan'

// Both independent tools ship as JavaScript without TypeScript declarations.
const load = createRequire(import.meta.url)
const { validateBytes } = load('gltf-validator')
const { GLTFLoader } = load('three/examples/jsm/loaders/GLTFLoader.js')
const { Vector3 } = load('three/src/math/Vector3.js')
const { Raycaster } = load('three/src/core/Raycaster.js')

// Record everything sent to the label renderer. A real 1-pixel PNG stands in for
// browser encoding so Khronos can inspect the embedded image as well as the mesh.
function canvas() {
  const labels: string[] = []
  const png = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
    'base64',
  )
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
    measureText: (s: string) => ({ width: s.length * 25 }),
    fillText: (s: string) => labels.push(s),
  }
  const createElement = vi.fn(() => ({
    getContext: () => pen,
    toBlob: (done: (blob: Blob) => void) => done(new Blob([png], { type: 'image/png' })),
  }))
  vi.stubGlobal('document', { createElement })
  vi.stubGlobal('self', globalThis)
  vi.stubGlobal('createImageBitmap', async () => ({ width: 1, height: 1 }))
  return { labels, createElement }
}
afterEach(() => vi.unstubAllGlobals())

function shelf(): PhotoShelfMap {
  return {
    width: 1.44,
    height: 0.76,
    rows: 2,
    cols: 2,
    unit: 'photos',
    method: 'private method',
    synthetic: true,
    selected: 10,
    photos: 8,
    on_shelf: 5,
    off: 1,
    unknown: 2,
    zones: ['A1', 'A2', 'B1', 'B2']
      .map((id, i) => ({
        id,
        name: 'private label ' + id,
        count: [4, 0, 1, 0][i],
      }))
      .reverse(),
  }
}
function pose(): PlacedPose {
  return {
    domain_id: 'example-store',
    fixture: 'chilled-04',
    revision: 'r7',
    basis: { origin: [8, 1.04, 6], right: [0, 0, -1], up: [0, 1, 0], aisle: [1, 0, 0] },
  }
}

async function inspect(blob: Blob) {
  expect(blob.type).toBe('model/gltf-binary')
  const data = await blob.arrayBuffer()
  const { issues } = await validateBytes(new Uint8Array(data))
  expect(issues, JSON.stringify(issues.messages)).toMatchObject({ numErrors: 0, numWarnings: 0 })
  const { scene, parser } = await new GLTFLoader().parseAsync(data, '')
  scene.updateMatrixWorld(true)
  return { scene, json: parser.json }
}

function near(actual: V3, expected: V3) {
  for (let i = 0; i < 3; i++) expect(actual[i]).toBeCloseTo(expected[i], 6)
}

describe('Placed photo panels', () => {
  const frames: Record<string, Basis> = {
    identity: { origin: [0, 0, 0], right: [1, 0, 0], up: [0, 1, 0], aisle: [0, 0, 1] },
    'quarter turn': pose().basis,
    'tilt and yaw': {
      origin: [-5.1, 0.8, 13],
      right: [0.8, 0, -0.6],
      up: [0.36, 0.8, 0.48],
      aisle: [0.48, -0.6, 0.64],
    },
  }
  it.each(Object.entries(frames))('round-trips all zones and the backing under %s', async (_, basis) => {
    canvas()
    const { scene } = await inspect(await placedGlb(shelf(), { ...pose(), basis }))
    expect(scene.children).toHaveLength(1)
    const [root] = scene.children
    expect(root.name).toBe('domain_from_shelf')
    expect(root.children).toHaveLength(5)
    near(root.localToWorld(new Vector3()).toArray(), basis.origin)
    for (const [i, id] of ['A1', 'A2', 'B1', 'B2'].entries()) {
      const zone = root.children[i]
      expect(zone.name).toBe(id)
      expect(zone.userData.id).toBe(id)
      const local: V3 = [i % 2 === 0 ? 0.36 : 1.08, i < 2 ? 0.57 : 0.19, 0]
      zone.geometry.computeBoundingBox()
      const centre = zone.geometry.boundingBox.getCenter(new Vector3())
      const world = zone.localToWorld(centre).toArray()
      near(world, inDomain(basis, local))
      near(inShelf(basis, world), local)
      const normal = new Vector3().fromBufferAttribute(zone.geometry.attributes.normal, 0)
      near(normal.transformDirection(zone.matrixWorld).toArray(), basis.aisle)
    }
    const backing = root.children[4]
    expect(backing.name).toBe('Backing')
    const rear = new Vector3().fromBufferAttribute(backing.geometry.attributes.position, 0)
    near(inShelf(basis, backing.localToWorld(rear).toArray()), [0, 0, -0.0114])
  })

  it('copies only declared IDs, a rigid matrix and aggregate values before encoding', async () => {
    const { labels } = canvas()
    const p = { ...pose(), sku: 'private sku', camera: 'private camera', verification: 'confirmed' }
    const s = { ...shelf(), shots: ['private image'], duration_ms: 123, period: 'private period' }
    Object.assign(s.zones[0], { sku: 'private product', sample: 'private observation' })
    const pending = placedGlb(s, p)
    expect(s.zones[0].name).toBe('private label B2')
    p.fixture = 'private change'
    p.basis.origin[0] = 100
    s.zones[0].count = 8
    s.photos = 42
    const { json } = await inspect(await pending)
    expect(json.scenes).toEqual([
      {
        nodes: [0],
        extras: {
          schema: 'sightline-placed-shelf/1',
          synthetic: true,
          unit: 'photos',
          width_m: 1.44,
          height_m: 0.76,
          rows: 2,
          cols: 2,
          origin: 'bottom left',
          axes: ['right facing display', 'up', 'into aisle'],
          photos: 8,
          selected: 10,
          skipped: 2,
          on_shelf: 5,
          off: 1,
          unknown: 2,
          unresolved: false,
          scale: expect.objectContaining({ maximum_share: 0.5 }),
        },
      },
    ])
    expect(json.nodes[0]).toEqual({
      name: 'domain_from_shelf',
      matrix: [0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 8, 1.04, 6, 1],
      children: [1, 2, 3, 4, 5],
      extras: {
        domain_id: 'example-store',
        fixture: 'chilled-04',
        revision: 'r7',
        verification: 'caller-declared',
      },
    })
    for (const [i, id] of ['A1', 'A2', 'B1', 'B2'].entries()) {
      const count = [4, 0, 1, 0][i]
      expect(json.nodes[i + 1]).toEqual({
        name: id,
        mesh: i,
        extras: { id, count, share_of_photos: count / 8 },
      })
    }
    expect(json.nodes[5]).toEqual({ name: 'Backing', mesh: 4 })
    expect(JSON.stringify(json)).not.toMatch(/private|sku|camera|shots|product|_ms|period|method|"uri"/)
    expect(labels.filter(Boolean)).toEqual([
      'A1',
      '4 photos',
      '50.0%',
      'A2',
      '0 photos',
      '0.0%',
      'B1',
      '1 photo',
      '12.5%',
      'B2',
      '0 photos',
      '0.0%',
    ])
  })

  it('matches the map and surface probes for both layouts and both readers', async () => {
    const { labels } = canvas()
    for (const [index, { report }] of visits.reports.entries()) {
      const match = placeCounts(plans[index % 2], report)
      if (!match.ok) throw Error(match.issues.join(', '))
      const p = match.placed
      const record = storeRecord(p)
      const { width_m, height_m } = record.measured_grid
      const model = photoShelfMap(p.report, width_m, height_m, 'sample')
      const { scene, json } = await inspect(await placedGlb(model, storePose(p)))
      const { domain_id, fixture, revision, verification } = record
      expect(json.nodes[0].extras).toEqual({ domain_id, fixture, revision, verification })
      expect(json.scenes[0].extras).toMatchObject({ ...record.totals, synthetic: record.synthetic })
      const text = JSON.stringify([json, labels])
      const period = p.report.period
      for (const value of [
        p.plan.location.lookup.sku,
        period.view,
        period.start,
        period.end,
        ...p.report.zones.map((z) => z.name),
      ])
        expect(text).not.toContain(value)
      // Probe requests encode row-major matrices. Their local +Z is the test ray.
      const { probes } = surfaceProbes(p)
      expect(probes).toHaveLength(record.zones.length)
      for (const [i, probe] of probes.entries()) {
        const r = probe.request.ray
        const from = new Vector3(r[3], r[7], r[11])
        const direction = new Vector3(r[2], r[6], r[10])
        const [hit] = new Raycaster(from, direction).intersectObject(scene, true)
        const { id, count, centre_m, corners_m } = record.zones[i]
        expect(hit.object.userData).toMatchObject({ id, count })
        expect(hit.object.name).toBe(probe.zone)
        expect(hit.distance).toBeCloseTo(0.24, 6)
        near(hit.point.toArray(), centre_m)
        const positions = hit.object.geometry.attributes.position
        const vertices = Array.from({ length: positions.count }, (_, v) =>
          hit.object.localToWorld(new Vector3().fromBufferAttribute(positions, v)),
        )
        for (const corner of corners_m) {
          const point = new Vector3(...corner)
          expect(vertices.some((vertex) => vertex.distanceTo(point) < 1e-6)).toBe(true)
        }
      }
    }
  })

  it('retains unknown provenance and unresolved totals without inventing a selection', async () => {
    const { labels } = canvas()
    const s = shelf()
    const { json } = await inspect(
      await placedGlb(
        {
          ...s,
          synthetic: null,
          selected: undefined,
          unknown: 8,
          on_shelf: 0,
          off: 0,
          zones: s.zones.map((z) => ({ ...z, count: 0 })),
        },
        pose(),
      ),
    )
    const totals = json.scenes[0].extras
    expect(totals).toMatchObject({ synthetic: null, unresolved: true, unknown: 8, on_shelf: 0 })
    expect(totals).not.toHaveProperty('selected')
    expect(totals).not.toHaveProperty('skipped')
    expect(labels).toContain('Unresolved')
    expect(labels).not.toContain('0 photos')
  })

  it('rejects corrupt, scaled, sheared or reflected frames before drawing', async () => {
    const { createElement } = canvas()
    const p = pose()
    for (const patch of [
      { origin: [0, NaN, 0] },
      { origin: [Infinity, 0, 0] },
      { origin: [0, 0, 1_000_001] },
      { origin: [0, 1] },
      { origin: [0, 0, 0, 1] },
      { origin: Array(3) },
      { right: [0, 0, 0] },
      { right: [0, 0, -2] },
      { up: [0.6, 0.8, 0] },
      { aisle: [-1, 0, 0] },
      { aisle: [1, 0, NaN] },
      { aisle: [0, 1, 0] },
    ]) {
      const basis = { ...p.basis, ...patch } as Basis
      await expect(placedGlb(shelf(), { ...p, basis })).rejects.toThrow()
    }
    expect(createElement).not.toHaveBeenCalled()
  })

  it('rejects unsafe IDs, video, invalid grids and inconsistent counts before drawing', async () => {
    const { createElement } = canvas()
    for (const patch of [
      { domain_id: '' },
      { revision: ' r1' },
      { fixture: 'X\nY' },
      { fixture: 'X'.repeat(129) },
    ])
      await expect(placedGlb(shelf(), { ...pose(), ...patch })).rejects.toThrow()
    for (const patch of [{ unit: 'time' }, { rows: 0 }, { photos: 7 }, { selected: 6 }])
      await expect(placedGlb({ ...shelf(), ...patch } as PhotoShelfMap, pose())).rejects.toThrow()
    expect(createElement).not.toHaveBeenCalled()
  })
})
