import { useState } from 'react'
import { Maximize2 } from 'lucide-react'
import { LocalImage } from './clipMedia'
import { itemReady, supportsBack, supportsOut, type Support } from './itemSupport'
import type { Rater } from './visitReport'
import type { ReviewGuide } from './visitReview'
import { VisitDetail } from './VisitDetail'
import './itemEvidence.css'

type Props = {
  hand: ReviewGuide
  item: 'H' | 'R'
  reader: Rater
  value: Support
  change: (next: Support) => void
}

export function ItemEvidence({ hand, item, reader, value, change }: Props) {
  const [detail, show] = useState<number>()
  const complete = itemReady(hand, item, value)
  const choice = (role: 'out' | 'back') => {
    const out = role === 'out'
    const label = out ? 'Out' : 'Back'
    return (
      <div className="ie-grid" role="group" aria-label={label + ' picture'}>
        {hand.images.map((frame, i) => {
          const active = value[role] === frame
          const ok = out ? supportsOut(hand, item, frame) : supportsBack(hand, value.out, frame)
          return (
            <button
              key={i}
              type="button"
              aria-pressed={active}
              aria-label={label + ' in picture ' + (i + 2)}
              disabled={!ok}
              onClick={() =>
                change(
                  out
                    ? { out: active ? undefined : frame }
                    : { ...value, back: active ? undefined : frame },
                )
              }
            >
              {label} {i + 2}
            </button>
          )
        })}
      </div>
    )
  }
  return (
    <section className="ie-box" aria-label="Support for the item state">
      <h3>Which pictures show it?</h3>
      <small>
        Choose a view of the item away from its spot.
        {item === 'R' && ' Then find it back in place in a later picture.'}
      </small>
      <div className="ie-grid ie-photos">
        {hand.images.map((frame, i) => (
          <button
            key={i}
            type="button"
            aria-label={'Enlarge picture ' + (i + 2)}
            aria-haspopup="dialog"
            onClick={() => show(i)}
          >
            <LocalImage png={frame.png} />
            <Maximize2 />
          </button>
        ))}
      </div>
      {choice('out')}
      {item === 'R' && choice('back')}
      <small role="status">
        {complete
          ? 'You chose these pictures. Only counts go in the report.'
          : reader === 'import'
            ? 'If the pictures fall short, get a revised hand reply or skip this clip.'
            : 'If the view is blocked, choose Unclear for the item.'}
      </small>
      {detail !== undefined && (
        <VisitDetail index={detail + 2} png={hand.images[detail].png} close={() => show(undefined)} />
      )}
    </section>
  )
}
