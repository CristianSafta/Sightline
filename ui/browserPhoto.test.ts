import { describe, expect, it } from 'vitest'
import { browserCheck, exampleAnswer, parseBrowserAnswer, rowPreset } from './browserPhoto'
import type { Layout } from './api'

const shelf: Layout = {
  rows: 2,
  cols: 3,
  names: { A1: 'Staged product' },
  head: [0.1, 0.2, 0.26, 0.4],
  corners: [
    [0.36, 0.13],
    [0.91, 0.08],
    [0.92, 0.86],
    [0.37, 0.84],
  ],
}
const pic = { width: 1280, height: 720, image: '', digest: 'one' }
const check = '42afac8801320fbc'
const vocab = {
  'A1.head': 'A1 suggestion',
  'A1.eyes': 'A1 with eyes',
  off: 'Elsewhere',
  'unknown.lost': 'Lost',
}
const parse = (json: string) => parseBrowserAnswer(json, check, vocab)

describe('practice answer', () => {
  const sample = {
    layout: shelf,
    choice: 'A1.head',
    file: new File(['synthetic'], 'sample.jpg'),
    ms: 250,
    reference: 'A3',
    video: 'A3',
  }
  const prompt = 'Instructions.\nSet "check" to "' + check + '". Set "choice" to one allowed value.'
  it('uses only the matching saved grid when replaying the second answer', () => {
    const grids = { ...sample, rowChoice: 'B1.eyes' }
    const row = rowPreset(grids)
    expect(JSON.parse(exampleAnswer(prompt, row, grids)!)).toEqual({ check, choice: 'B1.eyes' })
    expect(JSON.parse(exampleAnswer(prompt, shelf, grids)!)).toEqual({ check, choice: 'A1.head' })
    expect(exampleAnswer(prompt, row, sample)).toBeUndefined()
    expect(exampleAnswer(prompt, { ...row, head: [0.2, 0.25, 0.41, 0.54] }, grids)).toBeUndefined()
    expect(exampleAnswer(prompt, { ...row, rows: 1 }, grids)).toBeUndefined()
  })
  it('pairs the saved choice with the current check only for matching marks', () => {
    expect(exampleAnswer(prompt, { ...shelf, names: {} }, sample)).toBe(
      JSON.stringify({ check, choice: 'A1.head' }),
    )
    const edits: Layout[] = [
      { ...shelf, rows: 1 },
      { ...shelf, cols: 2 },
      { ...shelf, head: [0.1, 0.201, 0.26, 0.4] },
      { ...shelf, corners: [[0.361, 0.13], ...shelf.corners.slice(1)] },
    ]
    for (const layout of edits) expect(exampleAnswer(prompt, layout, sample)).toBeUndefined()
    for (const invalid of ['', prompt.replace(check, 'different'), prompt + '\n' + prompt])
      expect(() => exampleAnswer(invalid, shelf, sample)).toThrow(/unique check/)
  })
})

describe('offline photo binding', () => {
  it('depends on image, dimensions, shelf shape, grid, head and prompt version', async () => {
    const first = await browserCheck(pic, shelf, 'v1')
    expect(first).toMatch(/^[a-f0-9]{16}$/)
    expect(await browserCheck(pic, { ...shelf, names: {} }, 'v1')).toBe(first)
    for (const edited of [{ digest: 'two' }, { width: 1279 }, { height: 712 }]) {
      expect(await browserCheck({ ...pic, ...edited }, shelf, 'v1')).not.toBe(first)
    }
    const layouts: Layout[] = [
      { ...shelf, cols: 2 },
      { ...shelf, rows: 1 },
      { ...shelf, head: [0.1, 0.2, 0.26, 0.41] },
      { ...shelf, corners: [[0.34, 0.1], ...shelf.corners.slice(1)] },
    ]
    for (const layout of layouts) expect(await browserCheck(pic, layout, 'v1')).not.toBe(first)
    expect(await browserCheck(pic, shelf, 'v2')).not.toBe(first)
  })
  it('uses exact choices and accepts both key orders and equivalent JSON escapes', () => {
    for (const [choice, reason] of Object.entries(vocab)) {
      const result = { zone: choice.split('.')[0], reason }
      expect(parse(JSON.stringify({ check, choice }))).toEqual(result)
      expect(parse('  ' + JSON.stringify({ choice, check }, null, 2) + '\n')).toEqual(result)
    }
    expect(parse('{"\\u0063heck":"' + check + '","choice":"\\u00411.eyes"}').zone).toBe('A1')
  })
  it('rejects extra fields, repeated keys, wrong answers and inherited property names', () => {
    const ok = JSON.stringify({ check, choice: 'off' })
    for (const bad of [
      '',
      'null',
      '[]',
      '0',
      '"string"',
      ok + ok,
      'Here is the answer ' + ok,
      ok + ' '.repeat(2048),
      '{"check":"' + check + '","check":"' + check + '","choice":"off"}',
      '{"check":false,"\\u0063heck":"' + check + '","choice":"off"}',
      '{"check":"' + check + '","choice":{},"choi\\u0063e":"off"}',
      '{"check":"' + check + '","choice":"off","__proto__":null}',
      '[{"check":"' + check + '","choice":"off"}]',
      JSON.stringify({ check }),
      JSON.stringify({ check, choice: 'off', extra: 0 }),
      JSON.stringify({ check: 'wrong', choice: 'off' }),
      JSON.stringify({ check: 9, choice: 'off' }),
      ...[
        'A1',
        'A1.head.eyes',
        'B2.eyes',
        'off ',
        'unknown',
        'constructor',
        '__proto__',
        'toString',
        [],
        null,
        {},
      ].map((choice) => JSON.stringify({ check, choice })),
    ])
      expect(() => parse(bad)).toThrowError()
  })
})
