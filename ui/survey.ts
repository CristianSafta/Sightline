/** A row is a reference target, a column is an estimate. Column 7 is unknown. */
export type Matrix = number[][]

type View = {
  subset: 'full' | 'pilot' | 'survey'
  which: 'astra' | 'gaze'
  view: number
  selected: number
  reverse: boolean
}
const codes = ['A1', 'A2', 'A3', 'B1', 'B2', 'B3', 'off', 'unknown']

export function photoView(query: URLSearchParams): View {
  const scope = query.get('set')
  const subset = scope === 'pilot' || scope === 'survey' ? scope : 'full'
  const zone = codes.indexOf(query.get('zone') ?? '')
  const camera = query.get('camera')
  return {
    subset,
    which: query.get('model') === 'gaze' ? 'gaze' : 'astra',
    view: subset !== 'full' && (camera === '0' || camera === '1') ? Number(camera) : -1,
    selected: zone === -1 ? 1 : zone,
    reverse: query.get('show') === 'targets',
  }
}

export function viewQuery({ subset, which, view, selected, reverse }: View) {
  const filters = new URLSearchParams()
  if (subset !== 'full') filters.set('set', subset)
  if (which !== 'astra') filters.set('model', which)
  if (subset !== 'full' && [0, 1].includes(view)) filters.set('camera', String(view))
  if (selected !== 1 && codes[selected]) filters.set('zone', codes[selected])
  if (reverse) filters.set('show', 'targets')
  return filters.toString()
}
export type StudyCounts = {
  version: string
  labels: string[]
  invalid: number
  confusion: Array<Record<'survey' | 'repeat' | 'original' | 'local' | 'original_local', Matrix>>
  scores: {
    difference_vs_original: Record<
      'answered' | 'correct',
      { net: number; per_photo: number; interval: [number, number] }
    >
  }
}
export const sum = (a: number[]) => a.reduce((m, n) => m + n, 0)
export function combine(frames: Matrix[]) {
  return frames[0].map((row, i) => row.map((_, j) => sum(frames.map((frame) => frame[i][j]))))
}
export function rollup(matrix: Matrix) {
  const predicted = matrix[0].map((_, i) => sum(matrix.map((r) => r[i])))
  const truth = matrix.map((r) => sum(r))
  const hits = sum(matrix.map((r, i) => r[i]))
  const n = sum(predicted)
  const answered = n - predicted[7]
  return {
    predicted,
    truth,
    hits,
    n,
    answered,
    wrong: answered - hits,
    unknown: predicted[7],
    shelf: sum(predicted.slice(0, 6)),
    off: predicted[6],
    falseShelf: sum(matrix[6].slice(0, 6)),
    offTargets: truth[6],
  }
}

export function trace(matrix: Matrix, zone: number, incoming: boolean) {
  const { predicted, truth } = rollup(matrix)
  // Unknown is an outcome, never a target. Its only valid trace is by source.
  const bySource = incoming || zone === 7 ? matrix.slice(0, 7).map((r) => r[zone]) : matrix[zone]
  const correct = zone === 7 ? 0 : matrix[zone][zone]
  return { bySource, correct, called: predicted[zone], expected: truth[zone] ?? 0, total: sum(bySource) }
}
