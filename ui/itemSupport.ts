import type { Visit } from './visitReport'
import type { Exact, ReviewGuide } from './visitReview'

// Bind a selection to the displayed pictures. Never copy it into a visit receipt
// or the aggregate report. A hand packet holds visit pictures 2 through 5.
export type Support = Readonly<{ out?: Exact; back?: Exact }>

export function needsSupport(item: Visit['item'] | undefined) {
  return item === 'R' || item === 'H'
}

function later(hand: ReviewGuide, out: Exact, back: Exact) {
  return (
    hand.images.indexOf(back) > hand.images.indexOf(out) &&
    Number.isFinite(back.seconds) &&
    back.seconds > out.seconds &&
    !!back.digest &&
    out.digest !== back.digest
  )
}

export function supportsOut(hand: ReviewGuide, item: Visit['item'], frame: Exact) {
  return (
    needsSupport(item) &&
    hand.part === 'hand' &&
    hand.images.length === 4 &&
    hand.images.includes(frame) &&
    Number.isFinite(frame.seconds) &&
    frame.seconds >= 0 &&
    !!frame.digest &&
    (item === 'H' || hand.images.some((after) => later(hand, frame, after)))
  )
}

export function supportsBack(hand: ReviewGuide, out: Exact | undefined, frame: Exact) {
  return !!out && supportsOut(hand, 'R', out) && later(hand, out, frame)
}

export function itemReady(hand: ReviewGuide, item: Visit['item'] | undefined, { out, back }: Support) {
  if (item === 'S' || item === 'U') return true
  if (!item || !out || !supportsOut(hand, item, out)) return false
  return item === 'H' || (!!back && supportsBack(hand, out, back))
}
