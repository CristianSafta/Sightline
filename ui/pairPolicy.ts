import type { Layout, Result } from './api'
import { zones } from './utils'

type Grid = Pick<Layout, 'rows' | 'cols'>
type Method = Pick<Result, 'model' | 'version'>
type Observation = { target: string; manual: string | null; local: string | null }
export type JointCount = { target: string; local: string; manual: string; count: number }
export type Resolution = 'cell' | 'row' | 'bay'

export function atLevel(id: string, level: Resolution) {
  if (id === 'off' || id === 'unknown' || level === 'cell') return id
  return level === 'row' ? id[0] : 'bay'
}

function labelsFor({ rows, cols }: Grid) {
  for (const size of [rows, cols]) {
    if (!Number.isInteger(size) || size < 1 || size > 4)
      throw Error('Choose between 1 and 4 rows and columns.')
  }
  return [...zones(rows, cols), 'off', 'unknown']
}

function methodInfo({ model, version }: Method) {
  if (typeof model !== 'string' || typeof version !== 'string')
    throw Error('Each method needs a model and version.')
  return { model, version }
}

function emptyPolicy() {
  return { correct: 0, wrong: 0, withheld: 0, falseShelf: 0, wrongCell: 0, missedShelf: 0, consulted: 0 }
}

/** Combine cameras by concatenating their joint counts. Collapse both answers and
 * the reference before testing agreement. Workload includes unscorable pairs. */
export function scorePairs(layout: Grid, joint: readonly JointCount[], resolution: Resolution = 'cell') {
  const labels = labelsFor(layout)
  if (!['cell', 'row', 'bay'].includes(resolution)) throw Error('Choose cell, row or bay.')
  function collapse(id: string) {
    if (!labels.includes(id)) throw Error('The target or prediction does not match this grid.')
    return atLevel(id, resolution)
  }

  const policies = {
    local: emptyPolicy(),
    fill: emptyPolicy(),
    check: emptyPolicy(),
    manual: emptyPolicy(),
  }
  const { fill, check } = policies
  let completed = 0
  let unscorable = 0
  let outside = 0
  let sharedWrong = 0
  let sharedWrongShelf = 0
  for (const row of joint) {
    const { count } = row
    if (!Number.isSafeInteger(count) || count <= 0 || !Number.isSafeInteger(completed + count))
      throw Error('Choose positive whole frequencies within the safe count range.')
    const target = collapse(row.target)
    const local = collapse(row.local)
    const manual = collapse(row.manual)
    completed += count
    if (target === 'unknown') unscorable += count
    if (target === 'off') outside += count

    function record(policy: ReturnType<typeof emptyPolicy>, answer: string, consult: boolean) {
      if (consult) policy.consulted += count
      if (target === 'unknown') return
      if (answer === 'unknown') policy.withheld += count
      else if (answer === target) policy.correct += count
      else {
        policy.wrong += count
        if (target === 'off') policy.falseShelf += count
        else if (answer === 'off') policy.missedShelf += count
        else policy.wrongCell += count
      }
    }

    const gap = local === 'unknown'
    const shelf = !gap && local !== 'off'
    const filled = gap ? manual : local
    record(policies.local, local, false)
    record(fill, filled, gap)
    record(check, shelf && local !== manual ? 'unknown' : filled, gap || shelf)
    record(policies.manual, manual, true)
    if (target !== 'unknown' && !gap && local === manual && local !== target) {
      sharedWrong += count
      if (shelf) sharedWrongShelf += count
    }
  }
  return {
    completed,
    scorable: completed - unscorable,
    unscorable,
    outside,
    policies,
    diagnostics: {
      extraConsultations: check.consulted - fill.consulted,
      wrongRemoved: fill.wrong - check.wrong,
      correctLost: fill.correct - check.correct,
      sharedWrong,
      sharedWrongShelf,
    },
  }
}

/** Each selection contributes once. Missing manual reads lack both estimates,
 * missing local reads have a manual estimate only. Explicit unknowns are reads. */
export function pairReport(
  layout: Grid,
  observations: readonly Observation[],
  methods: { manual: Method; local: Method },
) {
  const labels = labelsFor(layout)
  if (!Array.isArray(observations) || observations.length < 1 || observations.length > 100)
    throw Error('Choose between 1 and 100 photos for a camera check.')
  const selected = Object.fromEntries(labels.map((id) => [id, 0]))
  const missing = { ...selected }
  const counts = new Map<string, JointCount>()
  let missingManual = 0
  let missingLocal = 0
  for (const { target, local, manual } of observations) {
    if (
      !labels.includes(target) ||
      (local !== null && !labels.includes(local)) ||
      (manual !== null && !labels.includes(manual))
    )
      throw Error('The target or prediction does not match this grid.')
    if (manual === null && local !== null) throw Error('A local estimate needs a paired reader result.')
    selected[target]++
    if (manual === null || local === null) {
      missing[target]++
      if (manual === null) missingManual++
      else missingLocal++
      continue
    }
    const key = [target, local, manual].join('/')
    const entry = counts.get(key)
    if (entry) entry.count++
    else counts.set(key, { target, local, manual, count: 1 })
  }

  const joint = [...counts.keys()].sort().map((key) => counts.get(key)!)
  return {
    schema: 'sightline-camera-paired-v1' as const,
    rows: layout.rows,
    cols: layout.cols,
    methods: { manual: methodInfo(methods.manual), local: methodInfo(methods.local) },
    selected: observations.length,
    selected_known: observations.length - selected.unknown,
    missing: missingManual + missingLocal,
    missing_manual: missingManual,
    missing_local: missingLocal,
    selected_by_target: selected,
    missing_by_target: missing,
    joint,
    ...scorePairs(layout, joint),
  }
}

export type PairReport = ReturnType<typeof pairReport>
