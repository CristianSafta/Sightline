import films from '../docs/can-films.json'
import report from '../docs/can-results.json'
import protocol from '../docs/can-protocol.md?raw'

export const routes = ['AA', 'AB', 'BA', 'BB'] as const
export const plans = ['start', 'A', 'B', 'either'] as const
export const labels = ['berry', 'apple', 'orange'] as const
export const slots = ['A', 'B'] as const
export type Route = (typeof routes)[number]
export type Plan = (typeof plans)[number]
export type Flavour = (typeof labels)[number]
export type Slot = (typeof slots)[number]
export type Position = { start: Slot | 'unknown'; end: Slot | 'unknown'; flavour: Flavour | 'unknown' }
export const questions = ['position', 'direction', 'pair', 'return', 'history'] as const
export type Question = (typeof questions)[number]
type Track = { x: number | null; y: number | null; correlation: number }
type Answer = Position | string
export type Trial = {
  source: number[]
  indices: number[]
  expected: Answer
  valid: boolean
  task: Question
  answer: Answer
  prompt: string
  control: null | {
    answer: Answer
    track?: Track[]
    middle?: string
    difference?: Record<Slot, number>
    change?: boolean
  }
}
type Block = {
  frames: Record<string, { file: string; png: string; rgb: string; webp: string }>
  answers: Record<string, string>
  trials: Record<string, Trial>
  summary: typeof report.blocks.berry.summary
}
export const changes = report as {
  blocks: Record<Flavour, Block>
  presentations: number
  crop: number[]
  model: string
  origin: string
  protocol: string
}
export const videoFacts = films
export const planNames = { start: 'Start slot', A: 'A only', B: 'B only', either: 'Either' }
export const actionNames = {
  two: 'Endpoints only',
  five: 'Five views',
  out: 'Out · five',
  in: 'In · five',
  pair_out: 'Out · pair',
  pair_in: 'In · pair',
  pull: 'Pulled out',
  grip: 'Grip only',
  approach: 'Approach',
  gap: 'Missing view',
  witness: 'Pull visible',
}
export type Scenario = keyof typeof actionNames
export const groups = [
  { label: 'Position', scenarios: ['two', 'five'] },
  { label: 'Direction', scenarios: ['out', 'in', 'pair_out', 'pair_in'] },
  { label: 'Return', scenarios: ['pull', 'grip', 'approach'] },
  { label: 'Missing view', scenarios: ['gap', 'witness'] },
] as const satisfies readonly { label: string; scenarios: readonly Scenario[] }[]
const scenarios = groups.flatMap((g) => [...g.scenarios]) as Scenario[]
export type CaseSelection = { route: Route; label: Flavour; scenario: Scenario }
export type Choice = { route: Route; plan: Plan; sample: CaseSelection }
function match<T extends string>(key: string | null, list: readonly T[], fallback: T): T {
  return list.find((t) => t === key) ?? fallback
}
export function selection({ route, label, scenario }: CaseSelection): CaseSelection {
  const actual = scenario === 'two' || scenario === 'five' ? route : route[0] === 'A' ? 'AA' : 'BB'
  return { route: actual, label, scenario }
}
export function readChoice(query: URLSearchParams): Choice {
  const route = match(query.get('route'), routes, 'AB')
  return {
    route,
    plan: match(query.get('plan'), plans, 'start'),
    sample: selection({
      route: match(query.get('example'), routes, route),
      label: match(query.get('label'), labels, 'berry'),
      scenario: match(query.get('case'), scenarios, 'five'),
    }),
  }
}
export function address({ route, plan, sample }: Choice) {
  return new URLSearchParams({
    study: 'transfer',
    route,
    plan,
    label: sample.label,
    example: sample.route,
    case: sample.scenario,
  }).toString()
}
export function sampleOf(sample: CaseSelection) {
  const { route, label, scenario } = selection(sample)
  const block = changes.blocks[label]
  const key = route + '_' + scenario
  const trial = block.trials[key]
  return {
    trial,
    raw: block.answers[key],
    frames: trial.source.map((i) => block.frames[String(i)]),
    key,
  }
}
export function samePlan(route: Route, plan: Plan): Slot | 'either' {
  return plan === 'start' ? (route[0] as Slot) : plan
}
export function suggestion(reading: Answer, plan: Slot | 'either', label: Flavour) {
  if (
    typeof reading === 'string' ||
    reading.end === 'unknown' ||
    reading.flavour === 'unknown' ||
    reading.flavour !== label
  )
    return 'unresolved' as const
  return plan === 'either' || plan === reading.end ? ('allowed' as const) : ('check' as const)
}
export function comparePlacement(sample: CaseSelection, plan: Plan) {
  const { trial, key } = sampleOf(sample)
  if (trial.task !== 'position' || !trial.control) throw Error('Choose a position trial.')
  const expected = samePlan(sample.route, plan)
  const astra = trial.answer as Position
  const local = trial.control.answer as Position
  const agree = trial.valid && astra.end === local.end && astra.flavour === local.flavour
  return {
    key,
    label: sample.label,
    plan: expected,
    local,
    astra,
    meanChange: trial.control.difference,
    result: agree ? suggestion(local, expected, sample.label) : ('unresolved' as const),
  }
}
export function wording(v: Answer) {
  if (typeof v !== 'string') {
    const name = v.flavour === 'unknown' ? 'Unclear' : v.flavour[0].toUpperCase() + v.flavour.slice(1)
    return (
      name +
      ' · ' +
      (v.start === 'unknown' ? '?' : v.start) +
      ' → ' +
      (v.end === 'unknown' ? '?' : v.end)
    )
  }
  return (
    (
      {
        in: 'Back in',
        out: 'Outward',
        unknown: 'Unknown',
        still: 'Still',
        seen: 'Seen',
        absent: 'Not seen',
        yes: 'Yes',
        no: 'No',
      } as Record<string, string>
    )[v] ?? 'Unclear'
  )
}
const [intro, ...instructions] = protocol
  .replaceAll('\r', '')
  .split('\n')
  .filter((line) => line.startsWith('> '))
  .map((line) => line.slice(2))
const order: readonly Question[] = ['position', 'return', 'direction', 'pair', 'history']
export function promptOf(task: Question) {
  return intro + '\n\n' + instructions[order.indexOf(task)] + '\n'
}
export function movieFrame(at: number) {
  return Math.max(0, Math.min(films.frames - 1, Math.floor(at * films.fps + 0.00001)))
}
export function phase(route: Route, frame: number) {
  const events = films.events.routes[route]
  const has = (periods: { first: number; last: number }[]) =>
    periods.some(({ first, last }) => frame >= first && frame <= last)
  const slot = has(events.seat_a) ? 'A' : has(events.seat_b) ? 'B' : null
  if (has(events.at_full_pull)) return route[0] === route[1] ? 'Held out' : 'Changing rows'
  if (has(events.lifted_off_seat)) return frame < films.frames / 2 ? 'Lifting out' : 'Putting back'
  if (has(events.closed_grip)) return 'Gripped in ' + slot
  return 'Seated in ' + slot
}
export function tally() {
  const rows = Object.values(changes.blocks).flatMap((b) => Object.values(b.trials))
  const present = (task: Question, n: number) =>
    rows.filter((r) => r.task === task && r.source.length === n)
  const score = (group: Trial[]) => {
    const exact = (a: Answer, b: Answer) =>
      typeof a === 'string' || typeof b === 'string'
        ? a === b
        : a.start === b.start && a.end === b.end && a.flavour === b.flavour
    return {
      n: group.length,
      astra: group.filter((r) => r.valid && exact(r.answer, r.expected)).length,
      local: group.some((r) => r.control === null)
        ? null
        : group.filter((r) => r.control && exact(r.control.answer, r.expected)).length,
    }
  }
  return [
    ['Placement · two', score(present('position', 2))],
    ['Placement · five', score(present('position', 5))],
    ['Direction · pair only', score(present('pair', 2))],
    ['Direction · five', score(present('direction', 5))],
    ['Visible returns', score(present('return', 5).filter((r) => r.expected === 'seen'))],
    ['No visible return', score(present('return', 5).filter((r) => r.expected === 'absent'))],
    ['Known history', score(present('history', 5).filter((r) => r.expected === 'yes'))],
    ['Unknowable history', score(present('history', 5).filter((r) => r.expected === 'unknown'))],
  ] as const
}
