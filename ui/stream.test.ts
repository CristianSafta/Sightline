import { expect, it } from 'vitest'
import {
  results,
  labels,
  picked,
  presentation,
  localComparison,
  fpDelta,
  reachChange,
  routes,
  pct,
} from './stream'

it('keeps two reference points for the primary targets', () => {
  const { two, strict, gate } = results.methods
  expect(picked('unrecognized')).toBe('two')
  expect(picked('confirm_five')).toBe('confirm_five')
  expect(fpDelta(two, strict)).toBeCloseTo(61.53846)
  expect(reachChange(two, gate)).toBeCloseTo(-6.5934)
  expect(fpDelta(two, { tp: 10, fp: 0 })).toBeNull()
  expect(pct(two.recall)).toBe('64.8%')
  expect(pct(null)).toBe('—')
  expect(results.outcome).toBe('miss')
})
it('compares with the complete local sweep', () => {
  expect(results.frontier).toHaveLength(97)
  expect(localComparison(results.methods.two)).toEqual({ minFalse: 55, maxHit: 36 })
  expect(localComparison(results.methods.five)).toEqual({ minFalse: 42, maxHit: 35 })
  expect(results.frontier[38]).toEqual({ tp: 52, fp: 39 })
})
it('changes the deadline while retaining offers and workload', () => {
  expect(routes).toHaveLength(8)
  for (const k of routes) {
    const a = presentation(k, false),
      b = presentation(k, true)
    expect(labels[k]).toBeTruthy()
    expect(a.tp + a.fn).toBe(results.total)
    expect(a.tp + a.fp).toBe(b.tp + b.fp)
    expect(a.alerts).toBe(b.alerts)
    expect(a.calls).toBe(b.calls)
    expect(a.tp).toBeLessThanOrEqual(b.tp)
    expect(b.perMinute).toBe(b.fp / 12)
  }
  expect(presentation('two', true).tp).toBe(62)
})
