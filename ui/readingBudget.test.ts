import { describe, it, expect } from 'vitest'
import {
  summarizeEndings,
  filterEffect,
  inspecting,
  labels,
  replies,
  rate,
  signed,
  type Results,
  type Matrix,
} from './readingBudget'
function row(offers: number, hits: number): Results {
  return {
    offers,
    hits,
    extra: offers - hits,
    duplicates: 0,
    clipped: 0,
    opening: 0,
    anywhere: hits,
    inclusive: hits,
  }
}
describe('one suggestion per clip', () => {
  it('counts lost hits and extra checks separately at a matched review count', () => {
    const strongest = row(49, 30),
      gate = row(35, 27),
      matched = row(35, 26)
    expect(filterEffect({ strongest, gate, matched })).toEqual({
      dropped: 3,
      avoided: 11,
      gain: 1,
      keep: '90%',
      enough: true,
      beats: true,
    })
    expect(filterEffect({ strongest, gate: row(35, 26), matched })).toMatchObject({
      enough: false,
      beats: false,
    })
    expect(() => filterEffect({ strongest, gate, matched: row(36, 25) })).toThrow(/same review budget/)
    expect(() => filterEffect({ strongest, gate: row(35, 31), matched })).toThrow(/select from/)
  })
  it('does not turn unclear or failed readings into a different decided class', () => {
    const m = Object.fromEntries(
      labels.map((a) => [a, Object.fromEntries(replies.map((w) => [w, 0]))]),
    ) as Matrix
    m.product.product = 3
    m.product.shelf = 2
    m.shelf.product = 1
    m.product.unknown = 2
    m.shelf.invalid = 1
    m.withdraw.product = 4
    m.other.other = 1
    m.reach.other = 1
    expect(summarizeEndings(m, inspecting)).toEqual({
      total: 9,
      correct: 3,
      wrong: 3,
      unsure: 2,
      failed: 1,
      product: 3,
      falseProduct: 1,
      missedProduct: 4,
      shelfAsProduct: 1,
      productAsShelf: 2,
    })
    expect(summarizeEndings(m, labels)).toMatchObject({
      total: 15,
      correct: 4,
      wrong: 8,
      falseProduct: 5,
      product: 3,
      missedProduct: 4,
    })
    expect(summarizeEndings(m, ['shelf'])).toMatchObject({
      total: 2,
      correct: 0,
      falseProduct: 1,
      missedProduct: 0,
    })
  })
  it('does not silently convert empty denominators into a zero or round away a nonzero interval limit', () => {
    expect(rate(0, 0)).toBe('—')
    expect(rate(0, 100)).toBe('0%')
    expect(rate(2, 3)).toBe('66.7%')
    expect(signed(null)).toBe('—')
    expect(signed(0)).toBe('0')
    expect(signed(-1)).toBe('−1')
    expect(signed(0.01)).toBe('+0.01')
  })
})
