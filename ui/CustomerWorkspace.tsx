import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  Check,
  CircleHelp,
  Download,
  Plus,
  RotateCcw,
  Save,
  ScanEye,
  Hand,
} from 'lucide-react'
import { api, explain } from './api'
import { Confirm, Notice, Spinner } from './kit'
import { movieFor, type Episode } from './customer'
import study from '../docs/customer.json'
import { downloadVisitCounts, VisitTotals, SavedVisits } from './CustomerReports'
import { portable } from './portable'
import { OpenAIButton } from './OpenAISettings'
import { VisitPackets } from './VisitPackets'
import { Decisions, ReviewPictures } from './ReviewPictures'
import { VisitRecheck } from './VisitRecheck'
import { ItemEvidence } from './ItemEvidence'
import { itemReady, needsSupport, type Support } from './itemSupport'
import { ApproveVisit, AstraResult } from './AstraVisitPanel'
import { automaticVisit, type AutomaticVisit } from './astraVisit'
import { practiceReplies } from './visitArchive'
import { useDraftGuard } from './useDraftGuard'
import { spaced } from './trackVideo'
import {
  exactFrames,
  prepareGuides,
  prepareVisit,
  readVisitReplies,
  rememberVisit,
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
  type Rater,
  type SavedTable,
  type Visit,
  type VisitDraft,
} from './visitReport'
import { ChooseClip, SelectTimes, NextExample, type Input, type Scan, type Marked } from './VisitSetup'

type Prepared = { pack: VisitGuide; strip: Proposal }
type CheckPart = 'look' | 'hand'
type Step = 'begin' | 'approve' | 'automatic' | 'tune' | 'review' | 'result' | CheckPart
function revealVisit() {
  const main = document.querySelector('.vw-main')
  if (main && (main.getBoundingClientRect().top < 0 || innerWidth < 841))
    main.scrollIntoView({ block: 'start' })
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
        {data.reader === 'astra' ? (
          <p>
            This report covers one automatically located shelf pair. Only the labels and report details
            are retained when you save.
          </p>
        ) : data.seen ? (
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
        {data.reader !== 'astra' && data.seen && data.seen.size < 1000 && (
          <button className="btn primary" onClick={more}>
            <Plus /> Add another visit
          </button>
        )}
        {data.reader !== 'astra' && data.seen && (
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

export function CustomerWorkspace({
  start,
  sample,
  astra,
  detector,
}: {
  start: Episode
  sample: boolean
  astra: boolean
  detector: boolean
}) {
  const [step, go] = useState<Step>('begin')
  const [scan, put] = useState<Scan | null>(null)
  const [indices, set] = useState<number[]>([])
  const [pins, mark] = useState<Marked>({})
  const [prepared, keep] = useState<Prepared | null>(null)
  const [automatic, setAutomatic] = useState<AutomaticVisit | null>(null)
  const [phase, setPhase] = useState('')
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
    setAutomatic(null)
    setPhase('')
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
    fail(phase ? 'Stopped waiting. A request already sent may finish and use API credits.' : '')
    setPhase('')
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
      go(input.source === 'local' && astra && !batch ? 'approve' : 'tune')
    } catch (e) {
      if (!c.signal.aborted) fail(explain(e))
    } finally {
      if (!c.signal.aborted) {
        show(null)
        run.current = null
      }
    }
  }
  async function analyze(detail: boolean, revision: number) {
    if (
      !astra ||
      portable ||
      !scan ||
      batch ||
      scan.source !== 'local' ||
      run.current ||
      step !== 'approve'
    )
      return
    const c = new AbortController()
    run.current = c
    fail('')
    show(-2)
    try {
      const result = await automaticVisit(scan.strip, c.signal, setPhase, revision, detector && detail)
      c.signal.throwIfAborted()
      set(result.indices)
      mark(result.pins ?? {})
      setAutomatic(result)
      go('automatic')
    } catch (e) {
      if (!c.signal.aborted)
        fail(explain(e) + ' Check API usage before trying again. You can still review locally.')
    } finally {
      if (!c.signal.aborted) {
        run.current = null
        setPhase('')
        show(null)
      }
    }
  }
  function manual() {
    setAutomatic(null)
    fail('')
    go('tune')
  }
  function countAutomatic(look: Visit['look']) {
    if (!scan || !automatic || batch) return
    const { reach, item } = automatic.answer
    update(addVisit(null, 'local', 'astra', scan.strip.key, { look, reach, item }))
    leave(true)
    dispose()
    go('result')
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
    if (!astra && !pending && step === 'approve') go('tune')
  }, [astra, pending, step])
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
      {!pending && !portable && step === 'tune' && scan?.source === 'local' && !batch && (
        <div className="oa-clip">
          {astra ? (
            <button
              className="text-btn"
              onClick={() => {
                fail('')
                go('approve')
              }}
            >
              <ScanEye /> Use Astra on this clip
            </button>
          ) : (
            <OpenAIButton />
          )}
          <span>Automatically select five moments and label this visit.</span>
        </div>
      )}
      {pending ? (
        <div className="sh-sheet vw-busy" role="status">
          <Spinner />
          <h2>
            {phase ||
              (progress === -1 ? 'Checking the five selected pictures…' : 'Finding possible moments…')}
          </h2>
          {progress !== null && progress >= 0 && (
            <progress aria-label="Sampling clip" value={progress} max={1} />
          )}
          <p>
            {phase
              ? 'An API request already sent can still incur charges if you cancel.'
              : 'Keep this tab visible while Sightline samples the video locally.'}
          </p>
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
          {batch?.source === 'sample' ? (
            <NextExample start={nextSample} choose={choose} />
          ) : (
            <ChooseClip astra={astra && !batch} adding={!!batch} choose={choose} />
          )}
          {!batch && !portable && <SavedVisits />}
        </>
      ) : step === 'approve' && scan ? (
        <ApproveVisit
          strip={scan.strip}
          manual={manual}
          close={discard}
          detector={detector}
          run={analyze}
        />
      ) : step === 'automatic' && automatic ? (
        <AstraResult
          result={automatic}
          canCheck={astra && detector}
          manual={manual}
          close={discard}
          count={countAutomatic}
        />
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
