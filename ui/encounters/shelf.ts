import type { Point } from '../api'
import { planeMap, zones } from '../utils'
import { prepareFrame, scanFrame } from '../markerScan'
import { marks } from '../markerGeometry'
import { cameraJson, poseEngine } from '../spatial'
import { replayGaze, videoPath, type Position, type Reading, type Visit } from './data'

export type CameraScale = { width_m: number; height_m: number; focal_px: number }
export type Shelf = {
  source: 'frame' | 'photo'
  corners: Point[]
  rows: number
  cols: number
  camera: CameraScale | null
}
type Frame = { width: number; height: number }
export const demos = [
  {
    file: 'berry-return',
    title: 'Berry pickup and return',
    frames: 143,
    script: 'The shopper returns the red can and grips the green can without lifting it.',
  },
  {
    file: 'apple-return',
    title: 'Short reach and apple return',
    frames: 129,
    script: 'The first reach stops about 5.8 cm short of the red can. Only the green can moves.',
  },
  {
    file: 'berry-hold',
    title: 'Apple touch and berry hold',
    frames: 115,
    script: 'The green can stays on its shelf. The shopper is still holding the red can at the end.',
  },
]
export const demoCamera = { width_m: 0.78, height_m: 0.38, focal_px: (1280 * 55) / 36 }

// Older servers store only a visible opt-in tag. They can replay the first-frame
// scan, but cannot persist an independent setup photo or custom measurements.
export const qrTag = 'Auki QR · '
export const tagged = (r: Visit) => r.shelf === undefined && !r.source && r.title.startsWith(qrTag)
export function demoFor(r: Visit) {
  const title = tagged(r) ? r.title.slice(qrTag.length) : r.title
  return demos.find((d) => d.title === title && Math.round((d.frames * 1000) / 12) === r.duration_ms)
}
export async function scanShelf(id: string, size: Frame, signal: AbortSignal) {
  const response = await fetch(videoPath(id, 'frame.webp'), {
    signal,
    mode: 'same-origin',
    redirect: 'error',
  })
  if (!response.ok) throw Error('Could not open the first frame.')
  const frame = await prepareFrame(await response.blob(), size)
  signal.throwIfAborted()
  const result = await scanFrame(frame, signal)
  if (result.corners) return result.corners
  if (result.reason === 'duplicate') throw Error('Duplicate QR cards. Use one of each corner label.')
  if (result.reason === 'geometry')
    throw Error('The cards do not form a shelf. Check their order and camera angle.')
  throw Error(
    'Missing QR cards · ' +
      marks.filter((m) => !result.found.includes(m)).join(', ') +
      '. Keep all four in view on the first frame.',
  )
}

// The renderer supplies lens parameters only for the three sample scenes. Check
// the measured framing before offering them. Always use the actual decoded centres.
export function matchesDemo(frame: Frame, corners: Point[]) {
  const reference = [
    [0.460643, 0.280847],
    [0.884049, 0.32675],
    [0.873895, 0.807029],
    [0.461486, 0.670973],
  ]
  return (
    frame.width === 1280 &&
    frame.height === 720 &&
    corners.length === 4 &&
    corners.every(
      ([x, y], i) => Math.hypot((x - reference[i][0]) * 1280, (y - reference[i][1]) * 720) < 3,
    )
  )
}

export async function estimateCamera(shelf: Shelf, frame: Frame, synthetic: boolean) {
  if (!shelf.camera) return null
  const { width_m: width, height_m: height, focal_px: f } = shelf.camera
  const { width: w, height: h } = frame
  const input = {
    width,
    height,
    fx: f,
    fy: f,
    cx: w / 2,
    cy: h / 2,
    pixels: shelf.corners.map(([x, y]): Point => [x * w, y * h]),
  }
  const solve = await poseEngine()
  const pose = solve(input)
  if (!pose || pose.rms > 3)
    throw Error('Could not verify a camera fit within 3 px. Check the lens and card spacing.')
  return cameraJson(input, pose, [w, h], synthetic ? true : null)
}

export function projectShelf(shelf: Shelf) {
  const { rows, cols, corners, camera } = shelf
  const m = planeMap(corners)
  const labels = zones(rows, cols)
  // Solve the two linear equations left after clearing the homography denominator.
  return ({ x, y }: Position) => {
    if (x === null || y === null) return null
    const a = m.xx - x * m.g,
      b = m.xy - x * m.h,
      c = m.yx - y * m.g,
      d = m.yy - y * m.h
    const det = a * d - b * c
    if (Math.abs(det) < 1e-10) return null
    const u = ((x - m.x) * d - (y - m.y) * b) / det,
      v = ((y - m.y) * a - (x - m.x) * c) / det
    if (![u, v].every((n) => n >= -1e-8 && n <= 1 + 1e-8)) return null
    const right = Math.max(0, Math.min(1, u)),
      down = Math.max(0, Math.min(1, v))
    const col = Math.min(cols - 1, Math.floor(right * cols + 1e-10))
    const row = Math.min(rows - 1, Math.floor(down * rows + 1e-10))
    return {
      cell: labels[row * cols + col],
      uv: [right, down],
      point_m: camera ? [right * camera.width_m, (1 - down) * camera.height_m, 0] : null,
    }
  }
}

export function observations(shelf: Shelf, map: Reading, reading: Reading) {
  const locate = projectShelf(shelf)
  return {
    gaze_model: map.model,
    gaze: replayGaze(map).map((s) => ({
      ms: s.ms,
      state: s.state,
      ...(s.basis && { basis: s.basis }),
      projection: s.state === 'target' ? locate(s) : null,
    })),
    action_model: reading.events === null ? null : reading.model,
    actions: reading.events?.map((e) => ({ ms: e.ms, kind: e.kind, projection: locate(e) })) ?? null,
  }
}
