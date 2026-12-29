import { expect, it } from 'vitest'
import archive from '../docs/confirmation.json'
import { shelfAgreement } from './ConfirmationStudy'
import { scorePairs } from './pairPolicy'

const [first, second] = archive.cameras.map((c) => c.report.joint)
const grid = { rows: 2, cols: 3 }
const total = (ns: number[]) => ns.reduce((a, b) => a + b, 0)

for (const [view, joint] of [
  ['camera 0', first],
  ['camera 1', second],
  ['both cameras', [...first, ...second]],
] as const) {
  for (const level of ['cell', 'row', 'bay'] as const)
    it(`reconciles every agreement mark with the rule totals for ${view} by ${level}`, () => {
      const { cells, kept, withheld, different } = shelfAgreement(joint, level)
      const { diagnostics } = scorePairs(grid, joint, level)
      expect(kept + withheld + different).toBe(diagnostics.extraConsultations)
      expect(withheld + different).toBe(diagnostics.wrongRemoved + diagnostics.correctLost)
      expect(total(cells.map((c) => c.wrong))).toBe(diagnostics.sharedWrongShelf)
      for (const cell of cells) {
        expect(cell.origins.get(cell.id) ?? 0).toBe(cell.right)
        expect(total([...cell.origins.values()])).toBe(cell.right + cell.wrong)
      }
    })
}

it('preserves the target breakdown behind each of the four B2 errors', () => {
  const { mostErrors } = shelfAgreement([...first, ...second], 'cell')
  expect(mostErrors).toMatchObject({ id: 'B2', right: 2, wrong: 4 })
  expect(Object.fromEntries(mostErrors.origins)).toEqual({ B2: 2, B3: 1, off: 3 })
})
