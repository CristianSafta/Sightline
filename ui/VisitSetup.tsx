import { useRef, useState, type KeyboardEvent, type MouseEvent } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Film,
  FolderOpen,
  LockKeyhole,
  ScanEye,
  X,
} from 'lucide-react'
import { Notice } from './kit'
import { type Episode } from './customer'
import study from '../docs/customer.json'
import { portable } from './portable'
import { OpenAIButton } from './OpenAISettings'
import { Pictures } from './ReviewPictures'
import { HandPicker } from './HandPicker'
import { ShelfPicker } from './ShelfPicker'
import { VisitStill } from './VisitStill'
import { VisitWindow } from './VisitWindow'
import { spaced, TRACK_VIDEO_HINT } from './trackVideo'
import { limitsFor, validPins, type Mark, type Pins, type Proposal } from './visitReview'
import { type Origin } from './visitReport'

export type Input = { source: 'local'; file: File } | { source: 'sample'; clip: Episode }
export type Scan = { strip: Proposal; source: Origin; clip?: Episode }
export type Marked = Partial<Pins>
const momentNames = ['Opening', 'Approach', 'First view', 'Later view', 'End']
const seconds = (t: number) => t.toFixed(2) + ' s'
function stripWarning(proposal: Proposal['proposal']) {
  switch (proposal.warning) {
    case 'too-short':
      return 'Few samples are available. Check the five evenly spaced pictures.'
    case 'unstable':
      return 'The whole scene moved. Check these evenly spaced pictures or choose a steadier recording.'
    case 'low-motion':
      return 'Little movement stood out. We spread the pictures across the clip.'
    default:
      return ''
  }
}

export function NextExample({ start, choose }: { start: Episode; choose: (input: Input) => void }) {
  const [example, pick] = useState(start)
  return (
    <div className="sh-sheet vw-next-example">
      <select
        aria-label="Example visit"
        value={example.id}
        onChange={(e) => pick(study.episodes.find((v) => v.id === e.target.value)!)}
      >
        {study.episodes.map((v, i) => (
          <option key={v.id} value={v.id}>
            Practice visit {i + 1} of {study.episodes.length}
          </option>
        ))}
      </select>
      <button className="btn" onClick={() => choose({ source: 'sample', clip: example })}>
        <Film /> Open example clip
      </button>
    </div>
  )
}

export function ChooseClip({
  choose,
  astra,
  adding,
}: {
  choose: (input: Input) => void
  astra: boolean
  adding: boolean
}) {
  const input = useRef<HTMLInputElement>(null)
  return (
    <>
      <article className="sh-sheet vw-start">
        <div className="vw-clip-info">
          <div className="sh-kicker">
            {astra ? <ScanEye /> : <FolderOpen />}
            {astra ? 'Astra API · Key configured' : 'On this device'}
          </div>
          <h2>{astra ? 'Analyze a shopper visit' : 'Open your own clip'}</h2>
          <p>
            Use a fixed camera, one shopper and two shelf rows. Start before the hand moves and keep the
            eyes, hand and product in view.
          </p>
          {!astra && !adding && !portable && (
            <div className="av-hint">
              <OpenAIButton /> to let Astra choose five pictures and label the visit.
            </div>
          )}
          <small>{TRACK_VIDEO_HINT}</small>
        </div>
        <input
          ref={input}
          type="file"
          hidden
          aria-label="Local visit file"
          accept="video/mp4,video/webm,.mp4,.webm"
          onChange={(e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (file) choose({ source: 'local', file })
          }}
        />
        <button className="btn primary" onClick={() => input.current?.click()}>
          <FolderOpen /> Choose local clip
        </button>
      </article>
      <div className="sh-disclosure">
        <LockKeyhole />
        <p>
          Use footage you have permission to review. The video stays in this tab.{' '}
          {astra
            ? 'You can preview the clip before approving any pictures for OpenAI.'
            : 'You decide whether to share still pictures.'}
        </p>
      </div>
    </>
  )
}

function MarkPreview({
  entry,
  image,
  active,
  pins,
  setPin,
  selectPin,
}: {
  entry: Scan
  image: Blob
  active: keyof Pins
  pins: Marked
  setPin: (k: keyof Pins, p: Mark) => void
  selectPin: (k: keyof Pins) => void
}) {
  const manual = entry.source === 'local'

  function click(e: MouseEvent<HTMLDivElement>) {
    if (!manual) return
    const rect = e.currentTarget.querySelector('img')?.getBoundingClientRect()
    if (
      !rect?.width ||
      !rect.height ||
      e.clientX < rect.left ||
      e.clientX > rect.right ||
      e.clientY < rect.top ||
      e.clientY > rect.bottom
    )
      return
    setPin(active, { x: (e.clientX - rect.left) / rect.width, y: (e.clientY - rect.top) / rect.height })
    if (active === 'A' && !pins.B) selectPin('B')
  }
  function keys(e: KeyboardEvent<HTMLDivElement>) {
    if (!manual) return
    const p = pins[active] ?? { x: 0.5, y: active === 'A' ? 0.35 : 0.65 }
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      setPin(active, p)
      if (active === 'A') selectPin('B')
      return
    }
    const delta = e.shiftKey ? 0.04 : 0.005
    const d = (
      {
        ArrowRight: [delta, 0],
        ArrowLeft: [-delta, 0],
        ArrowUp: [0, -delta],
        ArrowDown: [0, delta],
      } as Record<string, number[]>
    )[e.key]
    if (!d) return
    e.preventDefault()
    const clamp = (v: number) => Math.min(1, Math.max(0, v))
    setPin(active, { x: clamp(p.x + d[0]), y: clamp(p.y + d[1]) })
  }
  return (
    <div
      className={'vw-preview' + (manual ? ' vw-marking' : '')}
      role={manual ? 'button' : undefined}
      tabIndex={manual ? 0 : undefined}
      aria-label={
        manual
          ? 'Place mark ' + active + ' on the shelf. Use arrows to move, Enter to place.'
          : undefined
      }
      onClick={click}
      onKeyDown={keys}
    >
      <div
        className="vw-inner"
        style={{
          aspectRatio: entry.strip.width + '/' + entry.strip.height,
          width: 'min(100%, ' + (entry.strip.width / entry.strip.height) * 52 + 'vh)',
        }}
      >
        <VisitStill strip={entry.strip} image={image} alt="Selected video sample" />
        {manual &&
          (['A', 'B'] as const).map(
            (k) =>
              pins[k] && (
                <span
                  key={k}
                  className="vw-pin"
                  data-chosen={active === k}
                  style={{ left: 100 * pins[k]!.x + '%', top: 100 * pins[k]!.y + '%' }}
                >
                  {k}
                </span>
              ),
          )}
      </div>
    </div>
  )
}

function stripFrames(indices: number[], strip: Proposal) {
  return indices.map((i) => ({ png: strip.samples[i].png, seconds: strip.samples[i].actualSeconds }))
}
export function SelectTimes({
  entry,
  firstPins,
  confirmed,
  confirm,
  indices,
  set,
  pins,
  mark,
  done,
  discard,
}: {
  entry: Scan
  firstPins?: Pins
  confirmed: boolean
  confirm: (yes: boolean) => void
  indices: number[]
  set: (indices: number[]) => void
  pins: Marked
  mark: (p: Marked) => void
  done: () => void
  discard: () => void
}) {
  const { strip, source } = entry
  const [i, select] = useState(0)
  const [pin, pick] = useState<keyof Pins>('A')
  const [min, max] = limitsFor(indices, i, strip.samples.length)
  const index = indices[i]
  const frame = strip.samples[index]
  const placed = !!(pins.A && pins.B && validPins(pins as Pins))
  const ready = source === 'sample' || (placed && (!firstPins || confirmed))
  const changed =
    firstPins &&
    (['A', 'B'] as const).some((k) => pins[k]?.x !== firstPins[k].x || pins[k]?.y !== firstPins[k].y)
  const warning = stripWarning(strip.proposal)
  const same = (a: number[]) => a.join() === indices.join()
  function nudge(at: number) {
    set(indices.map((v, j) => (i === j ? at : v)))
  }
  return (
    <div className="sh-grid vw-picker">
      <article className="sh-sheet vw-card">
        <MarkPreview
          entry={entry}
          active={pin}
          selectPin={pick}
          image={frame.png}
          pins={pins}
          setPin={(key, p) => mark({ ...pins, [key]: p })}
        />
        <div className="vw-scrub">
          <button
            className="icon"
            aria-label="Earlier sample"
            disabled={min === index}
            onClick={() => nudge(index - 1)}
          >
            <ChevronLeft />
          </button>
          <input
            type="range"
            min={min}
            max={max}
            disabled={max === min}
            step="1"
            value={index}
            aria-label="Adjust selected time"
            aria-valuetext={seconds(frame.actualSeconds)}
            onChange={(e) => nudge(Number(e.target.value))}
          />
          <button
            className="icon"
            aria-label="Later sample"
            disabled={max === index}
            onClick={() => nudge(index + 1)}
          >
            <ChevronRight />
          </button>
          <span className="mono">{seconds(frame.actualSeconds)}</span>
        </div>
        <Pictures active={i} select={select} frames={stripFrames(indices, strip)} />
        <VisitWindow
          samples={strip.samples}
          indices={indices}
          change={(picks, edge) => {
            select(edge)
            set(picks)
          }}
        />
      </article>
      <aside className="sh-sheet vw-instructions">
        <div className="sh-line">
          <div className="sh-kicker">Step 1 · Choose five pictures</div>
          <button className="icon" aria-label="Close clip" onClick={discard}>
            <X />
          </button>
        </div>
        <h2>
          {i + 1} · {momentNames[i]}
        </h2>
        <p>
          {
            [
              'Choose an early look before the hand moves.',
              'Look for the hand moving toward a shelf opening.',
              'Look for a grip or the product away from its opening. The order depends on the clip.',
              'Check the next change. Can you see the product held out or returned?',
              'Finish with a view of the hand and shelf. A hidden ending may be inconclusive.',
            ][i]
          }{' '}
          Select any picture and adjust its time with the slider.
        </p>
        <div className="sh-choices vw-times">
          <button
            aria-pressed={same(strip.proposal.indices)}
            onClick={() => set([...strip.proposal.indices])}
          >
            Key views
          </button>
          <button
            aria-pressed={same(strip.motion.indices)}
            onClick={() => set([...strip.motion.indices])}
          >
            Motion picks
          </button>
          <button
            aria-pressed={same(spaced(strip.samples.length))}
            onClick={() => set(spaced(strip.samples.length))}
          >
            Even spacing
          </button>
        </div>
        <HandPicker
          strip={strip}
          indices={indices}
          change={(next) => {
            set(next)
            select(2)
          }}
        />
        <ShelfPicker
          strip={strip}
          indices={indices}
          example={source === 'sample'}
          change={(next) => {
            set(next)
            select(1)
          }}
        />
        <p className="tiny">
          {strip.samples.length} previews · {seconds(strip.durationSeconds)} ·{' '}
          {warning ||
            (same(strip.proposal.indices)
              ? 'Key views keep both ends and look for distinct poses. Check for missing steps.'
              : same(strip.motion.indices)
                ? 'Motion follows the busiest changes. Check that the opening look is early enough.'
                : same(spaced(strip.samples.length))
                  ? 'Even spacing can miss a brief lift. Check the gaps.'
                  : 'Custom times. Check all five pictures before counting.')}
        </p>
        {source === 'local' ? (
          <div className="vw-mark-control">
            <h3>{firstPins ? 'Check the same two openings' : 'Mark two fixed openings'}</h3>
            <p>
              {firstPins
                ? 'The starting marks come from visit 1. If the camera moved, place them again. Use a new report for a different shelf.'
                : 'Tap the middle of each shelf space. Marks stay fixed across pictures. Arrow keys move a mark.'}
            </p>
            <div className="sh-choices">
              {(['A', 'B'] as const).map((k) => (
                <button key={k} aria-pressed={pin === k} onClick={() => pick(k)}>
                  {k === 'A' ? 'A · Upper' : 'B · Lower'}
                  {pins[k] && <Check />}
                </button>
              ))}
            </div>
            {firstPins && (
              <>
                <div className="vw-remark">
                  <button
                    className="text-btn"
                    disabled={!pins.A && !pins.B}
                    onClick={() => {
                      pick('A')
                      mark({})
                    }}
                  >
                    Clear marks
                  </button>
                  <button
                    className="text-btn"
                    disabled={!changed}
                    onClick={() => {
                      pick('A')
                      mark(firstPins)
                    }}
                  >
                    Restore visit 1 marks
                  </button>
                </div>
                <label className="vw-consent">
                  <input
                    type="checkbox"
                    disabled={!placed}
                    checked={confirmed}
                    onChange={(e) => confirm(e.target.checked)}
                  />
                  A and B mark the same two openings as in visit 1.
                </label>
              </>
            )}
            {pins.A && pins.B && !placed && (
              <Notice tone="warn">Move A above B with a little space between the marks.</Notice>
            )}
          </div>
        ) : (
          <p className="se-note">
            In the example, A is the upper opening and B the lower. Both are marked on the shelf.
          </p>
        )}
        <button className="btn primary" disabled={!ready} onClick={done}>
          Review five pictures <ArrowRight />
        </button>
        <button className="text-btn" onClick={discard}>
          <ArrowLeft /> Choose another clip
        </button>
      </aside>
    </div>
  )
}
