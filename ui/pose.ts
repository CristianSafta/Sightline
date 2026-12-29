/** Shelf axes in metres: +X to the viewer's right, +Y up, +Z toward the aisle.
 * Auki's pose rotates OpenGL camera vectors into this frame. Images are y-down.
 */
import type { Point } from './api'

export type V3 = [number, number, number]
export type Q = [number, number, number, number]
export type PoseInput = {
  width: number
  height: number
  fx: number
  fy: number
  cx: number
  cy: number
  pixels: Point[]
}
export type Pose = {
  position: V3
  rotation: Q
  rms: number
  variant: string
}
export type Solver = (input: PoseInput) => Pose | null
const names = ['Iterative', 'SQPnP', 'EPnP']
export const demoCamera: V3 = [2.04, 0.92, 2.485]
export const demoLens = {
  width: 1.44,
  height: 0.76,
  fx: (1280 * 46.5) / 36,
  fy: (1280 * 46.5) / 36,
  cx: 640,
  cy: 360,
}
export function corners({ width: w, height: h }: Pick<PoseInput, 'width' | 'height'>): V3[] {
  return [
    [0, h, 0],
    [w, h, 0],
    [w, 0, 0],
    [0, 0, 0],
  ]
}
export function sub(a: V3, b: V3): V3 {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
export function distance(a: V3, b: V3) {
  return Math.hypot(...sub(a, b))
}

function cross([a, b, c]: V3, [x, y, z]: V3): V3 {
  return [b * z - c * y, c * x - a * z, a * y - b * x]
}

export function rotate([x, y, z, w]: Q, v: V3): V3 {
  const axis: V3 = [x, y, z],
    t = cross(axis, v),
    s = cross(axis, t)
  return [v[0] + 2 * (w * t[0] + s[0]), v[1] + 2 * (w * t[1] + s[1]), v[2] + 2 * (w * t[2] + s[2])]
}

export function throughLens(point: V3, pose: Pose, { fx, fy, cx, cy }: PoseInput): Point | null {
  const [x, y, z, w] = pose.rotation
  const [u, v, d] = rotate([-x, -y, -z, w], sub(point, pose.position))
  return d < -1e-6 ? [cx - (fx * u) / d, cy + (fy * v) / d] : null
}

export function projected(pose: Pose, input: PoseInput) {
  return corners(input).map((v) => throughLens(v, pose, input))
}

function residual(pose: Pose, input: PoseInput) {
  let total = 0
  for (const [i, p] of projected(pose, input).entries()) {
    if (!p) return Infinity
    const [u, v] = input.pixels[i]
    total += (p[0] - u) ** 2 + (p[1] - v) ** 2
  }
  return Math.sqrt(total / 4)
}

function valid(input: PoseInput) {
  const { width, height, fx, fy, cx, cy, pixels: p } = input
  if (
    p.length !== 4 ||
    ![width, height, fx, fy, cx, cy, ...p.flat()].every(Number.isFinite) ||
    width < 0.1 ||
    height < 0.1 ||
    width > 20 ||
    height > 20 ||
    fx < 10 ||
    fy < 10 ||
    fx > 50000 ||
    fy > 50000
  )
    return false
  // Reject degenerate/wrongly ordered regions before invoking the solver.
  return p.every(([a, b], i) => {
    const [x, y] = p[(i + 1) % 4],
      [u, v] = p[(i + 2) % 4]
    return (x - a) * (v - y) - (y - b) * (u - x) > 1
  })
}

type PoseModule = { fit: (...args: number[]) => number; component: (component: number) => number }

export async function createSolver(wasm: Uint8Array<ArrayBuffer>): Promise<Solver> {
  const module = await WebAssembly.compile(wasm)
  if (WebAssembly.Module.imports(module).length) throw new Error('Unexpected pose module dependencies.')
  let solver = new WebAssembly.Instance(module).exports as unknown as PoseModule
  return (input) => {
    if (!valid(input)) return null
    const { width, height, fx, fy, cx, cy, pixels } = input
    let best: Pose | null = null
    for (const [i, variant] of names.entries()) {
      try {
        const ok = solver.fit(width, height, fx, fy, cx, cy, ...pixels.flat(), i)
        if (ok !== 1) continue
        const [x, y, z, a, b, c, d] = Array.from({ length: 7 }, (_, k) => solver.component(k))
        if (!(z > 0) || Math.abs(Math.hypot(a, b, c, d) - 1) > 1e-6) continue
        const candidate: Pose = { position: [x, y, z], rotation: [a, b, c, d], rms: 0, variant }
        candidate.rms = residual(candidate, input)
        if (Number.isFinite(candidate.rms) && (!best || candidate.rms < best.rms)) best = candidate
      } catch (error) {
        if (!(error instanceof WebAssembly.RuntimeError)) throw error
        // Discard a trapped module. Never reuse a partial estimate.
        solver = new WebAssembly.Instance(module).exports as unknown as PoseModule
      }
    }
    return best
  }
}

// A repeatable marking error, measured in pixels per axis. This pattern is
// fixed across slider positions. It has no access to the reference pose.
export function offsetMarks(input: PoseInput, px: number): PoseInput {
  const signs = [
    [1, -1],
    [-1, 1],
    [1, 1],
    [-1, -1],
  ]
  return {
    ...input,
    pixels: input.pixels.map(([x, y], i) => [x + px * signs[i][0], y + px * signs[i][1]]),
  }
}
