/** Exercise the exporter and an independent renderer in a network-disabled browser. */
import { chromium } from '@playwright/test'
import { build } from 'vite'
import validator from 'gltf-validator'
import { join, resolve } from 'node:path'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const folder = resolve('.local/glb')
mkdirSync(folder, { recursive: true })
const viewer = resolve('.local/glb-validator-entry.mjs')
writeFileSync(
  viewer,
  `
  export {makeShelfGlb,shelfFace} from '../ui/glb.ts'
  export {photoShelfMap} from '../ui/photoShelf.ts'
  export {createSolver,demoLens} from '../ui/pose.ts'
  export {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'
  export {WebGLRenderer,Vector3,Box3,DirectionalLight,AmbientLight,OrthographicCamera,
    PerspectiveCamera,Raycaster,TextureLoader,SRGBColorSpace,Scene} from 'three'
`,
)
const bundles = await build({
  configFile: false,
  publicDir: false,
  logLevel: 'error',
  build: { write: false, lib: { entry: viewer, name: 'viewer', formats: ['iife'] } },
})
const script = [bundles].flat()[0].output.find((c) => c.type === 'chunk').code
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
const errors = []
const read = (path) => JSON.parse(readFileSync(path, 'utf8').replace(/^\uFEFF/, ''))
function report(root) {
  const { layout, duration_ms } = read(join(root, 'scene.json'))
  const run = read(join(root, 'video.json'))
  const time = (id) =>
    run.observations.filter((o) => o.zone === id).reduce((n, o) => n + o.end_ms - o.start_ms, 0)
  return {
    width: 1.44,
    height: 0.76,
    rows: layout.rows,
    cols: layout.cols,
    zones: Object.entries(layout.names)
      .sort()
      .map(([id, name]) => ({ id, name, duration_ms: time(id) })),
    duration_ms,
    off_ms: time('off'),
    unknown_ms: time('unknown'),
    synthetic: true,
    method: run.model,
  }
}

try {
  const page = await browser.newPage({ offline: true, viewport: { width: 1280, height: 720 } })
  page.on('request', (request) => {
    if (/^https?:/.test(request.url())) errors.push(request.url())
  })
  page.on('pageerror', (e) => errors.push(e.message))
  await page.setContent('<body style="margin:0"></body>')
  await page.addScriptTag({ content: script })
  const registration = {
    module: readFileSync('spatial/sightline_pose.wasm').toString('base64'),
    pixels: read('demo/scene.json').layout.corners.map(([x, y]) => [1280 * x, 720 * y]),
    plate: 'data:image/webp;base64,' + readFileSync('demo/empty.webp').toString('base64'),
  }

  // Reuse the marked corners and aggregate saved by the actual QR batch.
  const batch = read('docs/batch-results.json')
  const replay = read('docs/batch-replay.json')
  assert.equal(batch.inputs_sha256, replay.inputs_sha256)
  const registeredPhotos = {
    ...registration,
    pixels: batch.cases[0].layout.corners.map(([x, y]) => [1280 * x, 720 * y]),
  }
  const photos = await page.evaluate((r) => viewer.photoShelfMap(r, 1.44, 0.76, 'sample'), replay.report)
  const base = report('demo')
  const large = {
    ...base,
    rows: 4,
    cols: 4,
    duration_ms: 16000,
    off_ms: 0,
    unknown_ms: 0,
    zones: Array.from({ length: 16 }, (_, i) => ({
      id: 'ABCD'[Math.floor(i / 4)] + ((i % 4) + 1),
      name: 'Crème brûlée · limited edition',
      duration_ms: 1000,
    })),
  }
  for (const [name, map] of Object.entries({
    original: base,
    rotated: report('demo/rotation'),
    unresolved: report('demo/subtle'),
    grid: large,
    tall: { ...large, height: 20, width: 0.1 },
    wide: { ...large, width: 20, height: 0.1 },
    photos,
    // A second synthetic fixture exercises unknown provenance, exclusions and partly filled cells.
    selection: {
      ...photos,
      rows: 2,
      cols: 3,
      selected: 100,
      photos: 93,
      on_shelf: 75,
      off: 8,
      unknown: 10,
      synthetic: null,
      zones: base.zones.map(({ id, name }, i) => ({ id, name, count: [45, 16, 8, 5, 1, 0][i] })),
    },
  })) {
    const check = name === 'original' ? registration : name === 'photos' ? registeredPhotos : null
    const result = await page.evaluate(
      async ({ shelf, check }) => {
        const blob = await viewer.makeShelfGlb(shelf)
        const preview = viewer.shelfFace(shelf)
        const face = preview.getContext('2d')
        const labelPixels = shelf.zones.map((_, i) => {
          const x = (preview.width * ((i % shelf.cols) + 0.1)) / shelf.cols
          const y = (preview.height * (Math.floor(i / shelf.cols) + 0.08)) / shelf.rows
          return Array.from(face.getImageData(x, y, 1, 1).data)
        })
        const bytes = await blob.arrayBuffer()
        const { scene } = await new viewer.GLTFLoader().parseAsync(bytes, '')
        const box = new viewer.Box3().setFromObject(scene)
        const cells = scene.children.filter((obj) => obj.userData.id).map((obj) => obj.userData)
        const zones = cells.map((cell) => cell.id)
        const renderer = new viewer.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
        renderer.setSize(innerWidth, innerHeight)
        renderer.setClearColor(0xecf2f9)
        document.body.replaceChildren(renderer.domElement)
        const key = new viewer.DirectionalLight(0xffffff, 2)
        key.position.set(4, 5, 2)
        scene.add(key, new viewer.AmbientLight(0xffffff, 1))
        const { width: w, height: h } = shelf
        const extent = Math.max(w, (h * innerWidth) / innerHeight) * 0.54
        const y = (extent * innerHeight) / innerWidth
        const front = new viewer.OrthographicCamera(-extent, extent, y, -y, 0.001, 100)
        front.position.set(w / 2, h / 2, 1)
        renderer.render(scene, front)
        const proof = document.createElement('canvas')
        proof.width = innerWidth
        proof.height = innerHeight
        const ctx = proof.getContext('2d')
        ctx.drawImage(renderer.domElement, 0, 0)
        const pixels = shelf.zones.map((_, i) => {
          const x = w * (((i % shelf.cols) + 0.1) / shelf.cols - 0.5)
          const dy = h * ((Math.floor(i / shelf.cols) + 0.08) / shelf.rows - 0.5)
          return Array.from(
            ctx.getImageData(
              (0.5 + x / (2 * extent)) * innerWidth,
              (0.5 + dy / (2 * y)) * innerHeight,
              1,
              1,
            ).data,
          )
        })
        const frontPng = proof.toDataURL()
        const oblique = new viewer.PerspectiveCamera(36, innerWidth / innerHeight, 0.001, 100)
        oblique.position.set(w / 2 + extent, h / 2 + extent * 0.54, extent * 2.23)
        oblique.lookAt(w / 2, h / 2, 0)
        renderer.render(scene, oblique)
        const obliquePng = renderer.domElement.toDataURL()
        let registration = null
        if (check) {
          // A measurement of the GLB after an independent import. Neither
          // camera nor the generated empty bay becomes part of the export.
          const solve = await viewer.createSolver(
            Uint8Array.from(atob(check.module), (c) => c.charCodeAt(0)),
          )
          const pose = solve({ ...viewer.demoLens, pixels: check.pixels })
          if (!pose) throw Error('Synthetic camera solution unavailable.')
          const fov = (360 / Math.PI) * Math.atan(360 / ((1280 * 46.5) / 36))
          const measured = new viewer.PerspectiveCamera(fov, 1280 / 720, 0.001, 100)
          measured.position.fromArray(pose.position)
          measured.quaternion.fromArray(pose.rotation)
          measured.updateMatrixWorld()
          // Blender CAMERA and AIM expressed in the GLB frame. See tools/scene/design.py.
          const reference = new viewer.PerspectiveCamera(fov, 1280 / 720, 0.001, 100)
          reference.position.set(2.04, 0.92, 2.485)
          reference.lookAt(0.488, 0.335, -0.015)
          reference.updateMatrixWorld()
          const ray = new viewer.Raycaster()
          const hits = []
          let drift = 0
          for (const mesh of scene.children.filter((m) => m.userData.id)) {
            const positions = mesh.geometry.getAttribute('position')
            for (let i = 0; i < positions.count; i++) {
              const v = new viewer.Vector3()
                .fromBufferAttribute(positions, i)
                .applyMatrix4(mesh.matrixWorld)
              const a = v.clone().project(reference),
                b = v.project(measured)
              drift = Math.max(drift, Math.hypot((a.x - b.x) * 640, (a.y - b.y) * 360))
            }
            const centre = new viewer.Box3()
              .setFromObject(mesh)
              .getCenter(new viewer.Vector3())
              .project(reference)
            ray.setFromCamera(centre, measured)
            hits.push(ray.intersectObjects(scene.children)[0]?.object.userData.id)
          }
          const world = new viewer.Scene()
          world.add(scene)
          world.background = await new viewer.TextureLoader().loadAsync(check.plate)
          world.background.colorSpace = viewer.SRGBColorSpace
          renderer.render(world, measured)
          ctx.drawImage(renderer.domElement, 0, 0)
          const outside = ctx.getImageData(48, 48, 1, 1).data
          ctx.drawImage(world.background.image, 0, 0)
          const target = ctx.getImageData(48, 48, 1, 1).data
          if (outside.some((c, i) => Math.abs(c - target[i]) > 3))
            throw Error('The generated shelf background did not render.')
          const positionMm = reference.position.distanceTo(measured.position) * 1000
          registration = { drift, hits, positionMm, image: renderer.domElement.toDataURL() }
        }
        renderer.dispose()
        renderer.forceContextLoss()
        const glb = await new Promise((done, fail) => {
          const reader = new FileReader()
          reader.onload = () => done(reader.result)
          reader.onerror = fail
          reader.readAsDataURL(blob)
        })
        return {
          glb,
          metadata: scene.userData,
          cells,
          frontPng,
          obliquePng,
          registration,
          labelPixels,
          pixels,
          zones,
          min: box.min.toArray(),
          max: box.max.toArray(),
        }
      },
      { shelf: map, check },
    )
    const bytes = (url) => Buffer.from(url.split(',')[1], 'base64')
    const binary = bytes(result.glb)
    writeFileSync(join(folder, name + '.glb'), binary)
    const audit = await validator.validateBytes(new Uint8Array(binary))
    writeFileSync(join(folder, name + '-check.json'), JSON.stringify(audit, null, 2))
    assert.deepEqual(audit.issues.messages, [])
    assert.ok(result.min[0] === 0 && result.min[1] === 0 && result.min[2] < 0)
    assert.deepEqual(result.max, [Math.fround(map.width), Math.fround(map.height), 0])
    assert.deepEqual(result.zones, map.zones.map((z) => z.id).sort())
    if (map.unit === 'photos') {
      const { metadata, cells } = result
      assert.equal(metadata.schema, 'sightline-photo-shelf/1')
      for (const field of [
        'unit',
        'synthetic',
        'method',
        'selected',
        'photos',
        'on_shelf',
        'off',
        'unknown',
      ])
        assert.equal(metadata[field], map[field])
      assert.equal(metadata.skipped, map.selected - map.photos)
      assert.doesNotMatch(JSON.stringify([metadata, cells]), /_ms|share_of_clip|duration|period|corners/)
      for (const [i, cell] of cells.entries()) {
        assert.equal(cell.name, map.zones[i].name)
        assert.equal(cell.count, map.zones[i].count)
        assert.equal(cell.share_of_photos, map.zones[i].count / map.photos)
      }
    }
    if (check) {
      const { drift, hits, positionMm, image } = result.registration
      assert.deepEqual(hits, result.zones)
      const exact = name === 'original'
      assert.ok(drift < (exact ? 0.01 : 1), 'Mismatch against the synthetic camera ' + drift + ' px')
      assert.ok(positionMm < (exact ? 0.1 : 5), 'Camera position error ' + positionMm + ' mm')
      writeFileSync(join(folder, exact ? 'registered.png' : 'photos-registered.png'), bytes(image))
      console.log(
        'Reprojected',
        hits.length,
        'zones with maximum vertex drift',
        drift.toFixed(5),
        'px and camera error',
        positionMm.toFixed(4),
        'mm',
      )
    }
    const standard = name !== 'tall' && name !== 'wide'
    if (standard) {
      writeFileSync(join(folder, name + '.png'), bytes(result.frontPng))
      writeFileSync(join(folder, name + '-angle.png'), bytes(result.obliquePng))
    }
    const values = map.zones.map((z) => (map.unit === 'photos' ? z.count : z.duration_ms))
    const peak = Math.max(...values)
    if (peak > 0)
      for (const [i, pixel] of result.labelPixels.entries()) {
        const share = values[i] / peak
        const expected = [12 + 66 * share, 35 + 196 * share, 75 + 173 * share]
        assert.ok(
          expected.every(
            (c, j) => Math.abs(c - pixel[j]) < 3 && (!standard || Math.abs(c - result.pixels[i][j]) < 3),
          ),
          'Wrong colour or orientation ' + name + ' ' + map.zones[i].id,
        )
      }
    console.log(
      name,
      binary.length,
      'bytes ·',
      result.zones.length,
      'zones ·',
      audit.issues.numErrors,
      'errors ·',
      audit.issues.numWarnings,
      'warnings',
    )
  }
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}
