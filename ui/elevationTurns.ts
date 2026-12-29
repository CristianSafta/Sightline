import data from '../docs/elevation-turn.json'

type Trial = (typeof data.rows)[number]
export type Threshold = 0 | 2 | 5
export type Scale = 1 | 2 | 4 | 8
export type Turn = 'fixed' | 'all' | 'lm' | 'mr' | 'lr'
export type Check = 'all' | 'steady' | 'close' | 'both'

function subset(row: Trial, group: Turn, check: Check) {
  const crossed = row.poses[0] !== row.poses[1]
  if (group === 'fixed') return !crossed
  if (!crossed || (group !== 'all' && row.poses !== group)) return false
  if ((check === 'steady' || check === 'both') && !row.steady) return false
  // The elevation restriction only applies to unchanged-marker comparisons.
  return !((check === 'close' || check === 'both') && row.case === 'turnSame' && !row.close)
}

export type Decision = 'failed' | 'below' | 'direction' | 'right' | 'wrong'
export function decision(row: Trial, size: Scale, cutoff: Threshold): Decision {
  const c = row.calls[data.scales.indexOf(size)][data.thresholds.indexOf(cutoff)]
  if (c === 'X') return 'failed'
  if (c === 'U') return 'below'
  if (row.markers[0] === row.markers[1]) return 'direction'
  return (c === 'A' ? row.markers[0] : row.markers[1]) === '5' ? 'right' : 'wrong'
}

function tally(rows: Trial[], size: Scale, cutoff: Threshold) {
  const counts = { right: 0, wrong: 0, direction: 0, below: 0, failed: 0, kept: 0, gained: 0, lost: 0 }
  const people = new Set<string>()
  const affected = new Set<string>()
  for (const r of rows) {
    const call = decision(r, size, cutoff)
    const before = decision(r, 1, cutoff)
    counts[call]++
    people.add(r.group)
    if (call === 'direction') affected.add(r.group)
    if (before === 'right') {
      if (call === 'right') counts.kept++
      else counts.lost++
    } else if (call === 'right') counts.gained++
  }
  return { ...counts, pairs: rows.length, people: people.size, affected: affected.size }
}

export function turns(size: Scale, cutoff: Threshold, group: Turn, check: Check) {
  const rows = data.rows.filter((r) => subset(r, group, check))
  const changing = rows.filter((r) => r.markers[0] !== r.markers[1])
  const same = rows.filter((r) => r.markers[0] === r.markers[1])
  return {
    changing: tally(changing, size, cutoff),
    same: tally(same, size, cutoff),
  }
}
