import { it, expect, describe, beforeAll } from 'vitest'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import {
  createSolver,
  demoLens,
  demoCamera,
  distance,
  rotate,
  throughLens,
  offsetMarks,
  type Solver,
  type PoseInput,
} from './pose'
import { textureMatrix, cameraJson } from './spatial'
import { project } from './utils'
import version from '../spatial/version.json'
import scene from '../demo/scene.json'
import type { Point } from './api'

const input: PoseInput = {
  ...demoLens,
  pixels: scene.layout.corners.map(([x, y]) => [x * 1280, y * 720]),
}
let solve: Solver
beforeAll(async () => {
  const bytes = new Uint8Array(readFileSync('spatial/sightline_pose.wasm'))
  expect(createHash('sha256').update(bytes).digest('hex')).toBe(version.sha256)
  solve = await createSolver(bytes)
})
describe('camera geometry', () => {
  it('recovers the reference centre and points the optical axis toward the intended aim', () => {
    const p = solve(input)!
    expect(distance(p.position, demoCamera)).toBeLessThan(0.0001)
    expect(p.rms).toBeLessThan(0.002)
    const [x, y] = throughLens([0.72 - 0.232, 1.375 - 1.04, -0.015], p, input)!
    expect(x).toBeCloseTo(640, 2)
    expect(y).toBeCloseTo(360, 2)
    expect(throughLens(p.position, p, input)).toBeNull()
    const forward = rotate(p.rotation, [0, 0, -1])
    expect(forward.every((n) => n < 0)).toBe(true)
    expect(
      throughLens(
        [p.position[0] - forward[0], p.position[1] - forward[1], p.position[2] - forward[2]],
        p,
        input,
      ),
    ).toBeNull()
  })

  it('separates good calibration fit from good scale', () => {
    const p = solve({ ...input, width: input.width * 1.05, height: input.height * 1.05 })!
    expect(p.rms).toBeLessThan(0.001)
    expect(distance(p.position, demoCamera)).toBeGreaterThan(0.16)
    expect(solve(offsetMarks(input, 5))!.rms).toBeGreaterThan(5)
    expect(
      distance(solve({ ...input, fx: input.fx * 1.05, fy: input.fy * 1.05 })!.position, demoCamera),
    ).toBeGreaterThan(0.13)
  })

  it('rejects bad geometry and never returns stale results', () => {
    for (const args of [
      { fx: NaN },
      { fy: -1 },
      { width: 0 },
      { height: Infinity },
      { pixels: [] },
      { pixels: input.pixels.slice().reverse() },
      { pixels: input.pixels.map(() => [100, 110] as Point) },
    ]) {
      expect(solve({ ...input, ...args })).toBeNull()
    }
    const p = solve(input)!
    const data = cameraJson(input, p, [1280, 720], true)
    expect(data.shelf.width_m).toBe(1.44)
    expect(data.solver.commit).toBe(version.pnp_core_revision)
    expect(data.camera_to_shelf.quaternion_xyzw).toEqual(p.rotation)
    expect(JSON.stringify(data)).not.toMatch(/A1|head|zones|study_id|drink|observations|title/i)
  })

  it('maps the complete texture to the projected plane including inner points at every screen shape', () => {
    const q = scene.layout.corners as Point[]
    for (const [w, h] of [
      [1290, 760],
      [420, 220],
      [320, 640],
      [640.25, 360.2],
    ]) {
      const m = textureMatrix(q, w, h)
      for (const [u, v] of [
        [0, 0],
        [1, 0],
        [0, 1],
        [1, 1],
        [0.5, 0.5],
        [0.25, 0.75],
        [0.66, 0.3],
      ]) {
        const [x, y] = project(q, u, v)
        const t = m[3] * u * w + m[7] * v * h + m[15]
        expect((m[0] * u * w + m[4] * v * h + m[12]) / t).toBeCloseTo(x * w, 8)
        expect((m[1] * u * w + m[5] * v * h + m[13]) / t).toBeCloseTo(y * h, 8)
      }
    }
  })
})
