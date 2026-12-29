import { runName, type Run, type Study, type Point } from './api'
import type { ShelfMap } from './glb'
import { planeMap, zones } from './utils'
import type { Pose, PoseInput, Solver } from './pose'
import { createSolver } from './pose'
import { exampleFile, portable } from './portable'
import version from '../spatial/version.json'

let engine: Promise<Solver> | undefined

/** CSS uses a column-major matrix. The homogeneous divisor is 1+g*u+h*v. */
export function textureMatrix(quad: Point[], width: number, height: number) {
  const { xx, xy, x, yx, yy, y, g, h } = planeMap(quad)
  return [
    xx,
    (yx * height) / width,
    0,
    g / width,
    (xy * width) / height,
    yy,
    0,
    h / height,
    0,
    0,
    1,
    0,
    x * width,
    y * height,
    0,
    1,
  ]
}
export function poseEngine() {
  if (!engine)
    engine = (async () => {
      const path = '/api/pose.wasm'
      const source = portable ? await exampleFile(path, 'pose.wasm') : await fetch(path)
      const bytes = await source.arrayBuffer()
      const digest = await crypto.subtle.digest('SHA-256', bytes)
      if (
        Array.from(new Uint8Array(digest), (v) => v.toString(16).padStart(2, '0')).join('') !==
        version.sha256
      ) {
        throw new Error('The solver differs from this version of Sightline.')
      }
      return createSolver(new Uint8Array(bytes))
    })().catch((e) => {
      engine = undefined
      throw e
    })
  return engine
}

export function shelfMap(study: Study, run: Run, width: number, height: number): ShelfMap {
  const { rows, cols, names } = study.layout
  const d = run.metrics!.durations
  return {
    width,
    height,
    rows,
    cols,
    duration_ms: study.media.duration_ms,
    off_ms: d.off,
    unknown_ms: d.unknown,
    synthetic: !!study.media.demo,
    method: runName(run),
    zones: zones(rows, cols).map((id) => ({ id, name: names[id] || '', duration_ms: d[id] })),
  }
}

/** A separate opt-in geometry export. Never include media, study IDs or model decisions. */
export function cameraJson(
  { width, height, fx, fy, cx, cy, pixels }: PoseInput,
  pose: Pose,
  frame: [number, number],
  synthetic: boolean | null,
) {
  return {
    // User-supplied photos have unknown provenance. Keep the existing
    // Boolean contract for clip exports and the bundled synthetic scenes.
    schema: synthetic === null ? 'sightline-camera/2' : 'sightline-camera/1',
    synthetic,
    solver: {
      name: 'Auki PnPLab',
      commit: version.pnp_core_revision,
      module_sha256: version.sha256,
      method: pose.variant,
    },
    frame: {
      width_px: frame[0],
      height_px: frame[1],
      axes: 'upper left, right, down',
      model: 'pinhole',
      fx,
      fy,
      cx,
      cy,
    },
    shelf: {
      width_m: width,
      height_m: height,
      origin: 'bottom left',
      axes: ['right facing display', 'up', 'into aisle'],
      corners_px: pixels,
      order: ['top left', 'top right', 'bottom right', 'bottom left'],
    },
    camera_to_shelf: {
      coordinates: 'OpenGL camera, Y up, looks down negative Z',
      position_m: pose.position,
      quaternion_xyzw: pose.rotation,
      reprojection_rms_px: pose.rms,
    },
    caveat: 'Check against independent measurements. Reprojection alone cannot verify physical scale.',
  }
}
