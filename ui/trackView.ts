import type { ProductPatch, ProductObservation } from './productTrack'
import { spaced, type TrackSession } from './trackVideo'

/** Pixel edges in the downscaled analysis image. Right and bottom are exclusive. */
export type Box = { x: number; y: number; w: number; h: number }
export type Size = { width: number; height: number }
export type Pixel = { x: number; y: number }
export type Strategy = 'motion' | 'even'
export const strategyNames = { motion: 'Track the label', even: 'Even spacing' } as const
export const strategies = Object.keys(strategyNames) as Strategy[]
export const minDetail = 8
const pixel = (n: number, min: number, max: number) =>
  Math.min(max, Math.max(min, Number.isFinite(n) ? Math.round(n) : min))
export const fieldLabels = { x: 'Left', y: 'Top', w: 'Width', h: 'Height' } as const

export function fit({ width, height }: Size, box: Box): Box {
  const w = pixel(box.w, minDetail, width),
    h = pixel(box.h, minDetail, height)
  return { x: pixel(box.x, 0, width - w), y: pixel(box.y, 0, height - h), w, h }
}
export function preset(size: Size, example: boolean) {
  const { width, height } = size
  if (example && width === 320 && height === 180) return { x: 190, y: 54, w: 12, h: 11 }
  const edge = Math.max(minDetail, Math.round(Math.min(width, height) / 8))
  return fit(size, { x: (width - edge) / 2, y: (height - edge) / 2, w: edge, h: edge })
}
export function draw(size: Size, initial: Box, start: Pixel, end: Pixel): Box {
  const w = Math.abs(end.x - start.x),
    h = Math.abs(end.y - start.y)
  if (w < 3 && h < 3)
    return fit(size, { ...initial, x: end.x - initial.w / 2, y: end.y - initial.h / 2 })
  const left = Math.min(start.x, end.x),
    top = Math.min(start.y, end.y)
  return fit(size, {
    x: w >= minDetail ? left : left + (w - minDetail) / 2,
    y: h >= minDetail ? top : top + (h - minDetail) / 2,
    w,
    h,
  })
}
export function nudge(size: Size, patch: Box, key: string, resize: boolean) {
  const dx = key === 'ArrowRight' ? 1 : key === 'ArrowLeft' ? -1 : 0
  const dy = key === 'ArrowDown' ? 1 : key === 'ArrowUp' ? -1 : 0
  return fit(
    size,
    resize
      ? {
          ...patch,
          w: Math.min(size.width - patch.x, patch.w + dx),
          h: Math.min(size.height - patch.y, patch.h + dy),
        }
      : { ...patch, x: patch.x + dx, y: patch.y + dy },
  )
}
export function normalPatch({ width, height }: Size, b: Box): ProductPatch {
  return { x: b.x / width, y: b.y / height, width: b.w / width, height: b.h / height }
}
export function boxStyle(size: Size, b: Box) {
  const f = normalPatch(size, b)
  return {
    left: 100 * f.x + '%',
    top: 100 * f.y + '%',
    width: 100 * f.width + '%',
    height: 100 * f.height + '%',
  }
}
export function marker(size: Size, initial: Box, point: ProductObservation) {
  if (point.status !== 'observed') return null
  return fit(size, {
    ...initial,
    x: size.width * point.x - initial.w / 2,
    y: size.height * point.y - initial.h / 2,
  })
}
export function shift(size: Size, point: ProductObservation) {
  if (point.status !== 'observed') return null
  return { x: Math.round(size.width * point.dx), y: Math.round(size.height * point.dy) }
}
export function describe(p: Pixel | null) {
  if (!p) return 'No reliable match'
  const parts = []
  if (p.x) parts.push(Math.abs(p.x) + ' px ' + (p.x > 0 ? 'right' : 'left'))
  if (p.y) parts.push(Math.abs(p.y) + ' px ' + (p.y > 0 ? 'down' : 'up'))
  return parts.join(', ') || 'At start position'
}

export function peek(session: TrackSession) {
  const { samples } = session
  const counts = { observed: 0, ambiguous: 0, missing: 0, untextured: 0 }
  let peak = 0,
    distance = -1,
    firstGap: number | null = null
  for (const [i, { observation: s }] of samples.entries()) {
    counts[s.status]++
    if (s.status !== 'observed') {
      firstGap ??= i
      continue
    }
    const d = Math.hypot(s.dx, s.dy)
    // The five-picture selector already includes the last sample. It uses
    // that picture as the peak when an earlier shift ties it.
    if (d > distance || (i === samples.length - 1 && d > 0 && d === distance)) {
      distance = d
      peak = i
    }
  }
  return { counts, peak, firstGap, missing: samples.length - counts.observed }
}
export function picks(session: TrackSession, method: Strategy) {
  if (method === 'motion') return [...session.selected]
  return spaced(session.samples.length)
}
export function rendered(session: TrackSession, b: Box): Box {
  const f = session.renderScale ?? 1
  return { x: b.x * f, y: b.y * f, w: b.w * f, h: b.h * f }
}
/** One crop for the entire timeline. It cannot follow the patch or hide a shift.
 * Both sets see the same area even where the tracker has lost the detail. */
export function cropFor(session: TrackSession, initial: Box, padding: number): Box {
  const pad = pixel(padding, 0, Math.max(session.width, session.height))
  let xa = initial.x,
    ya = initial.y,
    xb = xa + initial.w,
    yb = ya + initial.h
  for (const { observation } of session.samples) {
    const b = marker(session, initial, observation)
    if (!b) continue
    xa = Math.min(xa, b.x)
    ya = Math.min(ya, b.y)
    xb = Math.max(xb, b.x + b.w)
    yb = Math.max(yb, b.y + b.h)
  }
  const x = Math.max(0, xa - pad),
    y = Math.max(0, ya - pad)
  return { x, y, w: Math.min(session.width, xb + pad) - x, h: Math.min(session.height, yb + pad) - y }
}
export function gapText(status: ProductObservation['status']) {
  switch (status) {
    case 'ambiguous':
      return 'Several similar matches'
    case 'untextured':
      return 'Too little contrast'
    case 'missing':
      return 'No close match'
    case 'observed':
      return 'Print matched'
  }
}
export const seconds = (s: number) => s.toFixed(3) + ' s'
