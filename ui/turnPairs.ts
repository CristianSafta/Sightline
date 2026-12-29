import intel from '../docs/elevation-turn.json'

export const comparisons = ['22', '25', '52', '55'] as const
type Comparison = (typeof comparisons)[number]
export const mainReaders = ['visible', 'intel2', 'head', 'intel0', 'intel5'] as const
export const detailReaders = [
  'visible',
  'eyes',
  'lower',
  'quarter',
  'eighth',
  'intel2',
  'quarter2',
  'eighth2',
] as const
export type Reader = (typeof mainReaders)[number] | (typeof detailReaders)[number]
export type Block = {
  group: string
  poses: string
  earlierLeft: boolean
  geometry: { head: string }
  answers: Partial<Record<Reader, string>>
}

const local = new Map<string, string[]>()
for (const row of intel.rows) {
  // Local ledger uses LM instead of chronological ML, including its markers and choices.
  if (row.poses[0] === row.poses[1]) continue
  const flipped = row.poses === 'lm'
  const key = [
    row.group,
    flipped ? 'ml' : row.poses,
    flipped ? row.markers[1] + row.markers[0] : row.markers,
  ].join('/')
  if (local.has(key)) throw Error('Repeated turn comparison')
  local.set(
    key,
    row.calls.map((choices) => chronological(choices, !flipped)),
  )
}

function chronological(letters: string, first: boolean) {
  if (!/^[ABUX]+$/.test(letters)) throw Error('Unexpected reading')
  return first ? letters : letters.replace(/[AB]/g, (c) => (c === 'B' ? 'A' : 'B'))
}
const model = {
  intel0: [0, 0],
  intel2: [0, 1],
  intel5: [0, 2],
  quarter2: [2, 1],
  eighth2: [3, 1],
} as const

export function ordered(row: Block, reader: Reader) {
  if (reader === 'head') return row.geometry.head
  if (reader in model) {
    const [scale, cutoff] = model[reader as keyof typeof model]
    return comparisons
      .map((pair) => {
        const answer = local.get([row.group, row.poses, pair].join('/'))?.[scale]?.[cutoff]
        if (!answer) throw Error('Missing local comparison')
        return answer
      })
      .join('')
  }
  const answer = row.answers[reader]
  if (!answer || answer.length !== 4) throw Error('Missing photo comparison')
  return chronological(answer, row.earlierLeft)
}

function tally(sequences: string[], pair: Comparison) {
  const i = comparisons.indexOf(pair)
  const count = (choice: string) => sequences.filter((s) => s[i] === choice).length
  const earlier = count('A')
  const later = count('B')
  const change = pair[0] !== pair[1]
  const right = !change ? 0 : pair === '25' ? later : earlier
  const wrong = change ? earlier + later - right : 0
  const direction = change ? 0 : earlier + later
  return { earlier, later, right, wrong, direction, below: count('U'), failed: count('X') }
}
export type EdgeCount = ReturnType<typeof tally>

export function paired(rows: Block[], reader: Reader) {
  const seq = rows.map((row) => ordered(row, reader))
  const [far, toNear, toFar, near] = comparisons.map((k) => tally(seq, k))
  return {
    far,
    toNear,
    toFar,
    near,
    n: seq.length,
    people: new Set(rows.map((r) => r.group)).size,
    both: seq.filter((s) => s.slice(1, 3) === 'BA').length,
    strict: seq.filter((s) => s === 'UBAU').length,
    correct: toNear.right + toFar.right,
    opposite: toNear.wrong + toFar.wrong,
    direction: far.direction + near.direction,
    affected: new Set(rows.filter((_, i) => /[AB]/.test(seq[i][0] + seq[i][3])).map((r) => r.group))
      .size,
  }
}
