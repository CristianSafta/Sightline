import ledger from '../docs/inspection-cases.json'
import { api } from './api'
import { portable } from './portable'

// Each graph is enumerated from the Python policy. Installed saves are replayed by
// that policy on the server. The offline graph never accepts an imported status.
export const commands = [
  'inspect',
  'slot-a',
  'slot-b',
  'unclear',
  'report',
  'check',
  'withdraw',
  'retake',
  'check-plan',
] as const
export type Command = (typeof commands)[number]
export type Edit = Command | 'restart'
export const outcomes = [
  'pending',
  'withdraw',
  'withdrawn',
  'plan-hold',
  'review-photo',
  'verify-photo',
  'need-view',
  'disagree',
  'confirmed',
  'reported',
  'superseded',
  'already-clear',
  'wrong-fixture',
  'stale-photo',
  'verified',
  'not-fixed',
] as const
export type Outcome = (typeof outcomes)[number]
export type Fields = {
  status: Outcome
  at: number
  photo: string
  plan: number | null
  opinion: string | null
  reported: boolean
  visited: boolean
  verified: boolean
}
type Node = Fields & { actions: Partial<Record<Command, number>> }
type Evidence = { digest: string; fixture: string; at: number; key: string; reading: string }
type Layout = { revision: number; effective: number | null; announced: number; slots: string[] }
export type Scenario = { id: string; title: string; nodes: Node[]; photos: Evidence[]; plans: Layout[] }
type Source = { file: string; sha256: string; key: string; observed: Record<string, string> | null }
export const incident = ledger.observation
export const pictures = ledger.views as Record<string, Source>
export const scenarios = ledger.cases as Scenario[]
export const binding = ledger.binding
export type Attempt = { case: string; revision: number; actions: Command[] }
export type Book = Record<string, Attempt>
type Remote = Attempt & { binding: string; state: Fields }
export const startBook = (): Book =>
  Object.fromEntries(scenarios.map((s) => [s.id, { case: s.id, revision: 0, actions: [] }]))
export const scenarioFor = (id?: string | null) => scenarios.find((r) => r.id === id) ?? scenarios[0]
export function minute(offset: number) {
  const clock = 9 * 60 + offset
  return String(Math.floor(clock / 60)).padStart(2, '0') + ':' + String(clock % 60).padStart(2, '0')
}
export function atRevision(scenario: Scenario, number: number | null) {
  return scenario.plans.find((p) => p.revision === number)
}
export function stateAt(s: Scenario, actions: readonly Command[]) {
  let current = s.nodes[0]
  const history = [current]
  for (const action of actions) {
    const next = current.actions[action]
    if (!commands.includes(action) || next === undefined || !s.nodes[next])
      throw Error('This step is out of sequence.')
    current = s.nodes[next]
    history.push(current)
  }
  return { current, history }
}
function fields(node: Node): Fields {
  const { at, opinion, photo, plan, reported, status, verified, visited } = node
  return { at, opinion, photo, plan, reported, status, verified, visited }
}
export function applyStep(s: Scenario, a: Attempt, action: Edit): Attempt {
  if (a.case !== s.id) throw Error('Select the matching case before continuing.')
  if (action === 'restart' && !a.actions.length) throw Error('This case is already at the start.')
  const actions = action === 'restart' ? [] : [...a.actions, action]
  stateAt(s, actions)
  return { case: s.id, revision: a.revision + 1, actions }
}

export function validateSnapshot(s: Scenario, r: Remote): Attempt {
  const mismatch = () =>
    Error('The saved review and this screen are out of sync. Reload the saved steps.')
  if (
    r.case !== s.id ||
    r.binding !== binding ||
    !Number.isSafeInteger(r.revision) ||
    !Array.isArray(r.actions) ||
    r.revision < r.actions.length ||
    !r.state
  )
    throw mismatch()
  const f = fields(stateAt(s, r.actions).current)
  for (const key of Object.keys(f) as (keyof Fields)[]) if (f[key] !== r.state[key]) throw mismatch()
  return { case: s.id, actions: r.actions, revision: r.revision }
}

// In memory only. Returning to the exercise in this document keeps the current
// steps, while a new page starts clean. No cookies, localStorage or API in a file.
let practice = startBook()
export async function loadBook(signal?: AbortSignal): Promise<Book> {
  if (portable) return practice
  const list = await api<Remote[]>('/api/inspections', 'GET', undefined, signal)
  if (!Array.isArray(list) || list.length !== scenarios.length) throw Error('Reload the saved steps.')
  return Object.fromEntries(
    scenarios.map((s) => {
      const row = list.find((v) => v.case === s.id)
      if (!row) throw Error('The practice case is missing.')
      return [s.id, validateSnapshot(s, row)]
    }),
  )
}
export async function saveStep(s: Scenario, a: Attempt, action: Edit) {
  const expected = applyStep(s, a, action)
  if (portable) {
    practice = { ...practice, [s.id]: expected }
    return expected
  }
  const r = await api<Remote>('/api/inspections/' + s.id, 'POST', {
    binding,
    revision: a.revision,
    action,
  })
  const next = validateSnapshot(s, r)
  if (next.revision !== expected.revision || next.actions.join() !== expected.actions.join())
    throw Error('Reload the saved steps to see the latest decision.')
  return next
}

export function handoff(s: Scenario, a: Attempt) {
  if (a.case !== s.id) throw Error('Wrong case for this observation.')
  const { current, history } = stateAt(s, a.actions)
  return {
    schema: 'sightline-inspection-replay/1',
    simulated: true,
    binding,
    incident,
    case: s.id,
    clock: ledger.clock,
    plans: s.plans,
    steps: a.actions,
    history: history.map((row, i) => {
      const image = s.photos.find((p) => p.key === row.photo)
      const observed = image && row.opinion ? pictures[row.photo].observed : null
      return {
        ...fields(row),
        // The internal scene names include the answer. Use the study's anonymous
        // image ID throughout a replay, including before the reviewer has chosen.
        photo: image ? pictures[image.key].key : row.photo,
        action: i === 0 ? 'review' : a.actions[i - 1],
        photoSha256: image?.digest ?? incident.initial[1].sha256,
        fixture: image?.fixture ?? incident.fixture,
        captured: image?.at ?? incident.at,
        observed,
      }
    }),
    verifiedCorrections: current.verified ? 1 : 0,
  }
}
export function parseHandoff(content: string) {
  const message = 'Choose an unmodified Sightline practice JSON from this release.'
  if (!content.length || content.length > 24000) throw Error(message)
  try {
    const value = JSON.parse(content)
    const scenario = scenarioFor(value.case)
    if (value.case !== scenario.id || !Array.isArray(value.steps) || value.steps.length > 8)
      throw Error()
    const attempt: Attempt = { case: scenario.id, revision: value.steps.length, actions: value.steps }
    const rebuilt = handoff(scenario, attempt)
    // Exact exported format also rejects duplicate keys and hidden extra fields.
    const normalized = content.trim().replaceAll('\r\n', '\n')
    if (JSON.stringify(rebuilt, null, 2) !== normalized) {
      // Earlier preview files used scene names. Recreate that exact format from
      // the validated actions, never trusting an imported ID or outcome.
      const { history } = stateAt(scenario, attempt.actions)
      const previous = {
        ...rebuilt,
        history: rebuilt.history.map((row, i) => ({ ...row, photo: history[i].photo })),
      }
      if (JSON.stringify(previous, null, 2) !== normalized) throw Error()
    }
    return { scenario, attempt }
  } catch {
    throw Error(message)
  }
}
export function resumeHandoff(content: string) {
  if (!portable) throw Error('Use the offline practice file to resume an exported review.')
  const { scenario, attempt } = parseHandoff(content)
  practice = { ...practice, [scenario.id]: attempt }
  return { scenario, book: practice }
}
