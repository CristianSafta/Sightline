import type { Layout } from './api'
import { zones } from './utils'

type Observation = { target: string; prediction: string | null }

/**
 * Pending takes precedence when both the result and the reference are missing.
 * A completed transition (unknown target) is unscorable. Only scorable pairs
 * enter the matrix, with intended targets in rows and predictions in columns.
 * Thus total = pending + unscorable + scorable, and for each target group
 * scorable = correct + wrong + withheld (an explicit unknown prediction).
 */
export function scoreCamera(
  layout: Pick<Layout, 'rows' | 'cols'>,
  observations: readonly Observation[],
) {
  for (const size of [layout.rows, layout.cols]) {
    if (!Number.isInteger(size) || size < 1 || size > 4)
      throw Error('Choose between 1 and 4 rows and columns.')
  }
  if (!Array.isArray(observations) || observations.length < 1 || observations.length > 100)
    throw Error('Choose between 1 and 100 photos for a camera check.')

  const ids = [...zones(layout.rows, layout.cols), 'off']
  const labels = [...ids, 'unknown']
  const emptyRow = Object.fromEntries(labels.map((label) => [label, 0]))
  const matrix: Record<string, Record<string, number>> = Object.fromEntries(
    ids.map((id) => [id, { ...emptyRow }]),
  )
  const shelf = { scorable: 0, correct: 0, wrong: 0, withheld: 0 }
  const outside = { ...shelf }
  let pending = 0
  let unscorable = 0
  for (const { target, prediction } of observations) {
    if (!labels.includes(target) || (prediction !== null && !labels.includes(prediction)))
      throw Error('The target or prediction does not match this grid.')
    if (prediction === null) {
      pending++
      continue
    }
    if (target === 'unknown') {
      unscorable++
      continue
    }

    matrix[target][prediction]++
    const group = target === 'off' ? outside : shelf
    group.scorable++
    if (prediction === 'unknown') group.withheld++
    else if (prediction === target) group.correct++
    else group.wrong++
  }

  return {
    total: observations.length,
    pending,
    unscorable,
    scorable: shelf.scorable + outside.scorable,
    correct: shelf.correct + outside.correct,
    wrong: shelf.wrong + outside.wrong,
    withheld: shelf.withheld + outside.withheld,
    // Every wrong, answered outside target was assigned to a shelf cell.
    falseShelf: outside.wrong,
    shelf,
    outside,
    zones: ids.map((id) => ({
      id,
      intended: labels.reduce((sum, label) => sum + matrix[id][label], 0),
      predicted: ids.reduce((sum, target) => sum + matrix[target][id], 0),
      matched: matrix[id][id],
      withheld: matrix[id].unknown,
    })),
    matrix,
  }
}

export type CameraScore = ReturnType<typeof scoreCamera>

/** Keep the original score and its serialized form intact. For the separate
 * coverage export, "pending" includes every skipped or waiting photo. */
export function cameraCoverage(
  layout: Pick<Layout, 'rows' | 'cols'>,
  observations: readonly Observation[],
) {
  const score = scoreCamera(layout, observations)
  const labels = [...score.zones.map((z) => z.id), 'unknown']
  const selected = Object.fromEntries(labels.map((id) => [id, 0]))
  const pending = { ...selected }
  for (const { target, prediction } of observations) {
    selected[target]++
    if (prediction === null) pending[target]++
  }
  return {
    schema: 'sightline-camera-coverage-v1',
    score,
    selected_known: score.total - selected.unknown,
    selected_by_target: selected,
    pending_by_target: pending,
  }
}
