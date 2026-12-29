// Count a pair once, including invalid or unclear answers. These functions use
// categorical observations only. The illustrated rays never enter a score.
export const readers = [
  ['visible', 'Astra · uncovered'],
  ['lower', 'Lower face covered'],
  ['eyes', 'Eyes covered'],
  ['head', 'Measured head tilt'],
  ['gaze', 'Intel · eyes and pose'],
] as const
export type Reader = (typeof readers)[number][0]
export type Result = 'right' | 'wrong' | 'below'
export type Pair = {
  group: string
  pose: string
  answer: string
  methods: Record<Reader, string>
  flags: {
    smallPitch: boolean
    smallRotation: boolean
    fallback: boolean
    cameraMoved: boolean
    pilot: boolean
  }
  stability: string
  audit?: { swapped: string; same: string; later: string; withinDegree: boolean }
}

export const filters = [
  [
    'all',
    'All pairs',
    'Three head instructions for each person. Each pair compares the two tabletop markers.',
  ],
  [
    'opposes',
    'Head tilt disagrees',
    'The head tilted down more in the picture with the shallower target.',
  ],
  [
    'opposed',
    'Always disagrees',
    'The head pointed the other way for every eligible pairing within half a second of each midpoint.',
  ],
  ['agrees', 'Head agrees', 'The head tilted down more in the picture with the steeper target.'],
  [
    'aligned',
    'Always agrees',
    'Head tilt agreed for every eligible pairing within half a second of each midpoint.',
  ],
  [
    'variable',
    'Timing changes the answer',
    'The direction of head tilt depended on which eligible frames we took. Readers still saw the original choice.',
  ],
  [
    'smallPitch',
    'Head tilt within 1°',
    'The difference in measured downward head tilt was at most one degree.',
  ],
  [
    'smallRotation',
    'Head rotation within 2°',
    'The total rotation of the head was at most two degrees.',
  ],
  ['left', 'Asked to face left', 'Each person was asked to face left in both pictures.'],
  ['middle', 'Asked to face forward', 'Each person was asked to face forward in both pictures.'],
  ['right', 'Asked to face right', 'Each person was asked to face right in both pictures.'],
  ['A', 'Steeper on the left', 'The left photo used the steeper instruction.'],
  ['B', 'Steeper on the right', 'The right photo used the steeper instruction.'],
  ['detected', 'Two usable crops', 'Intel supplied eye regions in both photographs.'],
  [
    'steady',
    'Little camera motion',
    'The camera moved by at most 1 millimetre and rotated by at most one degree.',
  ],
  ['exclude', 'Exclude pilot', 'We left out the person used to check the geometry before the run.'],
] as const

export type Filter = (typeof filters)[number][0]

export function selectPairs(rows: Pair[], filter: Filter) {
  return rows.filter((r) => {
    switch (filter) {
      case 'all':
        return true
      case 'opposes':
        return r.methods.head !== r.answer
      case 'agrees':
        return r.methods.head === r.answer
      case 'opposed':
      case 'aligned':
      case 'variable':
        return r.stability === filter
      case 'smallPitch':
      case 'smallRotation':
        return r.flags[filter]
      case 'left':
      case 'middle':
      case 'right':
        return r.pose === filter
      case 'A':
      case 'B':
        return r.answer === filter
      case 'detected':
        return !r.flags.fallback
      case 'steady':
        return !r.flags.cameraMoved
      case 'exclude':
        return !r.flags.pilot
    }
  })
}

function outcome(side: string, correct: string): Result {
  if (side === 'U') return 'below'
  return side === correct ? 'right' : 'wrong'
}

export function scorePairs(rows: Pair[], reader: Reader) {
  const counts = { right: 0, wrong: 0, below: 0 }
  for (const r of rows) counts[outcome(r.methods[reader], r.answer)]++
  return counts
}

export const contrasts = [
  ['visible', 'head', 'Astra and head tilt'],
  ['lower', 'eyes', 'What if the eyes are hidden?'],
  ['visible', 'lower', 'Cover the lower face'],
  ['visible', 'eyes', 'Cover the eyes'],
  ['visible', 'gaze', 'Astra and Intel'],
] as const

export function comparePairs(rows: Pair[], first: Reader, second: Reader) {
  const matrix = {
    right: { right: 0, wrong: 0, below: 0 },
    wrong: { right: 0, wrong: 0, below: 0 },
    below: { right: 0, wrong: 0, below: 0 },
  }
  for (const r of rows) {
    const a = outcome(r.methods[first], r.answer)
    const b = outcome(r.methods[second], r.answer)
    matrix[a][b]++
  }
  const common = matrix.right.right
  const lost = matrix.right.wrong + matrix.right.below
  const gained = matrix.wrong.right + matrix.below.right
  return { matrix, common, lost, gained, neither: rows.length - common - lost - gained }
}

export function controls(rows: Pair[]) {
  let identical = 0,
    different = 0,
    one = 0,
    both = 0,
    rightAgain = 0,
    original = 0,
    swapped = 0,
    chosen = 0,
    later = 0
  for (const r of rows) {
    if (!r.audit) continue
    const a = r.methods.visible,
      b = r.audit.swapped
    const firstCorrect = a === r.answer,
      secondCorrect = b !== 'U' && b !== r.answer
    if (firstCorrect) original++
    if (secondCorrect) swapped++
    if (firstCorrect && secondCorrect) rightAgain++
    if (a === 'U' || b === 'U') {
      if (a === b) both++
      else one++
    } else if (a !== b) identical++
    else different++
    if (r.audit.same !== 'U') chosen++
    if (r.audit.same === r.audit.later) later++
  }
  return {
    identical,
    different,
    one,
    both,
    rightAgain,
    original,
    swapped,
    chosen,
    later,
    pairs: identical + different + one + both,
  }
}
