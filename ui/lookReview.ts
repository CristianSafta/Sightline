import type { Count } from './visitReport'

function witness(same: number, crossed: number, flips: number, resolved: number) {
  return { same, crossed, margin: same - crossed, flips, resolved }
}

/**
 * Sensitivity of same-row minus crossed visits to changes in opening labels.
 * Resolve unclear fields either way, including elsewhere or no reach. Allow up
 * to k already paired clip labels to switch between rows. A reused answer can
 * affect several clips. These are possible counts, not probabilities.
 */
export function reviewLooks(counts: readonly Count[], k = 0) {
  if (!Number.isSafeInteger(k) || k < 0)
    throw RangeError('Choose a whole number of visits from zero up.')
  let same = 0,
    crossed = 0,
    unclear = 0,
    setAside = 0
  for (const { look, reach, n } of counts) {
    if (look === 'X' || reach === 'N') setAside += n
    else if (look === 'U' || reach === 'U') unclear += n
    else if (look === reach) same += n
    else crossed += n
  }
  const paired = same + crossed
  const margin = same - crossed
  const budget = Math.min(k, paired)
  const down = Math.min(budget, same)
  const up = Math.min(budget, crossed)
  // Each extreme fills all eligible gaps on one side and moves as many
  // currently resolved pairs to that side as the selected budget allows.
  const low = witness(same - down, crossed + down + unclear, down, unclear)
  const high = witness(same + up + unclear, crossed - up, up, unclear)

  // A flip changes the margin by two. A single unresolved pair can also
  // contribute zero, so parity constrains a tie only when there are no gaps.
  const canTie = low.margin <= 0 && high.margin >= 0 && (unclear > 0 || paired % 2 === 0)
  // These thresholds apply to the original lead, irrespective of the slider.
  const remaining = Math.abs(margin) - unclear
  const toLoseLead = margin === 0 ? null : Math.max(0, Math.ceil(remaining / 2))
  const toReverseLead = margin === 0 ? null : Math.max(0, Math.ceil((remaining + 1) / 2))
  return {
    total: paired + unclear + setAside,
    same,
    crossed,
    paired,
    unclear,
    setAside,
    margin,
    budget,
    low,
    high,
    canTie,
    toLoseLead,
    toReverseLead,
  }
}

export type LookReview = ReturnType<typeof reviewLooks>

function emptyItems() {
  return { R: 0, H: 0, S: 0, U: 0, total: 0 }
}

/** Drop only the opening dimension. Preserve no reach, unclear and conflicting observations. */
export function itemsByReach(counts: readonly Count[]) {
  const row = (reach: Count['reach']) => ({ reach, ...emptyItems() })
  const table = { A: row('A'), B: row('B'), N: row('N'), U: row('U') }
  const totals = emptyItems()
  for (const { reach, item, n } of counts) {
    table[reach][item] += n
    table[reach].total += n
    totals[item] += n
    totals.total += n
  }
  return { rows: Object.values(table), totals }
}
