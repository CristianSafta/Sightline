import data from '../docs/fixtures.json'
export type Box = { slot: number; label: string; x: number; y: number }
export type View = {
  sticker: string | null
  chassis: string | null
  boxes: Box[]
  unannotated: number[]
}
export type Relation = 'same' | 'different' | 'unreadable'
export type Pair = {
  views: string[]
  sticker: Relation
  shared: number
  only_first: number[]
  only_second: number[]
  different_labels: number[]
  raw_nearest: number
  projected_nearest: number
  raw_median_px: number
  projected_median_px: number
  raw_misses: number[]
  projected_misses: number[]
  projected: number[][]
}
type Dataset = Omit<typeof data, 'views' | 'comparisons'> & {
  views: Record<string, View>
  comparisons: Pair[]
}
export const fixtures = data as Dataset
export const scenarios = ['V09-V12', 'V06-V09', 'V02-V03', 'V01-V05'] as const
export const decisionNames = {
  different: 'Keep separate',
  same: 'Possible repeat',
  unreadable: 'Verify location',
}
export function compare(a: string, b: string): Relation {
  const first = fixtures.views[a],
    second = fixtures.views[b]
  if (!first || !second || a === b) return 'unreadable'
  if (first.chassis && second.chassis && first.chassis !== second.chassis) return 'different'
  if (!first.sticker || !second.sticker) return 'unreadable'
  return first.sticker === second.sticker ? 'same' : 'different'
}
export function pairFor(name: string | null) {
  return (
    fixtures.comparisons.find((pair) => pair.views.join('-') === name) ??
    fixtures.comparisons.find((pair) => pair.views.join('-') === scenarios[0])!
  )
}
export function connections(pair: Pair, align: boolean) {
  const [a, b] = pair.views.map((k) => fixtures.views[k])
  const src = new Map(a.boxes.map((t) => [t.slot, t]))
  return pair.projected
    .map(([slot, x, y]) => {
      const from = src.get(slot)!
      const to = b.boxes.find((t) => t.slot === slot)!
      const point = align ? { x, y } : from
      return {
        slot,
        from,
        to,
        x: point.x,
        y: point.y,
        correct: !(align ? pair.projected_misses : pair.raw_misses).includes(slot),
      }
    })
    .sort((a, b) => a.slot - b.slot)
}

export function denotation(pair: Pair, slot: number) {
  const [a, b] = pair.views.map((k) => fixtures.views[k].boxes.find((t) => t.slot === slot))
  return {
    a,
    b,
    kind: !a && !b ? 'none' : !a || !b ? 'one' : a.label !== b.label ? 'different' : 'same',
  } as const
}
export function adjacent(pair: Pair, delta: number) {
  const list = fixtures.comparisons
  return list[(list.indexOf(pair) + delta + list.length) % list.length]
}
export const identityCases = ['V12', 'V06', 'none'] as const
export type IdentityCase = (typeof identityCases)[number]
