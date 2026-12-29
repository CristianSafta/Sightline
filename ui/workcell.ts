import result from '../docs/workcell.json'

export const { clip, transfer, marker, head, overlay } = result
export const fps = clip.fps
export const last = transfer.checks.frames - 1
export const firstLook = transfer.moves[0].gaze + 4
export type Method = 'video' | 'image'

export function constrain(frame: number) {
  return Math.min(last, Math.max(0, Math.round(frame)))
}

export function frameAt(time: number) {
  return constrain(Math.floor(time * fps + 1e-5))
}

// Seek inside the frame. Browsers round explicit seeks to the media time base.
export function seekTo(frame: number) {
  return (constrain(frame) + 0.25) / fps
}

export function surface(value: number) {
  return value === 3 ? 'Tray' : value === 2 ? 'Plate' : value === 0 ? 'Table' : 'Unavailable'
}

export function interval(values: number[]) {
  return values.map((v) => Math.round((v * 1000) / fps)).join('–') + ' ms'
}

export function observe(frame: number, method: Method, gateIndex: number) {
  const current = constrain(frame)
  const run = transfer.runs.find(([a, b]) => current >= a && current < b)!
  const index = transfer.moves.findIndex(({ start, stop }) => current >= start && current < stop)
  const move = transfer.moves[index]
  const point = overlay[current][method === 'image' ? 0 : 1]
  const [x, y, w, h] = clip.crop
  const inside =
    point && point.length === 2 && point[0] >= x && point[0] < x + w && point[1] >= y && point[1] < y + h
  const gate = transfer.gates[gateIndex]
  const hand =
    point === null
      ? 'No reading'
      : !point.length
        ? 'Excluded'
        : !inside
          ? 'Outside crop'
          : point[0] > gate
            ? 'Plate side'
            : point[0] < gate
              ? 'Tray side'
              : 'On the line'
  const note =
    run[2] === -1
      ? 'Gaze reading withheld'
      : marker.over12.includes(current)
        ? 'Cursor and sample differ'
        : marker.absent.includes(current)
          ? 'Cursor unconfirmed'
          : ''
  return {
    index,
    move,
    gate,
    hand,
    note,
    gaze: surface(run[2]),
    point: inside && point ? [point[0] - x, point[1] - y] : null,
  }
}
