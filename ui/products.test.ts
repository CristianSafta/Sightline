import { describe, expect, it } from 'vitest'
import {
  decisionText,
  labelFor,
  localMethods,
  modes,
  parseProducts,
  phoneCase,
  phoneCount,
  phoneNames,
  phoneTotals,
  productFrame,
  productsUrl,
  rankedCases,
  shelfCount,
  shelfNames,
  shelfReport,
  stepProduct,
  totalsFor,
} from './products'

describe('product evidence', () => {
  it('resolves all target and reference files in frozen A then B order', () => {
    const { study, media } = shelfReport
    const seen = new Set<number>()
    for (let n = 1; n <= shelfCount; n++) {
      const a = productFrame(n, 'centre')
      const b = productFrame(n, 'shift')
      expect(a.target).toEqual(b.target)
      expect(media[a.index].source).toBe(a.target.image)
      expect(b.left - a.left).toBe(a.target.dx)
      expect(Math.abs(b.dx)).toBe(Math.round(a.width / 3))
      expect(a.left + 0.5 * a.width).toBeGreaterThan(b.left)
      expect(a.left + 0.5 * a.width).toBeLessThan(b.left + b.width)
      expect(b.left).toBeGreaterThan(0)
      expect(b.left + b.width).toBeLessThan(b.frameWidth)
      const targets = [a.index, ...a.refs.flatMap((r) => r.examples.map((e) => e.index))]
      expect(new Set(targets).size).toBe(5)
      for (const file of targets) seen.add(file)
      for (const q of study.order.requests.filter((q) => q.index === a.index)) {
        const actual = targets.map(
          (i, k) => study.order.photos[i][k === 0 && q.arm === 'shift' ? 'shift' : 'centre'],
        )
        expect(actual).toEqual(q.pictures)
      }
      expect(a.key === 'Neither').toBe(!study.rows[a.index].listed)
      for (const ref of b.refs) expect(ref.name).toBeTruthy()
      expect(shelfNames[b.target.label]).toBeTruthy()
    }
    expect(seen.size).toBe(72)
  })
  it('keeps the final decision separate from the best guess', () => {
    const wrong = productFrame(38, 'shift')
    expect(wrong.key).toBe('Neither')
    expect(wrong.answers.astra.rank).toBe(99)
    expect(decisionText(wrong.answers.astra, shelfNames)).toBe('Raspberry')
    expect(decisionText(wrong.answers.colour, shelfNames)).toBe('Deferred')
    expect(decisionText(productFrame(42, 'shift').answers.astra, shelfNames)).toBe('Neither')
    expect(decisionText(productFrame(25, 'centre').answers.astra, shelfNames)).toBe('Unclear')
    expect(productFrame(25, 'shift').answers.astra.grade).toBe('false')
  })
  it('recomputes the shortlists from the exact shifted and centred replies', () => {
    for (const m of ['astra', ...localMethods] as const)
      for (const arm of modes) {
        const queued = rankedCases(m, arm)
        expect(new Set(queued.map((r) => r.n)).size).toBe(12)
        const t = totalsFor(m, arm)
        expect(queued.filter((r) => r.hit)).toHaveLength(t.budget.hit)
        expect(queued.filter((r) => r.reason === 'wrong')).toHaveLength(t.budget.wrong)
        expect(queued.filter((r) => r.reason === 'false')).toHaveLength(t.budget.false)
        expect(queued.map((r) => r.name.split(' ')[0])).toEqual(
          ['Bakoma', 'Hortex', 'Piątnica', 'Tymbark'].flatMap((g) => [g, g, g]),
        )
        const reads = Array.from({ length: shelfCount }, (_, i) => productFrame(i + 1, arm).answers[m])
        expect(reads.filter((a) => a.grade === 'hit')).toHaveLength(t.listed.hit)
        expect(reads.filter((a) => a.grade === 'false')).toHaveLength(t.missing.false)
      }
  })
  it('separates all numerical phone rows and source links from shelf photos', () => {
    expect(phoneCount).toBe(96)
    expect(phoneCase(88).name).toBe('Organic milk, 1.5%')
    expect(phoneCase(88).link).toMatch(/Medium-Fat-Milk_019.jpg$/)
    expect(phoneCase(61).link).toMatch(/Mandarin-Morning_017.jpg$/)
    expect(phoneCase(61).answers.astra.flag).toBe('unclear')
    expect(phoneTotals.ocr.budget.correct).toBe(20)
    const records = Array.from({ length: phoneCount }, (_, i) => phoneCase(i + 1))
    expect(records.filter((r) => r.link)).toHaveLength(2)
    for (const row of records) {
      expect(row.family).toBeTruthy()
      expect(row.name).toBeTruthy()
      for (const o of row.options) expect(phoneNames[o]).toBeTruthy()
      expect(labelFor(row.options, row.target) === 'Neither').toBe(row.omitted === row.target)
    }
  })
  it('round trips valid deep links, ignores bad offsets and wraps by study', () => {
    const read = (s: string) => parseProducts(new URLSearchParams(s))
    expect(read('n=-1&window=z&reader=xxx')).toEqual({
      n: 38,
      mode: 'shift',
      local: 'colour',
      set: 'shelf',
    })
    expect(read('n=49').n).toBe(38)
    expect(read('set=phone&n=97').n).toBe(88)
    const p = read('set=phone&n=96&window=centre&reader=siglip2')
    expect(read(productsUrl(p))).toEqual(p)
    expect(stepProduct(p, 1)).toBe(1)
    expect(stepProduct(read('n=1'), -1)).toBe(48)
  })
})
