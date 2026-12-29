import { gtin } from './packReader'
import type { PhotoReport } from './photo'

export const limit = 96
export const berry = '9520000000011'
export const orange = '9520000000028'
export type ShelfSlot = {
  id: string
  name: string
  expected: string
  survey: { name: string; count: number } | null
}
export type ShelfPlan = { fixture: string; revision: string; slots: ShelfSlot[] }
export type Check = {
  slot: string
  recorded: string
  source: 'photo' | 'entry' | 'unreadable' | 'sample'
  observed: string | null
}
export type PackVisit = { practice: boolean; plan: ShelfPlan; checks: Check[] }
export type Reading = Pick<Check, 'observed' | 'source'>
export const blankSlot = (id = ''): ShelfSlot => ({ id, name: '', expected: '', survey: null })
export function practiceVisit(): PackVisit {
  return {
    practice: true,
    plan: {
      fixture: 'Cooler 04',
      revision: 'Practice 7B',
      slots: [{ id: 'B', name: 'Pulp Orange', expected: orange, survey: null }],
    },
    checks: [],
  }
}
// Survey names document a prior assumption. The operator provides an independent mapping.
export function fromSurvey(report: PhotoReport): ShelfPlan {
  return {
    fixture: report.period?.view ?? '',
    revision: '',
    slots: report.zones.map(({ id, name, count }) => ({ ...blankSlot(id), survey: { name, count } })),
  }
}
function field(raw: string, label: string, max: number) {
  if (typeof raw !== 'string' || /[\p{C}\p{Zl}\p{Zp}]/u.test(raw))
    throw Error('Check the text in ' + label + '.')
  const s = raw
    .normalize('NFC')
    .trim()
    .replace(/\p{Zs}+/gu, ' ')
  if (!s || [...s].length > max) throw Error('Enter ' + label + ' (1–' + max + ' characters).')
  return s
}
export function packCode(value: string, practice: boolean) {
  const code = gtin(value)
  if (!code)
    throw Error('Check the digits. Use 12 digits for UPC-A or 13 for EAN-13, including the check digit.')
  if (practice && code !== berry && code !== orange)
    throw Error('Practice accepts only the two sample codes. Choose Your shelf to check your own pack.')
  if (!practice && code.startsWith('952'))
    throw Error('952 is reserved for demonstrations. Use a real product code for your shelf.')
  return code
}
export function planFor(p: ShelfPlan, practice = false): ShelfPlan {
  const fixture = field(p.fixture, 'a fixture name', 60)
  const revision = field(p.revision, 'a plan revision', 40)
  if (!Array.isArray(p.slots) || p.slots.length < 1 || p.slots.length > 16)
    throw Error('Include between 1 and 16 slots.')
  const seen = new Set<string>()
  const products = new Map<string, string>()
  let total = 0
  const slots = p.slots.map(({ id: raw, name: title, expected: digits, survey: prior }, i) => {
    const id = field(raw, 'a label for slot ' + (i + 1), 24)
    const key = id.toLowerCase()
    if (seen.has(key)) throw Error('Slot ' + id + ' is already on this list.')
    seen.add(key)
    const name = field(title, 'a planned product for ' + id, 60)
    let expected: string
    try {
      expected = packCode(digits, practice)
    } catch (e) {
      throw Error('Slot ' + id + ' · ' + (e as Error).message)
    }
    if (products.has(expected) && products.get(expected) !== name)
      throw Error('The code for ' + id + ' already names a different product in this plan.')
    products.set(expected, name)
    let survey: ShelfSlot['survey'] = null
    if (prior !== null) {
      if (
        !/^[A-D][1-4]$/.test(id) ||
        !Number.isSafeInteger(prior.count) ||
        prior.count < 0 ||
        (total += prior.count) > 100
      )
        throw Error('Check the original survey counts.')
      survey = {
        name: prior.name === '' ? '' : field(prior.name, 'a survey name', 40),
        count: prior.count,
      }
    }
    return { id, name, expected, survey }
  })
  const plan = { fixture, revision, slots }
  if (practice && JSON.stringify(plan) !== JSON.stringify(practiceVisit().plan))
    throw Error('Wrong practice plan.')
  return plan
}
export function recordPack(
  v: PackVisit,
  slot: string,
  reading: Reading,
  recorded = new Date().toISOString(),
): PackVisit {
  if (v.checks.length >= limit) throw Error('Save this visit and start a new list.')
  if (!v.plan.slots.some((s) => s.id === slot)) throw Error('Choose a slot in this plan.')
  if (
    typeof recorded !== 'string' ||
    !/^[1-9]\d{3}-/.test(recorded) ||
    !Number.isFinite(Date.parse(recorded)) ||
    new Date(recorded).toISOString() !== recorded ||
    (v.checks.length && v.checks.at(-1)!.recorded > recorded)
  )
    throw Error('Check the device time. Entries must stay in time order.')
  const { source, observed: code } = reading
  if (
    !['photo', 'entry', 'sample', 'unreadable'].includes(source) ||
    (source === 'sample' && !v.practice) ||
    (source === 'photo' && v.practice) ||
    (source === 'unreadable') !== (code === null)
  )
    throw Error('Check the source of this reading.')
  const observed = code === null ? null : packCode(code, v.practice)
  const entry = { slot, recorded, source, observed }
  return { ...v, checks: [...v.checks, entry] }
}
export function summary(v: PackVisit, id: string) {
  const slot = v.plan.slots.find((s) => s.id === id)!
  const checks = v.checks.filter((c) => c.slot === id)
  const distinct = new Set(checks.map((c) => c.observed).filter(Boolean))
  const last = checks.at(-1)
  const state = !last
    ? 'pending'
    : distinct.size > 1
      ? 'conflict'
      : !last.observed
        ? 'unreadable'
        : last.observed === slot.expected
          ? 'match'
          : 'different'
  return { slot: id, attempts: checks.length, state } as const
}
export const receipt = (v: PackVisit) => ({
  schema: 'sightline-pack-check/1',
  practice: v.practice,
  plan: v.plan,
  checks: v.checks,
  outcomes: v.plan.slots.map((s) => summary(v, s.id)),
})
const importError = 'Use an unmodified Sightline pack check JSON, up to 96 KiB.'
export async function readVisit(file: File) {
  if (!file.size || file.size > 96 * 1024) throw Error(importError)
  try {
    const raw = new TextDecoder('utf-8', { fatal: true })
      .decode(await file.arrayBuffer())
      .trim()
      .replaceAll('\r\n', '\n')
    const { practice, plan, checks } = JSON.parse(raw)
    if (typeof practice !== 'boolean' || !Array.isArray(checks) || checks.length > limit) throw Error()
    let visit: PackVisit = { practice, plan: planFor(plan, practice), checks: [] }
    for (const c of checks) visit = recordPack(visit, c.slot, c, c.recorded)
    // Accept only our exact serialization, including each reconstructed outcome.
    // This is a consistency check. An imported file has no trusted author or clock.
    if (JSON.stringify(receipt(visit), null, 2) !== raw) throw Error()
    return visit
  } catch {
    throw Error(importError)
  }
}
