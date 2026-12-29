import { cameraPanel, targets, type CameraArchive, type CameraPanel } from './fieldCounts'

export type CameraJoint = typeof import('../docs/camera-joint.json')
type Arm = CameraPanel['arms'][number]
const choices = [...targets, 'unknown'] as const
const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)

function check(ok: boolean) {
  if (!ok) throw new Error('The paired answers disagree with the camera study. Reopen a complete build.')
}

/** Keep every answered Gaze-LLE call. Only its unknowns consult a paired Codex read. */
export function fallbackPanel(archive: CameraArchive, joint: CameraJoint, view: number) {
  const {
    n,
    arms: [, local],
  } = cameraPanel(archive, view)
  check(
    joint.schema === 'sightline-camera-joint-v1' &&
      joint.panel_sha256 === archive.panel_sha256 &&
      joint.cameras.length === archive.cameras.length &&
      joint.order.length === choices.length &&
      choices.every((choice, i) => choice === joint.order[i]),
  )
  const extra = targets.map(() => choices.map(() => 0))
  for (const [camera, values] of joint.cameras.entries()) {
    const source = archive.cameras[camera]
    check(values.camera === camera && source.camera === camera)
    let count = 0
    for (const [r, target] of targets.entries()) {
      const pairs = values.local_by_astra[target]
      check(
        pairs.length === 4 &&
          pairs.every((row) => row.length === 4 && row.every((x) => Number.isSafeInteger(x) && x >= 0)),
      )
      for (const [i, answer] of choices.entries()) {
        check(sum(pairs[i]) === source.gaze.matrix[target][answer])
        check(sum(pairs.map((row) => row[i])) === source.astra.matrix[target][answer])
        if (view === 0 || view === camera + 1) extra[r][i] += pairs[3][i]
      }
      const skipped = source.skipped[target]
      check(Number.isSafeInteger(skipped) && skipped >= 0)
      count += sum(pairs.flat()) + skipped
    }
    check(count === source.selected)
  }
  // Columns are upper, lower, outside, withheld and skipped. Skips have no paired read.
  const matrix = local.matrix.map((row, i) => [
    ...targets.map((_, col) => row[col] + extra[i][col]),
    extra[i][3],
    row[4],
  ])
  const consulted = sum(extra.flat())
  const recovered = sum(extra.map((row, i) => row[i]))
  const stillUnknown = sum(extra.map((row) => row[3]))
  const additionalErrors = consulted - recovered - stillUnknown
  const hits = sum(matrix.map((row, i) => row[i]))
  const skipped = sum(matrix.map((row) => row[4]))
  const wrong = n - hits - stillUnknown - skipped
  check(
    consulted === local.unknown &&
      hits === local.hits + recovered &&
      wrong === local.wrong + additionalErrors &&
      skipped === local.skipped,
  )
  const panel: Arm = {
    n,
    hits,
    wrong,
    unknown: stillUnknown,
    skipped,
    matrix,
    falseShelf: matrix[2][0] + matrix[2][1],
    offTargets: sum(matrix[2]),
    lower: {
      intended: sum(matrix[1]),
      assigned: sum(matrix.map((row) => row[1])),
      matched: matrix[1][1],
    },
  }
  return { panel, consulted, recovered, additionalErrors, stillUnknown }
}
