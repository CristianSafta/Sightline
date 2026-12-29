import { describe, it, expect } from 'vitest'
import { VisitSelection } from './visitSelection'
import { visitTimes } from './trackVideo'
import { validPicks, readVisitReplies, type VisitGuide, type ReviewGuide } from './visitReview'
import { fitWindow } from './VisitWindow'
import { practiceReplies } from './visitArchive'
import archive from '../docs/visit-replies.json'

describe('five-picture timing', () => {
  it('anchors the grid at the first presentation and preserves both exact endpoints', () => {
    const times = visitTimes(0, 6.958333)
    expect(times).toHaveLength(84)
    expect(times.at(-1)).toBe(6.958333)
    for (let i = 0; i < 83; i++) expect(times[i]).toBeCloseTo(i / 12)
    for (const fps of [12, 15, 23.976, 24, 25, 29.97, 30, 60]) {
      for (const duration of [0.6, 1, 6.5, 7, 12, 20]) {
        const last = (Math.floor(fps * duration) - 1) / fps
        const grid = visitTimes(0.0001, last)
        expect(grid[0]).toBe(0.0001)
        expect(grid.at(-1)).toBe(last)
        expect(grid.at(-1)! - grid.at(-2)!).toBeGreaterThanOrEqual(1 / 24 - 1e-6)
        expect(grid.at(-1)! - grid.at(-2)!).toBeLessThanOrEqual(0.125 + 1e-6)
      }
    }
    expect(() => visitTimes(0, Infinity)).toThrow()
    expect(() => visitTimes(0, 20.1)).toThrow()
  })
  it('moves the three intermediate samples inside the adjusted cut', () => {
    expect(fitWindow(9, 17, 90)).toEqual([9, 11, 13, 15, 17])
    expect(fitWindow(12, 16, 90)).toEqual([12, 13, 14, 15, 16])
    for (let n = 5; n <= 241; n++) {
      const picks = fitWindow(0, n - 1, n)
      expect(validPicks(picks, n)).toBe(true)
      expect(picks.at(-1)).toBe(n - 1)
    }
    for (const [first, last] of [
      [-1, 4],
      [6, 8],
      [1, 10],
      [0, 5.5],
    ])
      expect(() => fitWindow(first, last, 10)).toThrow()
  })
  function sample(extension: number, light = 0) {
    const width = 96,
      height = 64
    const data = new Uint8ClampedArray(width * height * 4)
    for (let i = 0; i < data.length; i += 4) {
      const y = Math.floor(i / 4 / width),
        x = (i / 4) % width
      const v = (y >= 20 && y < 28 && x >= 10 && x < extension + 10 ? 175 : 70) + light
      data[i] = v
      data[i + 1] = v
      data[i + 2] = v
      data[i + 3] = 255
    }
    return { width, height, data }
  }
  it('keeps distinct pauses under a change in exposure and ignores buffer reuse', () => {
    for (const pre of [4, 27]) {
      const series = [
        ...Array(pre).fill(0),
        4,
        8,
        12,
        16,
        20,
        24,
        28,
        32,
        ...Array(12).fill(36),
        32,
        28,
        24,
        20,
        ...Array(13).fill(16),
        12,
        8,
        4,
        ...Array(20).fill(0),
      ]
      const picker = new VisitSelection()
      series.forEach((v, i) => {
        const frame = sample(v, (i % 4) * 4)
        picker.observe(frame, i / 12)
        frame.data.fill(0)
      })
      const first = picker.finish()
      const { indices, warning } = first.proposal
      expect(picker.finish()).toEqual(first)
      expect(warning).toBeNull()
      expect(validPicks(indices, series.length)).toBe(true)
      const values = indices.map((i) => series[i])
      expect(values[0]).toBe(0)
      expect(values.at(-1)).toBe(0)
      expect(values.slice(2, 4)).toEqual([36, 16])
      expect(() => picker.observe(sample(8), 10)).toThrow()
    }
  })
  it('returns shared fallback warnings and enforces the bounded sample budget', () => {
    const p = new VisitSelection()
    const still = sample(9)
    for (let i = 0; i < 241; i++) p.observe(still, i / 12)
    expect(() => p.observe(still, 21)).toThrow()
    const { motion, proposal } = p.finish()
    expect(proposal.warning).toBe('low-motion')
    expect(proposal).toEqual(motion)
    expect(proposal.indices).toEqual([0, 60, 120, 180, 240])
  })
})

describe('recorded answers', () => {
  const tasks: Record<string, { images: string[]; prompt: string }> = archive.manifest.tasks
  function materialize(part: 'look' | 'hand', check: string, frames: number[]): ReviewGuide {
    const t = tasks[check]
    return {
      part,
      check,
      prompt: t.prompt.slice(0, -1),
      images: t.images.map((digest, i) => ({
        png: new Blob(),
        digest,
        seconds: Math.round((frames[i] * 1e6) / 24) / 1e6,
      })),
    }
  }
  function packet({ keys, frames }: { keys: string[]; frames: number[] }): VisitGuide {
    return {
      look: materialize('look', keys[0], frames.slice(0, 1)),
      hand: materialize('hand', keys[1], frames.slice(1)),
    }
  }
  it('replays all first answers through the browser parser on both clocks', () => {
    for (const [id, views] of Object.entries(archive.manifest.index)) {
      for (const key of ['poses', 'even'] as const) {
        const guide = packet(views[key])
        const saved = practiceReplies(guide)!
        expect(saved).not.toBeNull()
        const value = readVisitReplies(guide, saved.look, saved.hand)
        expect(value.look + value.reach + value.item).toBe(archive.rows.find((r) => r.id === id)![key])
      }
    }
  })
  it('withholds if any digest, time, prompt or code differs', () => {
    const sample = () => packet(archive.manifest.index['B-gripA'].even)
    const run = sample()
    run.hand.images[2].seconds += 0.01
    expect(practiceReplies(run)).toBeNull()
    const changed = sample()
    changed.look.images[0].digest = '0'.repeat(64)
    expect(practiceReplies(changed)).toBeNull()
    expect(practiceReplies({ ...sample(), hand: { ...sample().hand, prompt: 'different' } })).toBeNull()
    expect(practiceReplies({ ...sample(), look: { ...sample().look, check: 'missing' } })).toBeNull()
  })
})
