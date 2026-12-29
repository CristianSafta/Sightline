import { describe, expect, it } from 'vitest'
import { slots } from './customer'
import { contrastFor, cropAt } from './oneFrame'

describe('paired Astra inputs', () => {
  it('changes just one decoded picture and the corresponding answer across all eight contrasts', () => {
    for (const start of slots)
      for (const target of slots)
        for (const mode of ['look', 'item'] as const) {
          const {
            visits: [first, second],
            different,
            changedIndex,
          } = contrastFor(start, target, mode)
          expect(different.filter(Boolean)).toHaveLength(1)
          expect(changedIndex).toBe(mode === 'look' ? 0 : 3)
          expect(first.views.map((v, i) => v.sha256 !== second.views[i].sha256)).toEqual(different)
          expect(first.views.map((v, i) => v.png !== second.views[i].png)).toEqual(different)
          expect(first.answers.map((v, i) => v !== second.answers[i])).toEqual([
            mode === 'look',
            false,
            mode === 'item',
          ])
          expect(first.clip.split).toBe(start + target + 'R')
          expect(second.clip.split).toBe(second.clip.reference)
        }
  })

  it('keeps the original eye or the entire target can on screen in the common crop', () => {
    for (const target of slots)
      for (const start of slots)
        for (const mode of ['item', 'look'] as const) {
          const { visits } = contrastFor(start, target, mode)
          for (const { views } of visits)
            views.forEach((picture, i) => {
              const { x, y, width } = cropAt(i, target)
              const [x1, y1, x2, y2] = i === 0 ? [...picture.eye, ...picture.eye] : picture.boxes[target]
              expect(x1).toBeGreaterThanOrEqual(x - width / 2)
              expect(x2).toBeLessThanOrEqual(x + width / 2)
              expect(y1).toBeGreaterThanOrEqual(y - (width * 9) / 32)
              expect(y2).toBeLessThanOrEqual(y + (width * 9) / 32)
              expect(
                Math.min(
                  x - width / 2,
                  y - (width * 9) / 32,
                  1280 - x - width / 2,
                  720 - y - (width * 9) / 32,
                ),
              ).toBeGreaterThanOrEqual(0)
            })
        }
  })
})
