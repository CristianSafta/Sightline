import { useState } from 'react'
import { ArrowRight, ChevronLeft, ChevronRight, Hand, Undo2 } from 'lucide-react'
import { Dialog } from './kit'
import { LocalImage } from './clipMedia'
import { handPictures, handOffsetSeconds } from './handPictures'
import { VisitStill } from './VisitStill'
import type { Proposal } from './visitReview'
import './handPicker.css'

type Marks = { arrive: number; leave: number; pause: boolean }
type Change = { indices: number[]; marks: Marks }

function HandPickerDialog({
  strip,
  before,
  close,
  apply,
}: {
  strip: Proposal
  before: Change
  close: () => void
  apply: (change: Change) => void
}) {
  const [marks, setMarks] = useState(before.marks)
  const [leaving, choose] = useState(false)
  const first = before.indices[0],
    last = before.indices[4]
  const { arrive, leave, pause } = marks
  const clock = strip.samples.map((s) => s.actualSeconds)
  const label = (i: number) => clock[i].toFixed(2) + ' s'
  const indices = handPictures(clock, { first, arrive, leave, last })
  const active = leaving ? leave : arrive
  const low = leaving ? arrive : first + 2
  const high = last - 2
  const short =
    clock[arrive] - clock[first + 1] < handOffsetSeconds - 0.001 ||
    clock[last - 1] - clock[leave] < handOffsetSeconds - 0.001
  const note = leaving
    ? 'Mark when the hand starts moving back.'
    : pause
      ? 'Mark when the hand first reaches the shelf.'
      : 'Find the moment the hand comes closest to the shelf.'
  function move(i: number) {
    if (leaving) setMarks({ ...marks, leave: i })
    else setMarks({ ...marks, arrive: i, leave: pause ? Math.max(leave, i) : i })
  }
  function mode(hold: boolean) {
    setMarks({ ...marks, pause: hold, leave: hold ? leave : arrive })
    choose(false)
  }
  return (
    <Dialog title="Mark a reach" close={close} wide className="hp-dialog">
      <div className="hp-body">
        <div className="hp-top">
          <div className="hp-film">
            <VisitStill strip={strip} image={strip.samples[active].png} alt="Current hand position" />
            <span className="mono">{label(active)}</span>
          </div>
          <div className="hp-steps">
            <div className="sh-choices" role="group" aria-label="Hand timing">
              <button onClick={() => mode(false)} aria-pressed={!pause}>
                One moment
              </button>
              <button onClick={() => mode(true)} aria-pressed={pause}>
                Hand pauses
              </button>
            </div>
            {pause && (
              <div className="hp-cues" role="group" aria-label="Mark to adjust">
                <button onClick={() => choose(false)} aria-pressed={!leaving}>
                  Arrives <b>{label(arrive)}</b>
                </button>
                <button onClick={() => choose(true)} aria-pressed={leaving}>
                  Starts back <b>{label(leave)}</b>
                </button>
              </div>
            )}
            <p className="hp-instruction" aria-live="polite">
              {note}
            </p>
            <div className="hp-seek">
              <button
                className="icon"
                aria-label="Previous hand sample"
                disabled={active === low}
                onClick={() => move(active - 1)}
              >
                <ChevronLeft />
              </button>
              <input
                type="range"
                min={low}
                max={high}
                step="1"
                value={active}
                disabled={low === high}
                onChange={(e) => move(Number(e.target.value))}
                aria-valuetext={label(active)}
                aria-label={
                  leaving ? 'Hand starts back' : pause ? 'Hand arrives' : 'Hand closest to shelf'
                }
              />
              <button
                className="icon"
                aria-label="Next hand sample"
                disabled={active === high}
                onClick={() => move(active + 1)}
              >
                <ChevronRight />
              </button>
            </div>
            {pause && !leaving && (
              <button className="text-btn hp-next" onClick={() => choose(true)}>
                Now mark when it starts back <ArrowRight size={15} />
              </button>
            )}
            <p className="hp-help">
              {short
                ? 'Close to a cut. Check the shorter gaps between pictures.'
                : pause
                  ? arrive === leave
                    ? 'The marks coincide. Move Starts back to show a pause.'
                    : 'The middle picture falls between your marks.'
                  : 'If the hand stays at the shelf, choose Hand pauses.'}
            </p>
          </div>
        </div>
        <div className="hp-samples" aria-label="Proposed pictures" role="group">
          {indices.map((k, j) => (
            <figure key={j}>
              <div>
                <LocalImage
                  png={strip.samples[k].png}
                  alt={
                    [
                      'Original opening',
                      'Before arrival',
                      'At shelf',
                      'After leaving',
                      'Original ending',
                    ][j]
                  }
                />
              </div>
              <figcaption>
                {['Opening', 'Before', 'At shelf', 'After', 'End'][j]} <span>{label(k)}</span>
              </figcaption>
            </figure>
          ))}
        </div>
        <p className="hp-help">
          Only pictures 2–4 change. The picker looks 0.4 seconds before and after the marked moment or
          pause. Check the item before reporting a lift.
        </p>
      </div>
      <footer className="dialog-footer">
        <button className="btn" onClick={close}>
          Cancel
        </button>
        <button className="btn primary" onClick={() => apply({ indices, marks })}>
          Use these pictures
        </button>
      </footer>
    </Dialog>
  )
}

export function HandPicker({
  strip,
  indices,
  change,
}: {
  strip: Proposal
  indices: number[]
  change: (indices: number[]) => void
}) {
  const [open, show] = useState(false)
  const [history, keep] = useState<{ picks: Change; previous: number[] }>()
  const applied = history?.picks.indices === indices ? history : undefined
  const initial = applied?.picks ?? {
    indices,
    marks: { arrive: indices[2], leave: indices[2], pause: false },
  }
  if (indices[4] - indices[0] <= 4) return null
  return (
    <>
      <div className="hp-open">
        <button className="text-btn" aria-haspopup="dialog" onClick={() => show(true)}>
          <Hand size={16} />
          Mark a reach
        </button>
        {applied ? (
          <button
            className="text-btn"
            onClick={() => {
              keep(undefined)
              change(applied.previous)
            }}
          >
            <Undo2 size={15} />
            Undo timing
          </button>
        ) : (
          <small>Keep the opening and end</small>
        )}
      </div>
      {open && (
        <HandPickerDialog
          strip={strip}
          before={initial}
          close={() => show(false)}
          apply={(picks) => {
            if (picks.indices.some((x, i) => x !== indices[i])) {
              keep({ picks, previous: indices })
              change(picks.indices)
            }
            show(false)
          }}
        />
      )}
    </>
  )
}
