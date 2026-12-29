import { useEffect, useRef, useState, type KeyboardEvent, type MouseEvent } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Download,
  Film,
  FolderOpen,
  LockKeyhole,
  Plus,
  RotateCcw,
  Save,
  ScanEye,
  Hand,
  X,
} from 'lucide-react'
import { api, explain } from './api'
import { Confirm, Notice, Spinner } from './kit'
import { movieFor, type Episode } from './customer'
import study from '../docs/customer.json'
import { downloadVisitCounts, VisitTotals, SavedVisits } from './CustomerReports'
import { portable } from './portable'
import { VisitPackets } from './VisitPackets'
import { Decisions, Pictures, ReviewPictures } from './ReviewPictures'
import { VisitRecheck } from './VisitRecheck'
import { ItemEvidence } from './ItemEvidence'
import { itemReady, needsSupport, type Support } from './itemSupport'
import { HandPicker } from './HandPicker'
import { ShelfPicker } from './ShelfPicker'
import { VisitStill } from './VisitStill'
import { VisitWindow } from './VisitWindow'
import { practiceReplies } from './visitArchive'
import { useDraftGuard } from './useDraftGuard'
import { spaced, TRACK_VIDEO_HINT } from './trackVideo'
import {
  exactFrames,
  limitsFor,
  prepareGuides,
  prepareVisit,
  readVisitReplies,
  rememberVisit,
  validPins,
  type Mark,
  type Pins,
  type Proposal,
  type VisitGuide,
} from './visitReview'
import {
  addVisit,
  confirmed,
  items,
  looks,
  reaches,
  reportPath,
  toReport,
  toSave,
  type Origin,
  type Rater,
  type SavedTable,
  type Visit,
  type VisitDraft,
} from './visitReport'
import './visitWorkspace.css'

type Input = { source: 'local'; file: File } | { source: 'sample'; clip: Episode }
type Scan = { strip: Proposal; source: Origin; clip?: Episode }
type Marked = Partial<Pins>
type Prepared = { pack: VisitGuide; strip: Proposal }
type CheckPart = 'look' | 'hand'
type Step = 'begin' | 'tune' | 'review' | 'result' | CheckPart
const momentNames = ['Opening', 'Approach', 'First view', 'Later view', 'End']
const seconds = (t: number) => t.toFixed(2) + ' s'
function revealVisit() {
  const main = document.querySelector('.vw-main')
  if (main && (main.getBoundingClientRect().top < 0 || innerWidth < 841))
    main.scrollIntoView({ block: 'start' })
}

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

function ChooseClip({
  start,
  choose,
  source,
}: {
  start: Episode
  choose: (input: Input) => void
  source?: Origin
}) {
  const [example, pick] = useState(start)
  const input = useRef<HTMLInputElement>(null)
  return (
    <>
      <div className="vw-open">
        {source !== 'sample' && (
          <article className="sh-sheet vw-start">
            <div className="sh-kicker">
              <FolderOpen /> On this device
            </div>
            <h2>Open your own clip</h2>
            <p>
              Use a fixed camera, one shopper and two shelf openings, one above the other. Start before
              the hand moves. Keep the eyes, hand and product in view.
            </p>
            <div className="vw-start-end">
              <small>{TRACK_VIDEO_HINT}</small>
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
            </div>
          </article>
        )}
        {source !== 'local' && (
          <article className="sh-sheet vw-start">
            <div className="sh-kicker">
              <Film /> Built-in example
            </div>
            <h2>Try a seven-second visit</h2>
            <p>
              Pick one of 14 animations and review the pictures yourself. The app selects new times from
              the video. For a matching set of five, you can load recorded Astra answers in Import
              replies.
            </p>
            <div className="vw-start-end">
              <select
                aria-label="Example visit"
                value={example.id}
                onChange={(e) => pick(study.episodes.find((v) => v.id === e.target.value)!)}
              >
                {study.episodes.map((v, i) => (
                  <option key={v.id} value={v.id}>
                    Practice visit {i + 1} of 14
                  </option>
                ))}
              </select>
              <button className="btn" onClick={() => choose({ source: 'sample', clip: example })}>
                <Film /> Open example clip
              </button>
            </div>
          </article>
        )}
      </div>
      <div className="sh-disclosure">
        <LockKeyhole />
        <p>
          Use footage you have permission to review. The clip stays in this tab. You can label it here or
          download selected pictures for a separate reader. Only you decide whether to share those files.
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
function SelectTimes({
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

function HandOff({
  pack,
  sample,
  allSeen,
  update,
}: {
  pack: VisitGuide
  sample: boolean
  allSeen: boolean
  update: (v: Visit | null) => void
}) {
  const replay = sample && allSeen ? practiceReplies(pack) : null
  const [input, set] = useState({ look: '', hand: '' })
  const [error, fail] = useState('')
  return (
    <div className="vw-import">
      {sample && (
        <div className="se-note">
          {replay ? (
            <>
              <b>Recorded Astra answers available</b>
              <p>
                The five frame times, PNG checks and instructions match the saved run. Load the original
                replies and check both below.
              </p>
              <button
                className="btn small-btn"
                onClick={() => {
                  set(replay)
                  update(null)
                  fail('')
                }}
              >
                Load recorded replies
              </button>
            </>
          ) : allSeen ? (
            'These packets differ from the recorded ones. A different selection or browser can change the image checks. You can still import fresh replies.'
          ) : (
            'View all five pictures to check for recorded answers.'
          )}
        </div>
      )}
      <p>
        Use a fresh reader for each ZIP. Give it only that folder’s instruction and numbered pictures in
        order. Paste both replies here. The check codes bind answers to these images. The reader’s
        identity is unverified.
      </p>
      <VisitPackets packets={[pack.look, pack.hand]} ready={allSeen} fail={fail} />
      {(['look', 'hand'] as const).map((k) => (
        <label className="vw-answer-field" key={k}>
          {k === 'look' ? 'Look reply' : 'Hand reply'}
          <textarea
            value={input[k]}
            autoComplete="off"
            spellCheck={false}
            rows={2}
            placeholder="Paste the JSON reply"
            onChange={(e) => {
              set({ ...input, [k]: e.target.value })
              update(null)
              fail('')
            }}
          />
        </label>
      ))}
      {error && <Notice tone="error">{error}</Notice>}
      <button
        className="btn small-btn"
        disabled={!input.look || !input.hand || !allSeen}
        onClick={() => {
          try {
            update(readVisitReplies(pack, input.look, input.hand))
            fail('')
          } catch (e) {
            fail(explain(e))
            update(null)
          }
        }}
      >
        Check both replies
      </button>
    </div>
  )
}

function ReviewFrames({
  pack,
  sample,
  data,
  back,
  record,
}: {
  pack: VisitGuide
  sample: boolean
  data: VisitDraft | null
  back: () => void
  record: (v: Visit, reader: Rater) => void
}) {
  const [all, verify] = useState(false)
  const [mode, pick] = useState<Rater>(data?.reader ?? 'operator')
  const [manual, update] = useState<Partial<Visit>>({})
  const [foreign, setForeign] = useState<Visit | null>(null)
  const [support, setSupport] = useState<Support>({})
  const value = mode === 'import' ? foreign : manual
  const complete = !!(value?.look && value?.reach && value?.item)
  const frames = [...pack.look.images, ...pack.hand.images]
  const readyToCount = all && complete && itemReady(pack.hand, value?.item, support)
  function changeMode(next: Rater) {
    if (next === mode) return
    pick(next)
    setForeign(null)
    setSupport({})
  }
  function checkReply(answer: Visit | null) {
    setSupport({})
    setForeign(answer)
  }
  function changeManual(answer: Partial<Visit>) {
    if (answer.item !== manual.item || answer.reach !== manual.reach) setSupport({})
    update(answer)
  }
  function confirm() {
    if (readyToCount && value?.look && value.reach && value.item) {
      record({ look: value.look, reach: value.reach, item: value.item }, mode)
    }
  }
  return (
    <div className="sh-grid vw-final">
      <ReviewPictures frames={frames} verify={verify} back={back} />
      <aside className="sh-sheet vw-instructions">
        <div className="sh-kicker">Step 2 · Read the pictures</div>
        {!data ? (
          <div className="sh-choices">
            <button aria-pressed={mode === 'operator'} onClick={() => changeMode('operator')}>
              Mark by hand
            </button>
            <button aria-pressed={mode === 'import'} onClick={() => changeMode('import')}>
              Import replies
            </button>
          </div>
        ) : (
          <h3>{mode === 'operator' ? 'Manual review' : 'Import replies'}</h3>
        )}
        {mode === 'import' ? (
          <HandOff pack={pack} sample={sample} allSeen={all} update={checkReply} />
        ) : (
          <>
            <p>
              Judge the look from picture 1. Use pictures 2–5 for the hand and product. Pick “Unclear”
              where the view falls short.
            </p>
            <Decisions value={manual} change={changeManual} />
            <details>
              <summary>
                <CircleHelp size={14} /> How to read the item
              </summary>
              <p>
                “Out and back” requires a clear view away from the opening and a later view of the item
                back in place. “Held out” leaves the return unresolved. Use “No lift visible” for a
                seated grip. A blocked view can hide a lift.
              </p>
            </details>
          </>
        )}
        {foreign && mode === 'import' && (
          <p className="se-note">
            {looks[foreign.look]} → {reaches[foreign.reach]} · {items[foreign.item]}
          </p>
        )}
        {!all && <small>Open every picture at full size to confirm the visit.</small>}
        {all && value && needsSupport(value.item) && (
          <ItemEvidence
            hand={pack.hand}
            item={value.item}
            reader={mode}
            value={support}
            change={setSupport}
          />
        )}
        <button className="btn primary" disabled={!readyToCount} onClick={confirm}>
          Count this visit <Check />
        </button>
      </aside>
    </div>
  )
}

function Finish({
  data,
  more,
  recheck,
  corrected,
  lock,
  reset,
  leave,
  dirty,
}: {
  data: VisitDraft
  more: () => void
  recheck: (part: CheckPart) => void
  corrected: CheckPart | null
  lock: () => void
  reset: () => void
  leave: (flag: boolean) => void
  dirty: boolean
}) {
  const [busy, setBusy] = useState(false)
  const [saved, show] = useState(false)
  const attempted = data.seen === null
  const [error, fail] = useState('')
  const saving = useRef(false)
  const active = useRef(true)
  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
    }
  }, [])
  async function save() {
    if (saving.current || saved || portable) return
    saving.current = true
    setBusy(true)
    fail('')
    lock()
    try {
      const result = await api<SavedTable>(reportPath, 'POST', toSave(data))
      const checked = await api<SavedTable>(reportPath + '/' + data.id)
      confirmed(data, result)
      confirmed(data, checked)
      if (active.current) {
        show(true)
        leave(false)
      }
    } catch (e) {
      if (active.current) fail(explain(e))
    } finally {
      saving.current = false
      setBusy(false)
    }
  }
  return (
    <div className="sh-grid">
      <article className="sh-sheet vw-instructions">
        <VisitTotals report={toReport(data)} />
      </article>
      <aside className="sh-sheet vw-instructions">
        <div className="sh-kicker">Step 3 · Counts only</div>
        <h2>{saved ? 'Saved on this computer' : 'One short visit per clip'}</h2>
        {data.seen ? (
          <p>
            The clip and pictures have been released. This tab keeps file checks, frame times, marks and
            answers for rechecks until you {portable ? 'clear the draft' : 'save or clear the draft'}.
            Counts JSON leaves them out.
          </p>
        ) : (
          <p>Saving locked these counts and cleared the individual visit checks.</p>
        )}
        {corrected && dirty && !attempted && (
          <Notice tone="good">
            {corrected === 'look' ? 'First look updated.' : 'Hand reading updated.'} Download a new copy
            to replace any earlier export.
          </Notice>
        )}
        {data.seen && data.seen.size < 1000 && (
          <button className="btn primary" onClick={more}>
            <Plus /> Add another visit
          </button>
        )}
        {data.seen && (
          <div className="vw-check-actions">
            <button className="btn" onClick={() => recheck('look')}>
              <ScanEye /> Recheck first look
            </button>
            <button className="btn" onClick={() => recheck('hand')}>
              <Hand /> Recheck hand
            </button>
          </div>
        )}
        {error && (
          <Notice tone="error">
            {error} Retry to confirm the same counts. The first save may have succeeded.
          </Notice>
        )}
        {!portable && !saved && (
          <button className="btn" disabled={busy} onClick={() => void save()}>
            {busy ? <Spinner /> : <Save />}
            {busy ? 'Saving counts…' : attempted ? 'Retry save' : 'Finish and save counts'}
          </button>
        )}
        {saved && (
          <a className="text-btn" href="#/library">
            Open library <ArrowRight />
          </a>
        )}
        <button
          className="btn"
          disabled={busy}
          onClick={() => {
            downloadVisitCounts(data)
            leave(false)
          }}
        >
          <Download /> Counts JSON
        </button>
        <button className="text-btn" disabled={busy} onClick={reset}>
          <RotateCcw /> {dirty ? 'Clear and start over' : 'Start new report'}
        </button>
        <p className="tiny">
          {portable
            ? 'Keep a copy before closing the tab. The installed app also saves counts in SQLite.'
            : 'Saved reports contain the aggregate counts, source type, reader type, save time, random report ID and total.'}
        </p>
      </aside>
    </div>
  )
}

export function CustomerWorkspace({ start, sample }: { start: Episode; sample: boolean }) {
  const [step, go] = useState<Step>('begin')
  const [scan, put] = useState<Scan | null>(null)
  const [indices, set] = useState<number[]>([])
  const [pins, mark] = useState<Marked>({})
  const [prepared, keep] = useState<Prepared | null>(null)
  const [batch, update] = useState<VisitDraft | null>(null)
  const [checkedShelf, acceptShelf] = useState(false)
  const first = batch?.seen?.values().next().value?.receipt
  const firstPins = first?.source === 'local' ? first.pins : undefined
  const sameShelf = !firstPins || checkedShelf
  const [corrected, setCorrection] = useState<CheckPart | null>(null)
  const [dirty, leave] = useState(false)
  const [progress, show] = useState<number | null>(null)
  const [error, fail] = useState('')
  const [confirm, ask] = useState<{ next: () => void; clip: boolean } | null>(null)
  const run = useRef<AbortController | null>(null)
  const pending = progress !== null
  const current = scan !== null || pending || step === 'look' || step === 'hand'
  const nextSample =
    batch?.source === 'sample' && batch.seen
      ? study.episodes[(study.episodes.indexOf(start) + batch.seen.size) % study.episodes.length]
      : start
  useDraftGuard(dirty || current, (next) => ask({ next, clip: current && !dirty }))
  function dispose() {
    run.current?.abort()
    run.current = null
    put(null)
    acceptShelf(false)
    mark({})
    set([])
    keep(null)
    fail('')
    show(null)
  }
  function reset() {
    dispose()
    update(null)
    setCorrection(null)
    leave(false)
    go('begin')
  }
  function discard() {
    ask({
      next: () => {
        dispose()
        go(batch ? 'result' : 'begin')
      },
      clip: true,
    })
  }
  function cancel() {
    run.current?.abort()
    run.current = null
    fail('')
    show(null)
  }
  async function choose(input: Input) {
    if (run.current || batch?.seen === null) return
    const c = new AbortController()
    run.current = c
    fail('')
    show(0)
    try {
      const file = input.source === 'sample' ? await movieFor(input.clip, c.signal) : input.file
      c.signal.throwIfAborted()
      const strip = await prepareVisit(file, c.signal, (value) => {
        if (!c.signal.aborted) show(value)
      })
      if (batch?.seen?.has(strip.key))
        throw Error('This clip has already been counted in this report. Pick another one.')
      set(input.source === 'local' ? spaced(strip.samples.length) : [...strip.proposal.indices])
      acceptShelf(false)
      mark(input.source === 'local' && firstPins ? firstPins : {})
      put({ strip, source: input.source, clip: input.source === 'sample' ? input.clip : undefined })
      go('tune')
    } catch (e) {
      if (!c.signal.aborted) fail(explain(e))
    } finally {
      if (!c.signal.aborted) {
        show(null)
        run.current = null
      }
    }
  }
  async function review() {
    if (run.current || !scan || !sameShelf) return
    const c = new AbortController()
    run.current = c
    fail('')
    show(-1)
    try {
      const frames = await exactFrames(
        scan.strip,
        indices,
        c.signal,
        scan.source === 'local' ? (pins as Pins) : undefined,
      )
      const pack = await prepareGuides(frames)
      c.signal.throwIfAborted()
      keep({ pack, strip: scan.strip })
      go('review')
    } catch (e) {
      if (!c.signal.aborted) fail(explain(e))
    } finally {
      if (!c.signal.aborted) {
        show(null)
        run.current = null
      }
    }
  }
  function record(value: Visit, reader: Rater) {
    if (!scan || !prepared || prepared.strip !== scan.strip || !sameShelf) return
    try {
      const note = rememberVisit(
        prepared.pack,
        scan.source === 'sample'
          ? { source: 'sample', example: study.episodes.indexOf(scan.clip!) }
          : { source: 'local', pins: pins as Pins },
      )
      update(addVisit(batch, scan.source, reader, scan.strip.key, value, note))
      setCorrection(null)
      leave(true)
      dispose()
      go('result')
    } catch (e) {
      fail(explain(e))
    }
  }
  useEffect(() => {
    if (sample) void choose({ source: 'sample', clip: start })
    return () => {
      run.current?.abort()
      run.current = null
    }
  }, [sample, start])
  useEffect(() => {
    if (!pending) revealVisit()
  }, [step, pending])
  return (
    <div className="vw-main">
      {error && (
        <div role="alert">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {pending ? (
        <div className="sh-sheet vw-busy" role="status">
          <Spinner />
          <h2>{progress === -1 ? 'Checking the five selected pictures…' : 'Finding five moments…'}</h2>
          {progress !== null && progress >= 0 && (
            <progress aria-label="Sampling clip" value={progress} max={1} />
          )}
          <p>The silent decoder runs in this tab.</p>
          <button className="btn small-btn" onClick={cancel}>
            Cancel
          </button>
        </div>
      ) : step === 'begin' ? (
        <>
          {batch?.seen && (
            <div className="sh-line">
              <p>{batch.seen.size} in this report. Add a different clip of the same two openings.</p>
              <button
                className="text-btn"
                onClick={() => {
                  fail('')
                  go('result')
                }}
              >
                Back to counts <ArrowRight />
              </button>
            </div>
          )}
          <ChooseClip
            start={nextSample}
            key={batch?.id ?? 'start'}
            choose={(v) => void choose(v)}
            source={batch?.source}
          />
          {!batch && !portable && <SavedVisits />}
        </>
      ) : step === 'tune' && scan ? (
        <SelectTimes
          entry={scan}
          indices={indices}
          set={set}
          pins={pins}
          firstPins={firstPins}
          confirmed={checkedShelf}
          confirm={acceptShelf}
          mark={(p) => {
            acceptShelf(false)
            mark(p)
          }}
          done={() => void review()}
          discard={discard}
        />
      ) : step === 'review' && prepared ? (
        <ReviewFrames
          pack={prepared.pack}
          sample={scan?.source === 'sample'}
          data={batch}
          back={() => {
            keep(null)
            fail('')
            go('tune')
          }}
          record={record}
        />
      ) : (step === 'look' || step === 'hand') && batch?.seen ? (
        <VisitRecheck
          part={step}
          data={batch}
          close={() => go('result')}
          replace={(next) => {
            update(next)
            setCorrection(step)
            leave(true)
            go('result')
          }}
        />
      ) : step === 'result' && batch ? (
        <Finish
          data={batch}
          more={() => go('begin')}
          corrected={corrected}
          recheck={(part) => {
            setCorrection(null)
            go(part)
          }}
          lock={() => update({ ...batch, seen: null })}
          leave={leave}
          dirty={dirty}
          reset={() => (dirty ? ask({ next: reset, clip: false }) : reset())}
        />
      ) : null}
      {confirm && (
        <Confirm
          title={confirm.clip ? 'Close this clip?' : 'Leave this report?'}
          explain={
            confirm.clip
              ? 'The current pictures and unsaved marks will be dropped.'
              : 'Any unfinished visit and counts you have not saved will be lost.'
          }
          action={confirm.clip ? 'Close clip' : 'Discard report'}
          onClose={() => ask(null)}
          onAccept={async () => {
            confirm.next()
          }}
        />
      )}
    </div>
  )
}
