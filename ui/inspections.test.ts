import { describe, it, expect } from 'vitest'
import {
  applyStep,
  handoff,
  parseHandoff,
  binding,
  scenarioFor,
  scenarios,
  startBook,
  stateAt,
  validateSnapshot,
  minute,
  type Attempt,
  type Command,
} from './inspections'

describe('shelf decision replay', () => {
  it('reads every reachable history with the same result after export', () => {
    let leaves = 0
    for (const s of scenarios) {
      const walk = (a: Attempt) => {
        const node = stateAt(s, a.actions).current
        const wire = handoff(s, a)
        const content = JSON.stringify(wire, null, 2)
        expect(content.length).toBeLessThan(24000)
        expect(content).not.toMatch(/front-[ab]|side-[ab]|blocked/i)
        for (const row of wire.history) {
          expect(row.photo).toMatch(/^(incident|[a-f0-9]{12})$/)
          if (!row.opinion) expect(row.observed).toBeNull()
        }
        expect(parseHandoff(content).attempt.actions).toEqual(a.actions)
        expect(validateSnapshot(s, { ...a, binding, state: node })).toEqual(a)
        expect(wire.verifiedCorrections).toBe(node.status === 'verified' ? 1 : 0)
        if (node.verified) {
          expect(a.actions.slice(-4)).toEqual(['slot-b', 'report', 'check', 'slot-a'])
          expect(wire.history.at(-1)?.observed?.A).toBe('berry')
        }
        const keys = Object.keys(node.actions) as Command[]
        if (!keys.length) leaves++
        for (const action of keys) walk(applyStep(s, a, action))
      }
      walk(startBook()[s.id])
    }
    expect(leaves).toBeGreaterThan(20)
    expect(minute(-60)).toBe('08:00')
    expect(minute(17)).toBe('09:17')
  })
  it('resumes exact earlier preview files and exports anonymous IDs on the next save', () => {
    const s = scenarioFor('recheck')
    const steps: Command[] = ['inspect', 'slot-b', 'report', 'check']
    const wire = handoff(s, { case: s.id, actions: steps, revision: steps.length })
    const photos = ['incident', 'front-b', 'front-b', 'front-b', 'side-a']
    const old = {
      ...wire,
      history: wire.history.map((row, i) => ({ ...row, photo: photos[i] })),
    }
    const previous = JSON.stringify(old, null, 2)
    const { scenario, attempt } = parseHandoff(previous)
    expect(handoff(scenario, attempt)).toEqual(wire)
    expect(wire.history.at(-1)?.observed).toBeNull()
    expect(() => parseHandoff(previous.replace('side-a', 'side-b'))).toThrow()
    expect(() => parseHandoff(previous.replace('front-b', wire.history[1].photo))).toThrow()
    expect(() =>
      parseHandoff(previous.replace('"verifiedCorrections": 0', '"verifiedCorrections": 1')),
    ).toThrow()
  })
  it('rejects stale sources, tampering, unsupported actions, arbitrary notes and extra fields', () => {
    const s = scenarioFor()
    const first = startBook()[s.id]
    const wire = handoff(s, first)
    const text = JSON.stringify(wire, null, 2)
    for (const v of [
      null,
      {},
      { ...wire, case: 'other' },
      { ...wire, binding: '0'.repeat(64) },
      { ...wire, steps: ['__proto__'] },
      { ...wire, steps: ['slot-a'] },
      { ...wire, steps: [{}] },
      { ...wire, verifiedCorrections: 1 },
      { ...wire, note: 'hidden' },
      { ...wire, incident: { ...wire.incident, plan: 8 } },
    ]) {
      expect(() => parseHandoff(JSON.stringify(v, null, 2))).toThrow()
    }
    expect(() =>
      parseHandoff(text.replace('"simulated": true', '"simulated": false, "simulated": true')),
    ).toThrow()
    expect(() => parseHandoff(' '.repeat(24001))).toThrow()
    expect(() =>
      validateSnapshot(s, { ...first, binding, state: { ...s.nodes[0], verified: true } }),
    ).toThrow()
    expect(() => applyStep(s, first, 'restart')).toThrow()
    expect(() => applyStep(s, first, 'report')).toThrow()
    expect(() => applyStep(s, { ...first, case: 'sign' }, 'inspect')).toThrow()
  })
  it('retains the original plan when the proposed visit is withdrawn', () => {
    const s = scenarioFor('revised')
    const initial = startBook()[s.id]
    const saved = applyStep(s, initial, 'withdraw')
    const wire = handoff(s, saved)
    expect(wire.incident.plan).toBe(7)
    expect(wire.history.at(-1)?.plan).toBe(8)
    expect(wire.history.at(-1)?.reported).toBe(false)
    expect(wire.verifiedCorrections).toBe(0)
    expect(applyStep(s, saved, 'restart')).toEqual({ ...initial, revision: 2 })
  })
})
