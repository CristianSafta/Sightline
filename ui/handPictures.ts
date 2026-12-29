/** Keep a selected opening and ending, then put three hand pictures around
 * the shelf pause. Arrival and departure can be one and the same sample.
 * Callers supply measured times. The rule never infers contact or a lift. */
export type HandWindow = {
  first: number
  arrive: number
  leave: number
  last: number
}

export const handOffsetSeconds = 0.4

function nearest(seconds: readonly number[], time: number, from: number, through: number) {
  let chosen = from
  for (let i = from + 1; i <= through; i++) {
    // Treat sub-nanosecond differences as ties. Prefer the earlier view.
    if (Math.abs(seconds[i] - time) + 1e-9 < Math.abs(seconds[chosen] - time)) chosen = i
  }
  return chosen
}

export function handPictures(seconds: readonly number[], { first, arrive, leave, last }: HandWindow) {
  if (
    ![first, arrive, leave, last].every(Number.isSafeInteger) ||
    first < 0 ||
    last >= seconds.length ||
    first + 2 > arrive ||
    arrive > leave ||
    leave + 2 > last
  )
    throw Error('Keep two pictures on each side of the shelf pause.')
  for (let i = first; i <= last; i++) {
    if (!Number.isFinite(seconds[i]) || seconds[i] < 0 || (i > first && seconds[i] <= seconds[i - 1]))
      throw Error('Expected increasing sample times.')
  }
  const middle = nearest(seconds, (seconds[arrive] + seconds[leave]) / 2, arrive, leave)
  const before = nearest(seconds, seconds[arrive] - handOffsetSeconds, first + 1, arrive - 1)
  const after = nearest(seconds, seconds[leave] + handOffsetSeconds, leave + 1, last - 1)
  return [first, before, middle, after, last]
}
