import { phoneCase, phoneCount, productFrame, shelfCount, type WindowMode } from './products'

export type ScanSet = WindowMode | 'phone'

// Rank only the matches Astra accepted. A local reader's best guess can differ
// even if it ultimately deferred. The publisher's label never affects the order.
function accepted(set: ScanSet) {
  const size = set === 'phone' ? phoneCount : shelfCount
  return Array.from({ length: size }, (_, i) => i + 1)
    .flatMap((n) => {
      const { answers, target } = set === 'phone' ? phoneCase(n) : productFrame(n, set)
      const { astra, ...locals } = answers
      if (!astra.accept) return []
      return [
        {
          n,
          support: astra.rank,
          error: astra.guess !== (typeof target === 'number' ? target : target.label),
          split: Object.values(locals).some((a) => a.guess !== astra.guess),
        },
      ]
    })
    .sort((a, b) => a.support - b.support || a.n - b.n)
}

export function scanBudget(set: ScanSet, budget: number) {
  const rows = accepted(set)
  const total = rows.length
  const checks = Math.min(total, Math.max(0, Math.floor(budget) || 0))
  const cases = rows.map((row, i) => ({ ...row, step: i + 1, checked: i < checks }))
  const errors = cases.filter((r) => r.error)
  const found = errors.filter((r) => r.checked).length
  const random = (checks * errors.length) / total
  const disagreements = cases.filter((r) => r.split)

  // At a split tie, a fixed number of checks can be spent on any subset
  // of the tied cases. Bound the errors found across all such subsets.
  const cut = cases[checks - 1]?.support
  const group = checks ? cases.filter((r) => r.support === cut) : []
  const slots = group.filter((r) => r.checked).length
  const wrong = group.filter((r) => r.error).length
  const earlier = checks ? errors.filter((r) => r.support < cut).length : 0
  const tie =
    slots < group.length
      ? {
          support: cut,
          slots,
          size: group.length,
          low: earlier + Math.max(0, slots + wrong - group.length),
          high: earlier + Math.min(slots, wrong),
        }
      : null

  return {
    cases,
    checks,
    total,
    found,
    random,
    errors,
    tie,
    split: disagreements.length,
    splitErrors: disagreements.filter((r) => r.error).length,
  }
}
