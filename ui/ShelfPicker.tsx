import { useEffect, useMemo, useState, type MouseEvent } from 'react'
import { ArrowRight, ScanLine, Undo2 } from 'lucide-react'
import { Dialog, Notice } from './kit'
import { LocalImage } from './clipMedia'
import { VisitStill } from './VisitStill'
import { type Edge, type ShelfSide } from './edgeMotion'
import { limitsForEdge, readShelfPreviews, type Sequence, type ShelfMotion } from './shelfScan'
import { inspectMotion, lineCue, relativePaths, type MotionScan } from './motionDetail'
import type { Proposal } from './visitReview'
import './shelfPicker.css'

const sides = { top: 'Above', right: 'Right', bottom: 'Below', left: 'Left' }
const roles = ['Opening', 'Toward', 'Between', 'Away', 'End']
const point = (value: number) => value.toFixed(2) + ' s'

type Mark = { side: ShelfSide; pct: number }
type Applied = { mark: Mark; chosen: number; keep: boolean; before: number[]; after: number[] }

function bounds(pair: ShelfMotion, indices: number[]) {
  return pair.picked[1] > indices[0] && pair.picked[3] < indices[4]
}

function pictures(pair: ShelfMotion, indices: number[], keep: boolean) {
  const out = [...pair.picked]
  if (keep && bounds(pair, indices)) {
    out[0] = indices[0]
    out[4] = indices[4]
  }
  return out
}

function TraceBar({
  reading,
  index,
  jump,
  label,
  picks,
}: {
  reading: MotionScan
  index: number
  jump: (n: number) => void
  label: (n: number) => string
  picks: number[]
}) {
  const max = reading.trace.length - 1
  const paths = useMemo(() => relativePaths(reading.trace), [reading])
  return (
    <div className="sf-timeline">
      <div className="sf-trace">
        <svg viewBox={`0 -21 ${max} 42`} preserveAspectRatio="none" aria-hidden="true">
          <path d={paths[0]} fill="#79f4d4" />
          <path d={paths[1]} fill="#ffc85f" />
          <path d={`M0 0 H${max}`} stroke="#dfeafd" strokeWidth=".5" vectorEffect="non-scaling-stroke" />
          {picks.map((n, i) => (
            <line
              key={i}
              x1={n}
              x2={n}
              y1="-21"
              y2="21"
              stroke="white"
              strokeDasharray="2 2"
              strokeOpacity=".65"
              strokeWidth="1"
              vectorEffect="non-scaling-stroke"
            />
          ))}
        </svg>
        <input
          type="range"
          min="0"
          max={max}
          step={1}
          value={index}
          aria-label="Inspect shelf movement"
          aria-valuetext={'Preview ' + label(index)}
          onChange={(e) => jump(Number(e.target.value))}
        />
      </div>
      <span className="sf-legend">
        <span>Toward</span>
        <span>Away</span>
        <small>Scrub to check</small>
      </span>
    </div>
  )
}

function Search({
  strip,
  initial,
  previous,
  example,
  apply,
  close,
}: {
  strip: Proposal
  initial: number[]
  previous?: Applied
  example: boolean
  apply: (selection: Applied) => void
  close: () => void
}) {
  const original = previous?.before ?? initial
  const [input, cache] = useState<Sequence>()
  const [progress, loading] = useState(0)
  const [failure, fail] = useState('')
  const [mark, setMark] = useState<Mark>(
    previous?.mark ?? (example ? { side: 'right', pct: 60 } : { side: 'top', pct: 46 }),
  )
  const [chosen, select] = useState(previous?.chosen ?? 0)
  const [active, focus] = useState(1)
  const [result, show] = useState<MotionScan>()
  const [scrub, previewAt] = useState<number>()
  const view = result?.suggestions
  function resetPreview(idx: number) {
    focus(idx)
    previewAt(undefined)
  }
  const [keep, retain] = useState(previous?.keep ?? true)
  useEffect(() => {
    const c = new AbortController()
    void readShelfPreviews(strip.samples, c.signal, loading)
      .then((data) => {
        if (c.signal.aborted) return
        cache(data)
        const { width, height } = data.previews[0]
        const range = limitsForEdge(width, height, mark.side)
        if (range)
          setMark((current) => ({
            ...current,
            pct: Math.min(range[1], Math.max(range[0], current.pct)),
          }))
      })
      .catch((e) => {
        if (!c.signal.aborted)
          fail(e instanceof Error ? e.message : 'Cannot open previews. Mark the hand instead.')
      })
    return () => c.abort()
  }, [strip])
  const { side, pct } = mark
  const edge: Edge = { side, position: pct / 100 }
  const horizontal = side === 'top' || side === 'bottom'
  const dims = input?.previews[0]
  const limits = dims && limitsForEdge(dims.width, dims.height, side)
  const pair = view?.[chosen]
  const possible = pair && bounds(pair, original)
  const proposal = pair && pictures(pair, original, keep)
  const label = (idx: number) => point(strip.samples[idx].actualSeconds)
  const preview = scrub ?? proposal?.[active] ?? original[0]
  const direction =
    pair && (pair.picked[1] === preview ? true : pair.picked[3] === preview ? false : undefined)
  const band = dims && lineCue(result?.trace[preview], horizontal ? dims.width : dims.height, direction)
  const strongest = result?.strongest
  function change(next: Mark) {
    select(0)
    show(undefined)
    resetPreview(1)
    setMark(next)
  }
  function rotate(next: ShelfSide) {
    if (!dims) return
    const limits = limitsForEdge(dims.width, dims.height, next)!
    const start = { top: 46, bottom: 54, right: 60, left: 40 }[next]
    change({ side: next, pct: Math.min(limits[1], Math.max(limits[0], start)) })
  }
  function tap(e: MouseEvent<HTMLDivElement>) {
    if (!limits) return
    const rect = e.currentTarget.getBoundingClientRect()
    const raw = horizontal ? (e.clientY - rect.top) / rect.height : (e.clientX - rect.left) / rect.width
    change({ side, pct: Math.min(limits[1], Math.max(limits[0], Math.round(100 * raw))) })
  }
  function scan() {
    if (!input) return
    try {
      const found = inspectMotion(input, edge)
      show(found)
      select(chosen < found.suggestions.length ? chosen : 0)
      resetPreview(1)
    } catch (e) {
      fail(e instanceof Error ? e.message : 'Cannot search at this position.')
    }
  }
  const aspect = strip.width / strip.height
  const previewStyle = { aspectRatio: String(aspect), width: 'min(100%, ' + aspect * 41 + 'dvh)' }
  return (
    <Dialog title="Find shelf motion" close={close} wide className="sf-dialog">
      <div className="sf-body" data-scanned={!!view}>
        <div className="sf-overview">
          <div className="sf-stage">
            <div className="sf-camera">
              <div className="sf-target" style={previewStyle} onClick={tap}>
                <VisitStill
                  strip={strip}
                  image={strip.samples[preview].png}
                  alt="Shelf and moving area"
                />
                <div
                  className="sf-edge"
                  data-side={side}
                  aria-hidden="true"
                  style={horizontal ? { top: pct + '%' } : { left: pct + '%' }}
                >
                  <span>Shelf</span>
                  {band && (
                    <i
                      className="sf-zone"
                      data-toward={band.toward}
                      style={
                        horizontal
                          ? { left: band.offset + '%', width: band.size + '%' }
                          : { top: band.offset + '%', height: band.size + '%' }
                      }
                    />
                  )}
                </div>
                <span className="sf-stamp mono">
                  {label(preview)}
                  {band ? (band.toward ? ' · Toward' : ' · Away') : ''}
                </span>
              </div>
            </div>
            {result && (
              <TraceBar
                reading={result}
                index={preview}
                jump={previewAt}
                label={label}
                picks={proposal ?? []}
              />
            )}
          </div>
          <div className="sf-tools">
            <div className="sh-kicker">Fixed camera · Whole clip</div>
            {!view && (
              <>
                {' '}
                <h3>Where is the shelf?</h3>
                <p>
                  Choose its side of the picture. Move the line to the front edge, where a hand would
                  pass.
                </p>
              </>
            )}{' '}
            <div className="sh-choices" role="group" aria-label="Shelf side">
              {(Object.keys(sides) as ShelfSide[]).map((s) => (
                <button key={s} disabled={!dims} aria-pressed={s === side} onClick={() => rotate(s)}>
                  {sides[s]}
                </button>
              ))}
            </div>
            <label className="sf-position">
              Edge
              <input
                type="range"
                min={limits?.[0] ?? 0}
                max={limits?.[1] ?? 100}
                disabled={!limits}
                aria-label="Shelf edge"
                aria-valuetext={pct + ' percent from ' + (horizontal ? 'top' : 'left')}
                value={pct}
                onChange={(e) => change({ side, pct: Number(e.target.value) })}
              />
              <span className="mono">{pct}%</span>
            </label>
            {!failure && !view && (
              <button className="btn" disabled={!limits} onClick={scan}>
                <ScanLine size={16} />
                {!input ? 'Reading previews · ' + Math.round(progress * 100) + '%' : 'Check this line'}
              </button>
            )}
            {failure && <Notice tone="warn">{failure}</Notice>}
            {view && (
              <div role="status" className="sf-result">
                <b>
                  {!view.length
                    ? 'No clear movement in both directions'
                    : view.length === 1
                      ? 'One possible movement'
                      : view.length + ' possible movements'}
                </b>
                <span>
                  {!view.length
                    ? 'Try moving the line or mark the hand yourself. A missed movement is possible.'
                    : view.length > 1
                      ? 'A return can cause a second movement. Count this visit once.'
                      : 'Check the hand and product. Movement can stop short of the shelf.'}
                </span>
              </div>
            )}
            {view && (
              <p className="sf-help">
                The bright segment shows motion near the line. Scrub to check whether it came from the
                hand.{' '}
                {view.length > 1 &&
                  'We rank each pair by its weaker movement. The strongest pair may be the return.'}
              </p>
            )}
          </div>
        </div>
        {!view && !failure && (
          <p className="sf-help">
            Checks for motion toward the shelf and back in a similar area. The camera must stay still.
            All pictures stay in this browser.
          </p>
        )}
        {view && view.length > 1 && (
          <div className="sf-list" aria-label="Possible movements" role="group">
            {view.map((row, j) => (
              <button
                key={j}
                aria-pressed={chosen === j}
                onClick={() => {
                  select(j)
                  resetPreview(1)
                }}
              >
                <b>{j + 1}</b> {label(row.picked[1])} <ArrowRight size={13} /> {label(row.picked[3])}
                {j === strongest && <span className="sf-rank">Strongest pair</span>}
              </button>
            ))}
          </div>
        )}
        {proposal && pair && (
          <>
            <div className="sf-picks" role="group" aria-label="Motion pictures">
              {proposal.map((idx, i) => (
                <button
                  key={i}
                  aria-pressed={preview === idx}
                  onClick={() => resetPreview(i)}
                  aria-label={roles[i] + ' at ' + label(idx)}
                >
                  <div>
                    <LocalImage png={strip.samples[idx].png} />
                  </div>
                  <span>
                    <b>{roles[i]}</b> <small>{label(idx)}</small>
                  </span>
                </button>
              ))}
            </div>
            <div className="sf-choice">
              <label>
                <input
                  type="checkbox"
                  checked={keep && !!possible}
                  disabled={!possible}
                  onChange={(e) => retain(e.target.checked)}
                />
                Keep my opening and ending
              </label>
              <p>
                {!possible
                  ? 'This movement falls outside the selected cut. Applying it will replace all five pictures.'
                  : keep
                    ? 'Check that the first look comes before the movement and the last picture shows the outcome.'
                    : pair.clipped
                      ? 'Near a cut, less than a second of context is available. Check both ends.'
                      : 'The new opening is one second before the motion. Check for an earlier look.'}
              </p>
            </div>
          </>
        )}
      </div>
      <footer className="dialog-footer">
        <button className="btn" onClick={close}>
          Cancel
        </button>
        <button
          className="btn primary"
          disabled={!proposal}
          onClick={() => {
            if (proposal)
              apply({ chosen, mark, keep: keep && !!possible, before: original, after: proposal })
          }}
        >
          Use these pictures
        </button>
      </footer>
    </Dialog>
  )
}

export function ShelfPicker({
  strip,
  indices,
  example,
  change,
}: {
  strip: Proposal
  indices: number[]
  example: boolean
  change: (v: number[]) => void
}) {
  const [open, toggle] = useState(false)
  const [saved, remember] = useState<Applied>()
  const previous = saved?.after === indices ? saved : undefined
  if (
    strip.samples.length < 12 ||
    !limitsForEdge(Math.floor(strip.width / 2), Math.floor(strip.height / 2), 'top')
  )
    return null
  const cancel = () => toggle(false)
  return (
    <>
      <div className="hp-open sf-open">
        <button className="text-btn" aria-haspopup="dialog" onClick={() => toggle(true)}>
          <ScanLine size={16} /> Find shelf motion
        </button>
        {previous ? (
          <button
            className="text-btn"
            onClick={() => {
              remember(undefined)
              change(previous.before)
            }}
          >
            <Undo2 size={15} /> Undo motion picks
          </button>
        ) : (
          <small>Use a shelf edge</small>
        )}
      </div>
      {open && (
        <Search
          strip={strip}
          initial={indices}
          example={example}
          previous={previous}
          close={cancel}
          apply={(choice) => {
            if (choice.after.some((x, i) => x !== indices[i])) {
              remember(choice)
              change(choice.after)
            }
            cancel()
          }}
        />
      )}
    </>
  )
}
