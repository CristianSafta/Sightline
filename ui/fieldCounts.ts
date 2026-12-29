export type CameraArchive = typeof import('../docs/camera-results.json')
export const cameras = ['All 78', 'Camera 0', 'Camera 1']
export const targets = ['A1', 'B1', 'off'] as const
export const methods = ['astra', 'gaze'] as const
const predictions = [...targets, 'unknown'] as const

/** Pool by adding counts, keeping unread photos in their original target row. */
export function cameraPanel(archive: CameraArchive, view: number) {
  if (archive.schema !== 'sightline-field-study-v1' || archive.cameras.length !== 2 || !cameras[view])
    throw new Error('Open the complete camera study to see these results.')
  const views = view === 0 ? archive.cameras : [archive.cameras[view - 1]]
  const n = views.reduce((sum, c) => sum + c.selected, 0)
  const overlap = views.reduce((sum, c) => sum + c.above_half_iou, 0)
  const arms = methods.map((method) => {
    const result = view === 0 ? archive.totals[method] : views[0][method].summary
    const matrix = targets.map((target) => [
      ...predictions.map((answer) => views.reduce((s, c) => s + c[method].matrix[target][answer], 0)),
      views.reduce((s, c) => s + c.skipped[target], 0),
    ])
    const {
      correct: hits,
      wrong,
      withheld: unknown,
      unprocessed: skipped,
      false_shelf: falseShelf,
      outside: offTargets,
      lower,
    } = result
    if (
      n !== hits + wrong + unknown + skipped ||
      matrix.flat().reduce((a, b) => a + b, 0) !== n ||
      lower.matched !== matrix[1][1] ||
      lower.assigned !== matrix.reduce((s, row) => s + row[1], 0)
    )
      throw new Error('The study counts disagree. Reopen a complete build.')
    return { n, hits, wrong, unknown, skipped, falseShelf, offTargets, lower, matrix }
  })
  return { n, overlap, arms }
}
export type CameraPanel = ReturnType<typeof cameraPanel>
