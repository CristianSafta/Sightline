/** Hold all accepted estimates fixed. Allocate every unknown unit to one alternative. */
export type Allocation = { id: string; name: string; value: number }
export function stressRanking(zones: readonly Allocation[], unknown: number, selected?: string) {
  if (zones.length < 2 || unknown <= 0) return null
  const [first, ...others] = [...zones].sort((a, b) => b.value - a.value)
  if (!first.value) return null
  const runner = others[0]
  const other = others.find((z) => z.id === selected) ?? runner
  const lead = first.value - runner.value
  const status = lead === 0 ? 'tied' : lead < unknown ? 'changes' : lead === unknown ? 'ties' : 'holds'
  const possible = other.value + unknown
  const outcome = possible > first.value ? 'overtakes' : possible === first.value ? 'ties' : 'below'
  return { status, first, other, others, lead, possible, outcome } as const
}
