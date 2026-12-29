import { expect, it } from 'vitest'
import batch from '../docs/batch-results.json'
import field from '../docs/camera-results.json'
import study from '../docs/rows-results.json'
import { cameraCoverage, scoreCamera } from './cameraCheck'

const grid = { rows: 2, cols: 1 }
const empty = { scorable: 0, correct: 0, wrong: 0, withheld: 0 }

it('reconciles camera 1 outside mistakes against selected and completed photos', () => {
  const { astra, skipped } = field.cameras[1]
  const completed = Object.entries(astra.matrix).flatMap(([target, row]) =>
    Object.entries(row).flatMap(([prediction, count]) =>
      Array.from({ length: count }, () => ({ target, prediction })),
    ),
  )
  const missing = Object.entries(skipped).flatMap(([target, count]) =>
    Array.from({ length: count }, () => ({ target, prediction: null })),
  )
  const observations = [...completed, ...missing]
  const report = cameraCoverage(grid, observations)
  expect(report.score).toEqual(scoreCamera(grid, observations))
  expect(report).toMatchObject({
    selected_known: 38,
    selected_by_target: { A1: 10, B1: 10, off: 18, unknown: 0 },
    pending_by_target: { A1: 2, B1: 0, off: 2, unknown: 0 },
    score: { scorable: 34, pending: 4, falseShelf: 2, outside: { scorable: 16 } },
  })
  expect(report.selected_by_target.off).toBe(astra.summary.outside)
  expect(report.score.falseShelf).toBe(astra.summary.false_shelf)
})

it('keeps missing predictions separate from unknown targets and explicit abstentions', () => {
  const observations = [
    { target: 'A1', prediction: 'unknown' },
    { target: 'B1', prediction: null },
    { target: 'off', prediction: null },
    { target: 'unknown', prediction: null },
    { target: 'unknown', prediction: 'B1' },
  ].map((row, i) => ({ ...row, file: 'private-' + i, id: i }))
  const layout = { ...grid, head: [0, 0, 1, 1], names: { A1: 'Private product' } }
  const report = cameraCoverage(layout, observations)
  expect(report).toStrictEqual({
    schema: 'sightline-camera-coverage-v1',
    score: scoreCamera(grid, observations),
    selected_known: 3,
    selected_by_target: { A1: 1, B1: 1, off: 1, unknown: 2 },
    pending_by_target: { A1: 0, B1: 1, off: 1, unknown: 1 },
  })
  expect(report.score).toMatchObject({
    total: 5,
    scorable: 1,
    pending: 3,
    unscorable: 1,
    withheld: 1,
    wrong: 0,
    correct: 0,
    outside: empty,
  })
  expect(cameraCoverage(layout, observations.reverse())).toStrictEqual(report)
  expect(() => cameraCoverage(grid, [{ target: '__proto__', prediction: null }])).toThrow()
})

it('reproduces the registered batch and returns only aggregate counts', () => {
  const observations = batch.cases.map((photo, index) => ({
    ...photo,
    index,
    filename: 'private.jpg',
    prediction: photo.zone,
  }))
  const score = scoreCamera(batch.cases[0].layout, observations)
  expect(score).toStrictEqual({
    total: 8,
    pending: 0,
    unscorable: 2,
    scorable: 6,
    correct: batch.scored.correct,
    wrong: 0,
    withheld: batch.scored.unknown,
    falseShelf: 0,
    shelf: { scorable: 5, correct: 4, wrong: 0, withheld: 1 },
    outside: { scorable: 1, correct: 1, wrong: 0, withheld: 0 },
    zones: [
      { id: 'A1', intended: 4, predicted: 4, matched: 4, withheld: 0 },
      { id: 'B1', intended: 1, predicted: 0, matched: 0, withheld: 1 },
      { id: 'off', intended: 1, predicted: 1, matched: 1, withheld: 0 },
    ],
    matrix: {
      A1: { A1: 4, B1: 0, off: 0, unknown: 0 },
      B1: { A1: 0, B1: 0, off: 0, unknown: 1 },
      off: { A1: 0, B1: 0, off: 1, unknown: 0 },
    },
  })
  expect(scoreCamera(grid, observations.reverse())).toStrictEqual(score)
})

it.each([0, 1])('matches the published two-row scores for camera %i', (camera) => {
  // The study stores anonymous counts by target, grouped answer, then direct answer.
  const pairs = study.paired[camera].flatMap((answers, target) =>
    answers.flatMap((row, collapsed) =>
      row.flatMap((count, direct) =>
        Array.from({ length: count }, () => ({ target, collapsed, direct })),
      ),
    ),
  )
  for (const method of ['collapsed', 'direct'] as const) {
    const expected = study.scores.camera[camera][method]
    const score = scoreCamera(
      grid,
      pairs.map((pair) => ({
        target: study.labels[pair.target],
        prediction: study.labels[pair[method]],
      })),
    )
    expect(score).toMatchObject({
      scorable: expected.n,
      correct: expected.correct,
      wrong: expected.wrong,
      withheld: expected.withheld,
      falseShelf: expected.false_shelf,
      outside: { scorable: expected.off_targets, wrong: expected.false_shelf },
    })
    expect(Object.values(score.matrix).map((row) => Object.values(row))).toEqual(expected.confusion)
    expect([...score.zones.map((z) => z.predicted), score.withheld]).toEqual(expected.counts)
  }
})

it('keeps unscorable transitions and missing results out of every zone count', () => {
  const score = scoreCamera(grid, [
    { target: 'unknown', prediction: 'A1' },
    { target: 'unknown', prediction: null },
    { target: 'off', prediction: null },
    { target: 'B1', prediction: 'A1' },
  ])
  expect(score).toMatchObject({
    total: 4,
    pending: 2,
    unscorable: 1,
    scorable: 1,
    correct: 0,
    wrong: 1,
    withheld: 0,
    falseShelf: 0,
    shelf: { scorable: 1, correct: 0, wrong: 1, withheld: 0 },
    outside: empty,
  })
  expect(score.zones).toEqual([
    { id: 'A1', intended: 0, predicted: 1, matched: 0, withheld: 0 },
    { id: 'B1', intended: 1, predicted: 0, matched: 0, withheld: 0 },
    { id: 'off', intended: 0, predicted: 0, matched: 0, withheld: 0 },
  ])
})

it('counts every withheld prediction on a known target without claiming a match or false shelf call', () => {
  const observations = ['A1', 'off', 'unknown'].map((target) => ({ target, prediction: 'unknown' }))
  const withheld = { ...empty, scorable: 1, withheld: 1 }
  expect(scoreCamera(grid, observations)).toMatchObject({
    total: 3,
    unscorable: 1,
    scorable: 2,
    correct: 0,
    wrong: 0,
    withheld: 2,
    falseShelf: 0,
    shelf: withheld,
    outside: withheld,
  })
})

it('keeps all counts at zero when there is no support for scoring', () => {
  const pending = Array.from({ length: 100 }, () => ({ target: 'A1', prediction: null }))
  const score = scoreCamera(grid, pending)
  expect(score).toMatchObject({ ...empty, pending: 100, unscorable: 0, shelf: empty, outside: empty })
  expect(scoreCamera(grid, [{ target: 'unknown', prediction: 'off' }])).toEqual({
    ...score,
    total: 1,
    pending: 0,
    unscorable: 1,
  })
  expect(() => scoreCamera(grid, [])).toThrow()
  expect(() => scoreCamera(grid, [...pending, pending[0]])).toThrow()
})

it('zero-fills every grid through 4 × 4 and accepts the final cell in each', () => {
  for (let rows = 1; rows <= 4; rows++) {
    for (let cols = 1; cols <= 4; cols++) {
      const last = 'ABCD'[rows - 1] + cols
      const score = scoreCamera({ rows, cols }, [{ target: 'off', prediction: last }])
      const ids = score.zones.map((z) => z.id)
      expect(ids).toHaveLength(rows * cols + 1)
      expect(ids.slice(-2)).toEqual([last, 'off'])
      expect(Object.keys(score.matrix)).toEqual(ids)
      for (const id of ids) {
        expect(Object.entries(score.matrix[id])).toEqual(
          [...ids, 'unknown'].map((label) => [label, id === 'off' && label === last ? 1 : 0]),
        )
      }
      expect(score.falseShelf).toBe(1)
    }
  }
})

it('rejects invalid dimensions and labels, even for pending or unscorable observations', () => {
  for (const size of [0, 5, 1.5, NaN, Infinity]) {
    const observations = [{ target: 'off', prediction: 'off' }]
    expect(() => scoreCamera({ ...grid, rows: size }, observations)).toThrow()
    expect(() => scoreCamera({ ...grid, cols: size }, observations)).toThrow()
  }
  for (const invalid of ['A2', 'C1', 'Unknown', '', '__proto__', 'constructor']) {
    expect(() => scoreCamera(grid, [{ target: invalid, prediction: null }])).toThrow()
    expect(() => scoreCamera(grid, [{ target: 'unknown', prediction: invalid }])).toThrow()
  }
})
