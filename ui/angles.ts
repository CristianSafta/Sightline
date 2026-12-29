import media from '../docs/angles-media.json'
import study from '../docs/angles-results.json'

const examples = {
  edge: {
    title: 'The dark shape',
    ask: 'Did something leave the shelf?',
    first:
      'Just below the green stack, a dark shape with bright dots disappears. Two separate Astra reads called a change.',
    earlier:
      'The shelf was already clear half a second earlier. Extra frames show a marked sleeve crossing the opening. The visible shelf gives no clear evidence of removal.',
    hint: 'Look for the dots below the green handles.',
    alt: ['Grey lower shelf below the green straps', 'Lower shelf beside a white sheet and green stack'],
    views: ['0 185 135 150', '174 269 189 210'],
  },
  rim: {
    title: 'A white rim',
    ask: 'Can a tiny change matter?',
    first:
      'Camera 1 looks unchanged after the hand clears. Camera 2 catches a curved white base at the very top edge.',
    earlier:
      'The white base is absent from both starting pictures. It stays visible after the hand leaves. There is too little of it to identify a product.',
    hint: 'Look along the top edge of camera 2.',
    alt: ['Far edge of the upper shelf', 'Upper shelf with a narrow view of its far end'],
    views: ['25 -14 171 190', '137 -20 226 251'],
  },
  fold: {
    title: 'The missed check',
    ask: 'What fell below the trigger?',
    first:
      'The green stack looks similar. A dark mark appears along its left edge in camera 2. Both local signals stayed below 4%, so no one would have checked.',
    earlier:
      'A small difference remains. It could be a rearrangement. The pictures cannot establish that another product arrived. All three adaptive rules would have picked this row.',
    hint: 'Check the left edge of the green stack in camera 2.',
    alt: [
      'Stack pressed behind a ball on the lower shelf',
      'Partly visible green stack beside a white sheet',
    ],
    views: ['0 219 150 167', '186 310 177 197'],
  },
  pot: {
    title: 'The orange pot',
    ask: 'Why did camera 2 hold back?',
    first:
      'The orange pot is visible in both later pictures. The first reader called a change. Camera 2 was uncertain across the full set of samples. The paired reader called a change.',
    earlier: '',
    hint: 'Look for the orange pot above the patterned tray.',
    alt: ['Upper shelf and patterned dish', 'Top support at the far edge of the shelf'],
    views: ['42 -16 154 171', '37 -13 274 304'],
  },
  wait: {
    title: 'One more second',
    ask: 'Was another angle necessary?',
    first:
      'The first camera gave a clear comparison after waiting one second. The second gave an earlier signal. This case earns no credit for extra evidence.',
    earlier:
      'The white layer is visible from both cameras after the wait. A faster answer could be valuable for another task, but this test gives both cameras equal time.',
    hint: 'A light layer appears below the green handles.',
    alt: ['Open area below a green strap', 'Lower shelf below the folded green stack'],
    views: ['0 200 150 167', '102 296 258 287'],
  },
} as const
export type AngleKey = keyof typeof examples
export type Camera = 1 | 2
type ImageRecord = {
  width: number
  height: number
  sha256: string
  camera: number
  index: number
  pair: string
}
const images: Record<string, ImageRecord> = media.frames
const labels: Record<string, string> = {
  N: 'Change',
  W: 'After wait',
  S: 'Steady',
  U: 'Unclear',
  '?': 'Invalid',
}
export const angleCases = media.cases.map((entry) => {
  const key = entry.key as AngleKey
  const matches = (r: { pair: string; t: number }) => entry.pair === r.pair && entry.t === r.t
  const outcome = study.rows.find(matches)!
  const compare = media.comparison.find(matches)!
  const i = entry.row - 1
  return {
    ...entry,
    key,
    ...examples[key],
    outcome,
    run: entry.pair.startsWith('P07') ? 1 : 2,
    readings: [outcome.k1, outcome.k2, outcome.both].map((s) => labels[s[i]]),
    original: compare.original[i],
    alternative: compare.earlier[i],
    status: outcome.labels[i],
  }
})
export type Example = (typeof angleCases)[number]
export type AngleView = { item: Example; camera: Camera; earlier: boolean; full: boolean }
export function angleView(query: URLSearchParams): AngleView {
  const item = angleCases.find((c) => c.key === query.get('case')) ?? angleCases[0]
  return {
    item,
    camera: query.get('camera') === '1' ? 1 : 2,
    earlier: !!item.earlier && query.get('start') === 'earlier',
    full: query.get('size') === 'full',
  }
}
export function angleQuery(v: AngleView) {
  const q = new URLSearchParams({ study: 'angles', case: v.item.key, camera: String(v.camera) })
  if (v.earlier && v.item.earlier) q.set('start', 'earlier')
  if (v.full) q.set('size', 'full')
  return q.toString()
}
export function pairFor(v: AngleView) {
  const { item, camera, earlier, full } = v
  return [earlier && item.earlier ? 'earlier' : 'before', 'after'].map((moment) => {
    const file = `angle-${item.key}-${camera}-${moment}.webp`
    const src = images[file]
    return {
      ...src,
      file,
      alt: item.alt[camera - 1],
      viewBox: full ? `0 0 ${src.width} ${src.height}` : item.views[camera - 1],
      seconds: src.index / 30,
    }
  })
}
export const percentArea = (v: number) => (v * 100).toFixed(1) + '%'
export const rules = [
  ['astra', 'Astra'],
  ['motion', 'Edge motion'],
  ['difference', 'Image change'],
  ['fixed', 'Middle row'],
] as const
export const runs = Object.values(study.runs)
export const replay = { study, media }
export const counts = {
  opportunities: study.rows.length,
  reviewed: study.rows.filter((r) => r.check).length,
  qualified: study.rows.filter((r) => r.qualifies.length > 0),
  otherSide: runs.reduce((sum, r) => sum + r.all.k1Only, 0),
}
