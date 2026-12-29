import type { Q } from './pose'

/** q and -q describe the same relative rotation. Angles are unsigned, in degrees. */
export function turnDegrees(a: Q, b: Q) {
  const n1 = Math.hypot(...a),
    n2 = Math.hypot(...b)
  const norm = n1 * n2
  if (!Number.isFinite(norm) || Math.abs(1 - n1) > 1e-6 || Math.abs(1 - n2) > 1e-6)
    throw Error('Invalid camera rotation.')
  const cosine = Math.abs(a.reduce((sum, n, i) => sum + n * b[i], 0)) / norm
  return (360 / Math.PI) * Math.acos(Math.min(1, cosine))
}
