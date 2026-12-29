import { expect, it } from 'vitest'
import data from '../docs/camera-results.json'
import joint from '../docs/camera-joint.json'
import { fallbackPanel } from './fieldFallback'

it('retains accepted local errors while filling 13 of 17 gaps', () => {
  expect(fallbackPanel(data, joint, 0)).toEqual({
    consulted: 17,
    recovered: 13,
    additionalErrors: 0,
    stillUnknown: 4,
    panel: {
      n: 78,
      hits: 56,
      wrong: 14,
      unknown: 4,
      skipped: 4,
      falseShelf: 7,
      offTargets: 38,
      lower: { intended: 17, assigned: 17, matched: 12 },
      matrix: [
        [17, 1, 2, 1, 2],
        [3, 12, 1, 1, 0],
        [3, 4, 27, 2, 2],
      ],
    },
  })
})
it('uses local unknowns only, excluding missing heads while retaining all targets', () => {
  expect(fallbackPanel(data, joint, 1)).toMatchObject({
    consulted: 7,
    recovered: 3,
    additionalErrors: 0,
    stillUnknown: 4,
    panel: {
      n: 40,
      hits: 26,
      wrong: 10,
      unknown: 4,
      skipped: 0,
      falseShelf: 6,
      offTargets: 20,
      lower: { intended: 7, assigned: 6, matched: 3 },
    },
  })
  expect(fallbackPanel(data, joint, 2)).toMatchObject({
    consulted: 10,
    recovered: 10,
    additionalErrors: 0,
    stillUnknown: 0,
    panel: {
      n: 38,
      hits: 30,
      wrong: 4,
      unknown: 0,
      skipped: 4,
      falseShelf: 1,
      offTargets: 18,
      lower: { intended: 10, assigned: 11, matched: 9 },
    },
  })
})
it('counts an added error when the pairing changes with both margins fixed', () => {
  // A hypothetical different pairing moves one Astra upper call into a local abstention.
  const other = structuredClone(joint)
  const table = other.cameras[0].local_by_astra.off
  table[0][0]--
  table[0][2]++
  table[3][2]--
  table[3][0]++
  expect(fallbackPanel(data, other, 1)).toMatchObject({
    consulted: 7,
    recovered: 2,
    additionalErrors: 1,
    stillUnknown: 4,
    panel: { hits: 25, wrong: 11, falseShelf: 7 },
  })
})
it('checks both the local rows and the Astra columns, even with unchanged totals', () => {
  for (const [r, c] of [
    [0, 2],
    [2, 0],
  ]) {
    const other = structuredClone(joint)
    const table = other.cameras[0].local_by_astra.off
    table[0][0]--
    table[r][c]++
    expect(() => fallbackPanel(data, other, 0)).toThrow(/disagree/)
  }
})
it('rejects an incompatible panel, column order, invalid count or changed skips', () => {
  const other = structuredClone(joint)
  other.cameras[0].local_by_astra.off[0][0] = -1
  expect(() => fallbackPanel(data, other, 1)).toThrow(/disagree/)
  expect(() => fallbackPanel(data, { ...joint, order: [...joint.order].reverse() }, 0)).toThrow(
    /disagree/,
  )
  expect(() => fallbackPanel(data, { ...joint, panel_sha256: 'other' }, 0)).toThrow(/disagree/)
  const changed = structuredClone(data)
  changed.cameras[1].skipped.off++
  expect(() => fallbackPanel(changed, joint, 0)).toThrow(/disagree/)
})
