import { expect, it } from 'vitest'
import { firstLook, transfer, frameAt, seekTo, observe, interval, last } from './workcell'

it('every explicit seek is inside the labelled frame', () => {
  for (let i = 0; i <= last; i++) expect(frameAt(seekTo(i))).toBe(i)
  expect(frameAt(-1)).toBe(0)
  expect(frameAt(45)).toBe(516)
  expect(interval([10, 11])).toBe('333–367 ms')
})

it('keeps excluded, unseen and off-screen hand positions distinct', () => {
  expect(observe(firstLook, 'video', 0)).toMatchObject({
    gaze: 'Plate',
    hand: 'Tray side',
    point: [expect.closeTo(65.8), 22],
  })
  expect(observe(firstLook, 'image', 0)).toMatchObject({
    gaze: 'Plate',
    hand: 'No reading',
    point: null,
  })
  expect(observe(409, 'image', 0)).toMatchObject({ gaze: 'Tray', hand: 'Outside crop', point: null })
  expect(observe(81, 'image', 0)).toMatchObject({ gaze: 'Plate', hand: 'Excluded', point: null })
})

it('distinguishes a bad measurement from marker disagreement', () => {
  expect(observe(321, 'video', 0)).toMatchObject({ gaze: 'Unavailable', note: 'Gaze reading withheld' })
  expect(observe(515, 'video', 0).note).toBe('Cursor unconfirmed')
  expect(observe(81, 'video', 0).note).toBe('Cursor and sample differ')
  expect(observe(last, 'video', 0).index).toBe(-1)
})

it('keeps the right endpoint and gate in both directions', () => {
  for (const [i, move] of transfer.moves.entries()) {
    for (const [n, gate] of move.hands.video.entries()) {
      const [a, b] = gate.bracket
      const before = observe(a, 'video', n)
      const after = observe(b, 'video', n)
      expect(before.index).toBe(i)
      expect(before.hand).toBe(i >= 2 ? 'Plate side' : 'Tray side')
      expect(after.hand).toBe(i >= 2 ? 'Tray side' : 'Plate side')
    }
  }
})
