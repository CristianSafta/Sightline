import { useState } from 'react'
import { ArrowLeft, ArrowRight, Check, CheckCheck } from 'lucide-react'
import { Notice } from './kit'
import { LocalImage } from './clipMedia'
import { items, looks, reaches, type Visit } from './visitReport'
import type { Exact } from './visitReview'

const seconds = (t: number) => t.toFixed(2) + ' s'

export function Pictures({
  frames,
  active,
  select,
  seen = 0,
  start = 1,
}: {
  frames: { png: Blob; seconds: number }[]
  active: number
  select: (i: number) => void
  seen?: number
  start?: number
}) {
  return (
    <div className="vw-frames" data-size={frames.length}>
      {frames.map((f, i) => (
        <button
          key={i}
          aria-pressed={active === i}
          onClick={() => select(i)}
          aria-label={'View picture ' + (i + start) + ' at ' + seconds(f.seconds)}
        >
          <div>
            <LocalImage png={f.png} />
            {!!(seen & (1 << i)) && (
              <span>
                <Check size={12} />
              </span>
            )}
          </div>
          <b>{i + start}</b> <small>{seconds(f.seconds)}</small>
        </button>
      ))}
    </div>
  )
}

export function Decisions({
  value,
  change,
  handOnly = false,
}: {
  handOnly?: boolean
  value: Partial<Visit>
  change: (v: Partial<Visit>) => void
}) {
  const defs = [
    ['look', 'First apparent look', looks],
    ['reach', 'Later reach', reaches],
    ['item', 'Visible product state', items],
  ] as const
  return (
    <div className="vw-choice-list">
      {defs.slice(handOnly ? 1 : 0).map(([k, label, choices]) => (
        <fieldset key={k}>
          <legend>{label}</legend>
          <div>
            {Object.entries(choices).map(([code, text]) => (
              <button
                key={code}
                aria-pressed={value[k] === code}
                onClick={() => change({ ...value, [k]: code })}
              >
                {text}
              </button>
            ))}
          </div>
        </fieldset>
      ))}
    </div>
  )
}

export function ReviewPictures({
  frames,
  verify,
  back,
}: {
  frames: Exact[]
  verify: (isReady: boolean) => void
  back?: () => void
}) {
  const [i, choose] = useState(0)
  const [viewed, seen] = useState(0)
  const [ready, loaded] = useState(-1)
  const [missed, missing] = useState(false)
  const count = viewed.toString(2).replaceAll('0', '').length
  const next = frames.findIndex((_, j) => !(viewed & (1 << j)))
  const all = count === frames.length
  const start = frames.length === 4 ? 2 : 1
  return (
    <article className="sh-sheet vw-card">
      <div className="vw-preview">
        <LocalImage
          key={i}
          png={frames[i].png}
          alt={'Review image ' + (i + start)}
          onReady={() => {
            loaded(i)
            const mask = viewed | (1 << i)
            seen(mask)
            if (!missed && mask === (1 << frames.length) - 1) verify(true)
          }}
          onFailure={() => {
            missing(true)
            verify(false)
          }}
        />
      </div>
      <div className="sh-line vw-read">
        <span className="tiny">
          {count} of {frames.length} viewed · {seconds(frames[i].seconds)}
        </span>
        {all && !missed ? (
          <span className="vw-green">
            <CheckCheck />
            {start === 1 ? 'All five viewed' : 'All four viewed'}
          </span>
        ) : (
          <button className="text-btn" disabled={ready !== i || next < 0} onClick={() => choose(next)}>
            Next picture <ArrowRight />
          </button>
        )}
      </div>
      <Pictures frames={frames} active={i} select={choose} seen={viewed} start={start} />
      {missed && (
        <Notice tone="error">
          Unable to display a picture.{' '}
          {back ? 'Go back and reselect the frames.' : 'Cancel this recheck and try again.'}
        </Notice>
      )}
      {back && (
        <button className="text-btn" onClick={back}>
          <ArrowLeft /> Reselect pictures
        </button>
      )}
    </article>
  )
}
