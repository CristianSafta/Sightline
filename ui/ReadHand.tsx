import { useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Check } from 'lucide-react'
import { explain } from './api'
import { Notice } from './kit'
import { Decisions, ReviewPictures } from './ReviewPictures'
import { VisitPackets } from './VisitPackets'
import { ItemEvidence } from './ItemEvidence'
import { itemReady, needsSupport, type Support } from './itemSupport'
import { items, reaches, looks, replaceHand, type Visit, type VisitDraft } from './visitReport'
import { readHandReply, type VerifiedPart } from './visitReview'

type Hand = Pick<Visit, 'reach' | 'item'>
function description(v: Hand) {
  return reaches[v.reach] + ' · ' + items[v.item]
}

export function ReadHand({
  data,
  reading,
  close,
  replace,
}: {
  data: VisitDraft
  reading: VerifiedPart
  close: () => void
  replace: (next: VisitDraft) => void
}) {
  const { packet, prior, reader } = reading
  const [ready, verify] = useState(false)
  const [value, set] = useState<Partial<Hand>>({})
  const [support, select] = useState<Support>({})
  const [text, paste] = useState('')
  const [decision, commit] = useState<Hand>()
  const [error, fail] = useState('')
  const heading = useRef<HTMLHeadingElement>(null)
  const validated = ready && !!value.reach && !!value.item && itemReady(packet, value.item, support)
  const changed =
    decision && (decision.reach !== prior.answer.reach || decision.item !== prior.answer.item)
  useLayoutEffect(() => {
    heading.current?.focus({ preventScroll: !decision })
    if (!decision) document.querySelector('.vw-main')?.scrollIntoView({ block: 'start' })
  }, [decision])
  function update(next: Partial<Hand>) {
    if (decision) return
    set(next)
    select({})
    fail('')
  }
  function check() {
    if (!ready || decision) return
    update({})
    try {
      update(readHandReply(packet, text))
    } catch (e) {
      fail(explain(e))
    }
  }
  function compare() {
    if (!validated || decision || !value.reach || !value.item) return
    commit({ reach: value.reach, item: value.item })
  }
  function apply() {
    if (!validated || !changed || !decision) return
    try {
      replace(replaceHand(data, reading.key, prior, reader, decision))
    } catch (e) {
      fail(explain(e))
    }
  }
  return (
    <div className="sh-grid vw-final">
      <ReviewPictures frames={packet.images} verify={verify} />
      <aside className="sh-sheet vw-instructions">
        <div className="sh-kicker">Recheck · {reader === 'operator' ? 'Manual' : 'Import'}</div>
        <h2 ref={heading} tabIndex={-1}>
          {decision
            ? changed
              ? 'The hand readings differ'
              : 'The hand readings agree'
            : 'Hand and product only'}
        </h2>
        {decision ? (
          <>
            <div className="vw-recheck-pair">
              <div>
                <small>Counted</small>
                <b className="vw-hand-state">{description(prior.answer)}</b>
              </div>
              <ArrowRight />
              <div>
                <small>New reading</small>
                <b className="vw-hand-state">{description(decision)}</b>
              </div>
            </div>
            <p>
              The first look stays as counted ({looks[prior.answer.look].toLowerCase()}).{' '}
              {changed
                ? 'Replacing the later reach and item state keeps the same number of visits.'
                : 'The draft needs no change.'}
            </p>
          </>
        ) : (
          <>
            <p>
              Judge the reach and item state from pictures 2–5. The opening and the counted answers stay
              hidden until you compare.
            </p>
            {reader === 'operator' ? (
              <>
                <Decisions handOnly value={value} change={update} />
                <small>
                  Choose Unclear if a hand or another product blocks the view. You may remember the clip
                  from your first review.
                </small>
              </>
            ) : (
              <>
                <p>
                  Use a fresh reader. The Hand ZIP contains these four pictures and a new check code. It
                  cannot verify who answered.
                </p>
                <VisitPackets packets={[packet]} ready={ready} fail={fail} />
                <label className="vw-answer-field">
                  New hand reply
                  <textarea
                    autoComplete="off"
                    spellCheck={false}
                    rows={2}
                    disabled={!ready}
                    placeholder="Paste the new JSON reply"
                    value={text}
                    onChange={(e) => {
                      paste(e.target.value)
                      update({})
                    }}
                  />
                </label>
                <button className="btn small-btn" disabled={!ready || !text.trim()} onClick={check}>
                  Check hand reply
                </button>
                {value.reach && value.item && (
                  <p className="se-note">{description({ reach: value.reach, item: value.item })}</p>
                )}
              </>
            )}
            {!ready && <small>Open all four pictures to continue.</small>}
            {ready && needsSupport(value.item) && (
              <ItemEvidence
                hand={packet}
                item={value.item}
                value={support}
                change={select}
                reader={reader}
              />
            )}
          </>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        {!decision && (
          <button className="btn primary" disabled={!validated} onClick={compare}>
            Compare with counted hand <ArrowRight />
          </button>
        )}
        {changed && (
          <button
            className="btn primary"
            disabled={!validated}
            onClick={(e) => e.detail <= 1 && apply()}
          >
            Replace hand reading <Check />
          </button>
        )}
        <button className="text-btn" onClick={close}>
          <ArrowLeft />
          {decision ? (changed ? 'Keep counted hand' : 'Back to counts') : 'Cancel recheck'}
        </button>
      </aside>
    </div>
  )
}
