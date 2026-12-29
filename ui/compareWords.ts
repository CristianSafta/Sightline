import { extreme, type Comparison, type Gap, type Profile } from './visitCompare'

// A rounded nonzero difference must never look like a tie.
function percent(n: number, d: number, digits = 1) {
  if (n === 0) return '0'
  if (n === d) return '100'
  const x = (100 * n) / d
  return String(Number(x.toFixed(x <= 0.05 || x >= 99.95 ? 4 : digits)))
}
export function possibleRate(s: Profile) {
  const a = extreme(s, false)
  const b = extreme(s, true)
  if (!a || !b) return '—'
  if (a.n * b.d === b.n * a.d) return percent(a.n, a.d) + '%'
  for (let digits = 1; digits <= 4; digits++) {
    const from = percent(a.n, a.d, digits)
    const to = percent(b.n, b.d, digits)
    if (from !== to) return from + '–' + to + '%'
  }
  throw Error('Share precision exceeds the allowed report size.')
}
function gapText({ difference, scale }: Gap, digits = 1) {
  return (
    (difference < 0 ? '−' : difference > 0 ? '+' : '') + percent(Math.abs(difference), scale, digits)
  )
}
export function describeDifference(result: Comparison) {
  const { min, max, canEmpty } = result.range ?? {}
  if (!min || !max)
    return {
      title: 'No comparison available',
      text: 'At least one report has no possible visit in this group. Choose another question or report.',
    }
  const high = max.difference
  const low = min.difference
  const title = canEmpty
    ? 'One group could be empty'
    : low > 0
      ? 'Report B has the higher share'
      : high < 0
        ? 'Report A has the higher share'
        : low === 0 && high === 0
          ? 'Both shares are the same'
          : low < 0 && high > 0
            ? 'Either report could be higher'
            : 'A tie is possible'
  const single = min.difference * max.scale === max.difference * min.scale
  const digits = !single && gapText(min) === gapText(max) ? 4 : 1
  const value = single ? gapText(min) : gapText(min, digits) + ' to ' + gapText(max, digits)
  const text =
    'B minus A' + (canEmpty ? ' when both groups have visits' : '') + (single ? ' is ' : ' ranges from ')
  const unit = single && Math.abs(low) * 100 === min.scale ? ' percentage point.' : ' percentage points.'
  return { title, text: text + value + unit }
}

export function reviews(n: number) {
  return n + (n === 1 ? ' visit' : ' visits')
}
export function eligibility(profile: Profile) {
  return profile.required === profile.total - profile.outside
    ? String(profile.required)
    : profile.required + '–' + (profile.total - profile.outside)
}
