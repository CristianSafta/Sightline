import stream from '../docs/stream.json'
export { stream }
export const results = stream.results
export const labels = {
  gate: 'All triggers',
  strict: 'Strict local',
  two: 'Astra · 2 frames',
  five: 'Astra · 5 frames',
  confirm_two: 'Confirm · 2 frames',
  confirm_five: 'Confirm · 5 frames',
  rescue_two: 'Rescue · 2 frames',
  rescue_five: 'Rescue · 5 frames',
}
export type Method = keyof typeof labels
export type Base = { tp: number; fp: number }
export const routes = Object.keys(labels) as Method[]
export const paired = results.contrasts
export function picked(k: string | null): Method {
  return routes.find((x) => x === k) ?? 'two'
}
export function presentation(m: Method, whole: boolean) {
  const row = results.methods[m]
  const selected = whole ? results.whole_event[m] : row
  return { ...row, ...selected, perMinute: selected.fp / results.minutes }
}
export const pct = (x: number | null) => (x === null ? '—' : (100 * x).toFixed(1) + '%')
export const delta = (x: number) => (x > 0 ? '+' : '') + x.toFixed(1).replace('-', '−')
export const fpDelta = (m: Base, baseline: Base) =>
  baseline.fp === 0 ? null : (100 * (baseline.fp - m.fp)) / baseline.fp
export const reachChange = (m: Base, baseline: Base) => (100 * (m.tp - baseline.tp)) / results.total
export function localComparison(point: Base) {
  const minFalse = Math.min(...results.frontier.filter((v) => v.tp >= point.tp).map((v) => v.fp))
  const maxHit = Math.max(...results.frontier.filter((v) => v.fp <= point.fp).map((v) => v.tp))
  return { minFalse, maxHit }
}
