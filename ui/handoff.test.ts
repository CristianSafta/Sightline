import { strFromU8, unzipSync } from 'fflate'
import { describe, expect, it, vi } from 'vitest'
import type { Layout } from './api'
import { GuideArchive, guideCheck, matchReplies, PER_ZIP, readReplyFiles } from './handoff'

const png =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
const first = '67ab10ce02b428fa'
const second = '01d53fa6b288adc7'
const third = '7df869033c62cdee'
const guide = (check: string) => ({
  guide: png,
  prompt: 'One photo.\nSet "check" to "' + check + '". Set "choice" to exactly one of the following.',
})
const shelf: Layout = {
  rows: 2,
  cols: 3,
  corners: [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ],
  head: [0.1, 0.1, 0.2, 0.3],
  names: { A1: 'Private product' },
}
const queue = new Map([
  [first, 0],
  [second, 99],
  [third, 27],
])
const reply = (check: string, choice = 'off') => JSON.stringify({ check, choice })
const one = reply(first, 'A1.head')
const two = reply(second, 'B3.eyes')
const pretty = JSON.stringify({ choice: 'B3.eyes', check: second }, null, 2)

describe('guide ZIP', () => {
  it('requires exactly one line-start check in the fixed prompt format', () => {
    const { prompt } = guide(first)
    expect(guideCheck(prompt.replace('\n', '\r\n'))).toBe(first)
    for (const bad of [
      '',
      prompt.replace('\n', ' '),
      prompt.replace('\n', '\n '),
      prompt.replace('".', '"!'),
      guide(first.toUpperCase()).prompt,
      guide(first + '1').prompt,
      guide(first.slice(1)).prompt,
      prompt + '\n' + prompt,
      prompt + '\n' + guide(second).prompt,
      prompt + '\nSet "check" to "bad".',
    ])
      expect(() => guideCheck(bad)).toThrow(/unique check/)
  })

  it('writes only numbered, uncompressed pairs and a fixed reader note', async () => {
    const archive = new GuideArchive()
    const marked = { ...guide(first), sampleAnswer: one, name: '../../private.jpg', id: 'private-id' }
    archive.add(0, first, marked)
    archive.add(99, second, guide(second))
    const blob = archive.finish()
    expect(blob.type).toBe('application/zip')
    const bytes = new Uint8Array(await blob.arrayBuffer())
    const files = unzipSync(bytes, {
      filter: (file) => {
        expect(file.mtime).toEqual(new Date(2000, 0, 1))
        expect(file.compression).toBe(0)
        return true
      },
    })
    expect(Object.keys(files).sort()).toEqual([
      'README.txt',
      'p001/guide.png',
      'p001/task.txt',
      'p100/guide.png',
      'p100/task.txt',
    ])
    for (const [folder, check] of [
      ['p001', first],
      ['p100', second],
    ]) {
      expect(strFromU8(files[folder + '/guide.png'], true)).toBe(atob(png))
      expect(strFromU8(files[folder + '/task.txt'])).toBe(guide(check).prompt)
    }
    const notes = strFromU8(files['README.txt'])
    for (const phrase of [
      'permission',
      'p001.json',
      'answers.jsonl',
      'original open',
      'text in the image',
    ])
      expect(notes).toContain(phrase)
    for (const secret of [one, marked.id, marked.name])
      expect(strFromU8(bytes, true)).not.toContain(secret)
    expect(() => archive.finish()).toThrow()
    expect(() => archive.add(27, third, guide(third))).toThrow()
  })

  it('rejects invalid pairs before writing either file or consuming a slot', async () => {
    const archive = new GuideArchive()
    expect(() => archive.finish()).toThrow()
    for (const index of [-1, 100, 1.5, NaN, Infinity])
      expect(() => archive.add(index, first, guide(first))).toThrow()
    expect(() => archive.add(0, first, guide(second))).toThrow()
    expect(() => archive.add(0, first, guide('bad'))).toThrow()
    expect(() =>
      archive.add(0, first, { guide: png, prompt: guide(first).prompt.padEnd(4097) }),
    ).toThrow()
    const raw = atob(png)
    for (const bytes of [
      '',
      '!',
      btoa('plain text'),
      btoa(raw.replace('IDAT', 'iTXt')),
      btoa(raw.slice(0, -12) + raw.slice(8, 33) + raw.slice(-12)),
      btoa(raw.slice(0, -12) + '\x00\x00\x00\x07tEXtprivate\x00\x00\x00\x00' + raw.slice(-12)),
      btoa(raw + 'private'),
      png.slice(0, -8),
      png + 'AAAA',
      'a'.repeat(12_000_000),
    ])
      expect(() => archive.add(0, first, { ...guide(first), guide: bytes })).toThrow(/PNG/)
    archive.add(0, first, guide(first))
    expect(() => archive.add(0, second, guide(second))).toThrow()
    expect(() => archive.add(99, first, guide(first))).toThrow()
    const files = unzipSync(new Uint8Array(await archive.finish().arrayBuffer()))
    expect(Object.keys(files)).toHaveLength(3)
  })

  it('limits each part to twenty guides while preserving survey positions', async () => {
    expect(PER_ZIP).toBe(20)
    const archive = new GuideArchive()
    for (let i = 80; i < 100; i++) {
      const check = String(i).padStart(16, '0')
      archive.add(i, check, guide(check))
    }
    expect(() => archive.add(0, first, guide(first))).toThrow(/20/)
    const files = unzipSync(new Uint8Array(await archive.finish().arrayBuffer()))
    expect(Object.keys(files)).toHaveLength(41)
    expect(files['p081/guide.png']).toBeDefined()
    expect(files['p100/task.txt']).toBeDefined()
  })
})

describe('queued photo replies', () => {
  const match = (text: string) => matchReplies(text, queue, shelf)

  it('matches partial, reordered replies by check and retains their source text', () => {
    const escaped = '{"choice":"\\u00411.head","\\u0063heck":"' + first + '"}'
    expect(match(two + '\r\n' + escaped + '\r\n')).toEqual([
      { index: 99, answer: two, choice: 'B3.eyes' },
      { index: 0, answer: escaped, choice: 'A1.head' },
    ])
    expect(match(pretty)).toEqual([{ index: 99, answer: pretty, choice: 'B3.eyes' }])
    expect(queue.size).toBe(3)
  })

  it('accepts only the current grid and the exact non-zone choices', () => {
    for (const choice of [
      'A1.eyes',
      'B2.head',
      'off',
      'unknown.lost',
      'unknown.blocked',
      'unknown.unclear',
    ])
      expect(match(reply(first, choice))[0].choice).toBe(choice)
    for (const choice of [
      'B3',
      'B4.head',
      'C1.eyes',
      'a1.eyes',
      'A1.eye',
      'off ',
      'unknown',
      'toString',
      'constructor',
      '__proto__',
    ])
      expect(() => match(reply(first, choice))).toThrow()
    expect(() => matchReplies(two, queue, { ...shelf, cols: 1 })).toThrow()
    expect(() => matchReplies(one, queue, { ...shelf, rows: 5 })).toThrow()
    expect(matchReplies(reply(first, 'D4.head'), queue, { ...shelf, rows: 4, cols: 4 })).toHaveLength(1)
  })

  it('rejects every submission containing a bad reply without changing the queue', () => {
    const before = [...queue]
    for (const bad of [
      '',
      ' ',
      'null',
      '42',
      '[]',
      '{}',
      one + one,
      '[' + two + ']',
      'Answer ' + two,
      '~~~\n' + two + '\n~~~',
      one + '\n' + pretty,
      one + '\n\n' + two,
      one + '\n' + one,
      one + '\n' + reply(first),
      one + '\n' + reply('ffffffffffffffff'),
      one + '\n' + two.padEnd(2049),
      one.padStart(2049),
      '{"check":"' + first + '","\\u0063heck":"' + second + '","choice":"off"}',
      '{"check":"' + first + '","choice":false,"choi\\u0063e":"off"}',
      one.replace('}', ',"__proto__":null}'),
      one.replace('}', ',"extra":false}'),
      JSON.stringify({ check: first, choice: [] }),
      JSON.stringify({ check: second }),
    ])
      expect(() => match(bad)).toThrow()
    expect(() => matchReplies(one, new Map([[first, 100]]), shelf)).toThrow()
    expect(() =>
      matchReplies(
        one + '\n' + two,
        new Map([
          [first, 1],
          [second, 1],
        ]),
        shelf,
      ),
    ).toThrow()
    expect([...queue]).toEqual(before)
  })

  it('enforces line, character and byte limits before matching', () => {
    const full = new Map(
      Array.from({ length: 100 }, (_, i) => [String(i).padStart(16, '0'), i] as const),
    )
    const lines = [...full.keys()].map((check) => reply(check).padEnd(2048)).join('\n')
    expect(matchReplies(lines, full, shelf)).toHaveLength(100)
    expect(() => matchReplies(lines + '\n' + one, full, shelf)).toThrow(/100/)
    expect(() => match('€'.repeat(90000))).toThrow(/256 KiB/)
  })

  it('points to the bad reply without exposing supplied text', () => {
    for (const bad of ['private', reply(third, 'private'), reply('ffffffffffffffff'), one])
      expect(() => match(one + '\n' + two + '\n' + bad)).toThrow(/^Reply 3 (?!.*private)/)
  })
})

describe('reply files', () => {
  const file = (text: string, name = 'private.json') => new File([text], name)

  it('combines formatted files or a single JSONL and leaves matching to the current queue', async () => {
    const lines = await readReplyFiles([file('\ufeff' + pretty + '\n'), file(one, 'other.JSON')])
    expect(lines.split('\n').map((line) => JSON.parse(line))).toEqual([JSON.parse(two), JSON.parse(one)])
    expect(matchReplies(lines, queue, shelf).map((r) => r.index)).toEqual([99, 0])
    expect(await readReplyFiles([file(one + '\r\n' + two + '\r\n', 'all.JSONL')])).toBe(one + '\n' + two)
  })

  it('rejects invalid sets or bytes without including reply text or paths in errors', async () => {
    const list = file(one + '\n' + two, 'private.jsonl')
    const unreadable = file(one)
    vi.spyOn(unreadable, 'arrayBuffer').mockRejectedValue(new Error('private path'))
    for (const files of [
      [],
      [file('')],
      [file(one, 'private.js')],
      [list, file(one)],
      [list, list],
      [file(one + '\n' + two)],
      [file(one), file(reply(first))],
      [file('private text')],
      [file(one.padEnd(2049))],
      [file(pretty.replace('{', '{\n"choice":"off",'))],
      [new File([new Uint8Array([255])], 'private.json')],
      [unreadable],
      Array<File>(101).fill(file(one)),
    ])
      await expect(readReplyFiles(files)).rejects.toThrow(/^(?!.*private).+$/)
  })

  it('checks the total file size before reading any file', async () => {
    const small = file(one)
    const read = vi.spyOn(small, 'arrayBuffer')
    await expect(readReplyFiles([small, file(' '.repeat(256 * 1024))])).rejects.toThrow(/256 KiB/)
    expect(read).not.toHaveBeenCalled()
  })

  it('reads up to a hundred independent files in selection order', async () => {
    const lines = Array.from({ length: 100 }, (_, i) => reply(String(i).padStart(16, '0')))
    expect(await readReplyFiles(lines.map((line) => file(line)))).toBe(lines.join('\n'))
  })
})
