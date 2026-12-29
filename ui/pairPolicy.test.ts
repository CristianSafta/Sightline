import { expect, it } from 'vitest'
import { pairReport, scorePairs } from './pairPolicy'

const grid = { rows: 2, cols: 2 }
const methods = { manual: { model: 'import', version: '1' }, local: { model: 'local', version: '2' } }
const pair = (target: string, local: string, manual: string, count = 1) => ({
  target,
  local,
  manual,
  count,
})
const zero = {
  correct: 0,
  wrong: 0,
  withheld: 0,
  falseShelf: 0,
  wrongCell: 0,
  missedShelf: 0,
  consulted: 0,
}

it('exports anonymous sorted frequencies, counting unknown targets for workload only', () => {
  const observations = [
    pair('unknown', 'off', 'unknown'),
    pair('unknown', 'unknown', 'A1'),
    pair('unknown', 'A1', 'A1'),
    pair('A1', 'unknown', 'unknown'),
    pair('A1', 'unknown', 'unknown'),
    { target: 'off', local: null, manual: 'A1' },
    { target: 'A1', local: null, manual: null },
    { target: 'unknown', local: null, manual: null },
  ].map((o, index) => ({ ...o, index, filename: 'private.jpg', count: 99 }))
  const layout = { rows: 2, cols: 1, names: { A1: 'Private product' } }
  const readers = {
    manual: { ...methods.manual, prompt: 'private' },
    local: { ...methods.local, observations },
  }
  const result = pairReport(layout, observations, readers)
  const withheld = { ...zero, withheld: 2 }
  expect(result).toStrictEqual({
    schema: 'sightline-camera-paired-v1',
    rows: 2,
    cols: 1,
    methods,
    selected: 8,
    selected_known: 4,
    missing: 3,
    missing_manual: 2,
    missing_local: 1,
    selected_by_target: { A1: 3, B1: 0, off: 1, unknown: 4 },
    missing_by_target: { A1: 1, B1: 0, off: 1, unknown: 1 },
    joint: [
      pair('A1', 'unknown', 'unknown', 2),
      pair('unknown', 'A1', 'A1'),
      pair('unknown', 'off', 'unknown'),
      pair('unknown', 'unknown', 'A1'),
    ],
    completed: 5,
    unscorable: 3,
    scorable: 2,
    outside: 0,
    policies: {
      local: withheld,
      fill: { ...withheld, consulted: 3 },
      check: { ...withheld, consulted: 4 },
      manual: { ...withheld, consulted: 5 },
    },
    diagnostics: {
      extraConsultations: 1,
      wrongRemoved: 0,
      correctLost: 0,
      sharedWrong: 0,
      sharedWrongShelf: 0,
    },
  })
  expect(pairReport(layout, observations.reverse(), readers)).toStrictEqual(result)
})

it('keeps outside calls, fills gaps and withholds disputed shelf calls even if the reader is right', () => {
  const joint = [
    pair('A1', 'A1', 'A1', 2),
    pair('A1', 'A1', 'unknown'),
    pair('A1', 'A2', 'A1'),
    pair('B1', 'A1', 'A2', 2),
    pair('B1', 'A1', 'A1', 3),
    pair('off', 'B1', 'B1', 2),
    pair('off', 'A1', 'unknown'),
    pair('off', 'unknown', 'A1'),
    pair('off', 'off', 'B1'),
    pair('A1', 'off', 'off'),
    pair('A1', 'off', 'A1'),
    pair('A1', 'unknown', 'unknown'),
    pair('off', 'unknown', 'off'),
  ]
  expect(scorePairs(grid, joint)).toEqual({
    completed: 18,
    scorable: 18,
    unscorable: 0,
    outside: 6,
    policies: {
      local: {
        correct: 4,
        wrong: 11,
        withheld: 3,
        falseShelf: 3,
        wrongCell: 6,
        missedShelf: 2,
        consulted: 0,
      },
      fill: {
        correct: 5,
        wrong: 12,
        withheld: 1,
        falseShelf: 4,
        wrongCell: 6,
        missedShelf: 2,
        consulted: 3,
      },
      check: {
        correct: 4,
        wrong: 8,
        withheld: 6,
        falseShelf: 3,
        wrongCell: 3,
        missedShelf: 2,
        consulted: 15,
      },
      manual: {
        correct: 5,
        wrong: 10,
        withheld: 3,
        falseShelf: 4,
        wrongCell: 5,
        missedShelf: 1,
        consulted: 18,
      },
    },
    diagnostics: {
      extraConsultations: 12,
      wrongRemoved: 4,
      correctLost: 1,
      sharedWrong: 6,
      sharedWrongShelf: 5,
    },
  })
})

it('tests agreement again after grouping cells and keeps outside distinct from the bay', () => {
  const joint = [
    pair('A1', 'A2', 'A1', 2),
    pair('A1', 'A1', 'A2'),
    pair('B1', 'A1', 'A2', 3),
    pair('off', 'B1', 'A1', 4),
    pair('B1', 'off', 'B2'),
  ]
  expect(scorePairs(grid, joint, 'cell')).toMatchObject({
    policies: { check: { ...zero, wrong: 1, missedShelf: 1, withheld: 10, consulted: 10 } },
    diagnostics: { wrongRemoved: 9, correctLost: 1, sharedWrong: 0 },
  })
  expect(scorePairs(grid, joint, 'row')).toMatchObject({
    policies: {
      check: {
        correct: 3,
        wrong: 4,
        wrongCell: 3,
        missedShelf: 1,
        falseShelf: 0,
        withheld: 4,
        consulted: 10,
      },
    },
    diagnostics: { wrongRemoved: 4, correctLost: 0, sharedWrong: 3 },
  })
  expect(scorePairs(grid, joint, 'bay')).toMatchObject({
    policies: {
      check: {
        correct: 6,
        wrong: 5,
        wrongCell: 0,
        missedShelf: 1,
        falseShelf: 4,
        withheld: 0,
        consulted: 10,
      },
    },
    diagnostics: { wrongRemoved: 0, correctLost: 0, sharedWrong: 4 },
  })
})

it('distinguishes agreement from identical standalone scores', () => {
  const aligned = scorePairs(grid, [pair('A1', 'A1', 'A1'), pair('A1', 'A2', 'A2')])
  const swapped = scorePairs(grid, [pair('A1', 'A1', 'A2'), pair('A1', 'A2', 'A1')])
  for (const key of ['local', 'manual', 'fill'] as const)
    expect(aligned.policies[key]).toEqual(swapped.policies[key])
  expect(aligned.policies.check).toMatchObject({ correct: 1, wrong: 1, withheld: 0 })
  expect(swapped.policies.check).toMatchObject({ correct: 0, wrong: 0, withheld: 2 })
  expect(swapped.diagnostics).toMatchObject({ wrongRemoved: 1, correctLost: 1, sharedWrong: 0 })
})

it('pools repeated triples and more than 100 frequencies without expanding them', () => {
  const ids = ['A1', 'A2', 'B1', 'B2', 'off', 'unknown']
  const all = ids.flatMap((t) => ids.flatMap((l) => ids.map((m) => pair(t, l, m))))
  const result = scorePairs(grid, all)
  expect(result).toMatchObject({
    completed: 216,
    scorable: 180,
    unscorable: 36,
    outside: 36,
    policies: {
      local: { correct: 30, wrong: 120, withheld: 30, consulted: 0 },
      fill: { consulted: 36 },
      check: { consulted: 180 },
      manual: { correct: 30, wrong: 120, withheld: 30, consulted: 216 },
    },
    diagnostics: {
      extraConsultations: 144,
      wrongRemoved: 80,
      correctLost: 20,
      sharedWrong: 20,
      sharedWrongShelf: 16,
    },
  })
  expect(scorePairs(grid, [...all, ...all])).toEqual(
    scorePairs(
      grid,
      all.map((o) => ({ ...o, count: 2 })),
    ),
  )
})

it('retains all selections when there are no scorable pairs', () => {
  const missing = Array.from({ length: 100 }, () => ({ target: 'D4', local: null, manual: null }))
  const largest = { rows: 4, cols: 4 }
  expect(pairReport(largest, missing, methods)).toMatchObject({
    selected: 100,
    selected_known: 100,
    missing: 100,
    missing_by_target: { D4: 100 },
    completed: 0,
    scorable: 0,
    joint: [],
    policies: { local: zero, fill: zero, check: zero, manual: zero },
  })
  expect(pairReport(grid, [pair('unknown', 'A1', 'A1')], methods)).toMatchObject({
    selected_known: 0,
    missing: 0,
    completed: 1,
    scorable: 0,
    unscorable: 1,
    policies: { local: zero, check: { ...zero, consulted: 1 } },
  })
  expect(() => pairReport(largest, [], methods)).toThrow()
  expect(() => pairReport(largest, [...missing, missing[0]], methods)).toThrow()
})

it('rejects invalid inputs before grouping, including unread and unscorable cases', () => {
  const good = pair('off', 'off', 'off')
  for (const size of [0, 5, 1.5, NaN, Infinity]) {
    expect(() => pairReport({ ...grid, rows: size }, [good], methods)).toThrow()
    expect(() => scorePairs({ ...grid, cols: size }, [])).toThrow()
  }
  for (const invalid of ['A3', 'C1', '', 'Unknown', 'constructor', '__proto__']) {
    expect(() => pairReport(grid, [{ target: invalid, local: null, manual: null }], methods)).toThrow()
    expect(() =>
      pairReport(grid, [{ target: 'unknown', local: null, manual: invalid }], methods),
    ).toThrow()
    expect(() => scorePairs(grid, [pair('unknown', invalid, 'off')], 'bay')).toThrow()
  }
  expect(() => pairReport(grid, [{ target: 'off', local: 'unknown', manual: null }], methods)).toThrow()
  for (const count of [-1, 0, 0.5, NaN, Infinity, Number.MAX_SAFE_INTEGER]) {
    expect(() => scorePairs(grid, [good, { ...good, count }])).toThrow()
  }
})
