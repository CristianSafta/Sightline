import { useEffect, useRef, useState } from 'react'
import { Check, CheckCircle2, Circle, Expand, ScanFace, ShieldCheck } from 'lucide-react'
import { explain, type Layout } from './api'
import { Dialog, Notice, Spinner } from './kit'
import { Editor } from './Calibration'
import type { PhotoItem, PhotoResult, Shot } from './photo'
import { photoCount } from './PhotoReports'
import {
  editedCard,
  openReviewedPhoto,
  processHead,
  reviewTargets,
  scanHead,
  scannedItems,
  type Candidate,
  type GroupMethod,
  type HeadCard,
} from './headBatch'
import './headReview.css'

type Props = {
  items: PhotoItem[]
  layout: Layout
  frame: Pick<Shot, 'width' | 'height'>
  expected?: Pick<PhotoResult, 'model' | 'version'>
  checking: boolean
  method: GroupMethod
  close: (items: PhotoItem[], review: boolean) => void
}

function AdjustHead({
  card,
  layout,
  item,
  close,
  accept,
}: {
  card: HeadCard
  layout: Layout
  item: PhotoItem
  close: () => void
  accept: (head: Candidate) => void
}) {
  const [shot, preview] = useState<Shot>()
  const [head, move] = useState('head' in card ? card.head : undefined)
  const [error, fail] = useState('')
  const [working, toggle] = useState(false)
  useEffect(() => {
    let gone = false
    openReviewedPhoto(item, card)
      .then((s) => {
        if (!gone) preview(s)
      })
      .catch((e) => {
        if (!gone) fail(explain(e))
      })
    return () => {
      gone = true
    }
  }, [item, card])
  async function confirm() {
    if (!shot || !head || working) return
    toggle(true)
    try {
      accept(await editedCard(card.index, shot, { ...layout, head }))
    } catch (e) {
      fail(explain(e))
      toggle(false)
    }
  }
  return (
    <Dialog
      title={'Photo ' + (card.index + 1) + ' · Check head'}
      wide
      className="head-adjust"
      close={() => {
        if (!working) close()
      }}
    >
      <div className="dialog-body stack-gap">
        {shot ? (
          <>
            <p>Check the shelf and fit the orange box around one whole head. Include the hair.</p>
            <Editor
              source={'data:image/jpeg;base64,' + shot.image}
              media={shot}
              layout={{ ...layout, head: head ?? layout.head }}
              mode="head"
              lockGrid
              readOnly={working}
              changeMode={() => {}}
              setLayout={(l) => move(l.head)}
            />
          </>
        ) : (
          !error && <Spinner label="Opening photo…" />
        )}
        {error && <Notice tone="error">{error}</Notice>}
      </div>
      <div className="dialog-footer">
        <button className="btn" disabled={working} onClick={close}>
          Cancel
        </button>
        <button className="btn primary" disabled={!shot || !head || working} onClick={confirm}>
          <Check /> Confirm shelf and head
        </button>
      </div>
    </Dialog>
  )
}

type Job = { ctrl: AbortController; stop: boolean; type: 'scan' | 'apply' }
const editable = (c: HeadCard) => 'head' in c || c.canDraw
const completed = (item: PhotoItem) => !!item.queued || !!item.result

/** Work through one input at a time. Each successful local result is retained on stop. */
export function HeadReview({ items, layout, frame, method, checking, expected, close }: Props) {
  const [targets] = useState(() => reviewTargets(items))
  const [cards, setCards] = useState<HeadCard[]>([])
  const [approved, mark] = useState<Set<number>>(new Set())
  const [records, setRecords] = useState(items)
  const [active, work] = useState<'scan' | 'apply' | null>('scan')
  const [stopping, stop] = useState(false)
  const [editing, edit] = useState<HeadCard>()
  const [leaving, ask] = useState(false)
  const [error, fail] = useState('')
  const job = useRef<Job | null>(null)
  const manual = method === 'manual'
  const finished = targets.filter((i) => completed(records[i])).length
  const pending = targets.length - cards.length
  const unavailable = cards.filter((c) => !('head' in c)).length
  const remaining = cards.length - unavailable - approved.size - finished
  const begin = (type: Job['type']) => {
    const task = { ctrl: new AbortController(), type, stop: false }
    job.current = task
    work(type)
    fail('')
    stop(false)
    return task
  }
  function end(task: Job) {
    if (job.current === task) {
      job.current = null
      work(null)
      stop(false)
    }
  }
  function pause() {
    if (!job.current) return
    job.current.stop = true
    stop(true)
  }
  function choose(index: number, include: boolean) {
    mark((prev) => {
      const next = new Set(prev)
      if (include) next.add(index)
      else next.delete(index)
      return next
    })
  }
  async function scan() {
    if (job.current) return
    const task = begin('scan')
    const signal = task.ctrl.signal
    const previous = cards.slice()
    let index = -1
    try {
      while (previous.length < targets.length && !task.stop) {
        index = targets[previous.length]
        const card = await scanHead({ items: records, index, frame, layout, previous, signal })
        signal.throwIfAborted()
        previous.push(card)
        // Append without overwriting an operator correction made while scanning.
        setCards((list) => [...list, card])
      }
    } catch (e) {
      if (!signal.aborted) fail('Photo ' + (index + 1) + ' · ' + explain(e))
    } finally {
      end(task)
    }
  }
  useEffect(() => {
    void scan()
    return () => {
      job.current?.ctrl.abort()
      job.current = null
    }
  }, [])
  function back() {
    if (leaving) {
      ask(false)
      return
    }
    if (job.current?.type === 'apply') {
      pause()
      return
    }
    if (approved.size) {
      ask(true)
      return
    }
    close(scannedItems(records, cards), false)
  }
  async function apply() {
    if (job.current || !approved.size || editing || leaving) return
    const task = begin('apply')
    const signal = task.ctrl.signal
    let current = scannedItems(records, cards)
    let index = -1
    try {
      for (const card of cards) {
        if (!('head' in card) || !approved.has(card.index)) continue
        if (task.stop) return
        index = card.index
        current = await processHead({ card, items: current, layout, method, signal, expected })
        signal.throwIfAborted()
        setRecords(current)
        choose(card.index, false)
      }
      if (!task.stop) close(current, true)
    } catch (e) {
      if (!signal.aborted) fail('Photo ' + (index + 1) + ' · ' + explain(e))
    } finally {
      end(task)
    }
  }
  const phase =
    active === 'apply'
      ? manual
        ? 'Preparing guides'
        : 'Estimating locally'
      : active === 'scan'
        ? 'Finding heads'
        : pending
          ? 'Scan stopped'
          : 'Scan complete'
  const go = () => close(scannedItems(records, cards), false)
  return (
    <>
      <Dialog title="Review heads locally" wide className="head-review" close={back}>
        <div className="dialog-body stack-gap">
          <div className="heads-intro">
            <div>
              <h3>Check the shelf and one head in each picture</h3>
              <p>
                Choose a picture to confirm both marks. Enlarge it to adjust the box. Leave uncertain
                pictures unchecked to review later.
              </p>
            </div>
            <span>
              <ShieldCheck /> {manual ? 'Guide preparation' : 'Gaze-LLE'} · This device
            </span>
          </div>
          <div className="heads-progress">
            <b>{phase}</b>
            <progress aria-label="Photos checked for heads" value={cards.length} max={targets.length} />
            <span>
              {cards.length} of {targets.length} scanned
            </span>
          </div>
          {items.length !== targets.length && (
            <p className="tiny">
              Scanning the remaining {photoCount(targets.length)}. Drafts, previous work and known
              exclusions stay as they are.
            </p>
          )}
          <div className="head-cards">
            {cards.map((c) => {
              const id = c.index
              const done = completed(records[id])
              const checked = approved.has(id)
              return (
                <div key={id} className={'head-card' + (done ? ' ready' : checked ? ' marked' : '')}>
                  {'head' in c ? (
                    <button
                      disabled={active === 'apply' || done}
                      className="head-approve"
                      aria-label={'Confirm shelf and head in photo ' + (id + 1)}
                      aria-pressed={checked || done}
                      onClick={() => choose(id, !checked)}
                    >
                      <img
                        src={c.preview}
                        alt={'Shelf and head in photo ' + (id + 1) + ' with enlarged crop'}
                        loading="lazy"
                        draggable={false}
                      />
                      <span>
                        {done || checked ? <CheckCircle2 /> : <Circle />}
                        <b>Photo {id + 1}</b>
                        <small>
                          {done
                            ? manual
                              ? 'Queued'
                              : 'Analysed'
                            : checked
                              ? 'Confirmed'
                              : c.original
                                ? 'Your box'
                                : 'Suggested'}
                        </small>
                      </span>
                    </button>
                  ) : (
                    <div className="head-omission">
                      <ScanFace />
                      <b>Photo {id + 1}</b>
                      <span>{c.reason}</span>
                    </div>
                  )}
                  {editable(c) && !done && (
                    <button
                      className="head-edit icon"
                      disabled={active === 'apply'}
                      title={'head' in c ? 'Enlarge and adjust' : 'Mark one head'}
                      aria-label={
                        ('head' in c ? 'Adjust head in photo ' : 'Mark head in photo ') + (id + 1)
                      }
                      onClick={() => edit(c)}
                    >
                      <Expand />
                    </button>
                  )}
                </div>
              )
            })}
          </div>
          {!cards.length && active === 'scan' && <Spinner label="Looking for the first head…" />}
          {checking && <p>Targets stay hidden. This check keeps each first estimate.</p>}
        </div>
        <div className="dialog-footer">
          {error && (
            <Notice tone="error">
              {error} {finished > 0 && 'Completed work is kept.'}
            </Notice>
          )}
          <div className="heads-count" role="status" aria-live="polite">
            <b>{approved.size} confirmed</b>
            <span>
              {remaining} unchecked{unavailable > 0 ? ' · ' + unavailable + ' set aside' : ''}
              {finished > 0 ? ' · ' + finished + ' ' + (manual ? 'queued' : 'analysed') : ''}
            </span>
          </div>
          {active !== 'apply' && (
            <button className="btn" onClick={back}>
              Back to photos
            </button>
          )}
          {active ? (
            <button className="btn" disabled={stopping} onClick={pause}>
              <Spinner />
              {stopping
                ? 'Stopping after this photo…'
                : active === 'scan'
                  ? 'Pause scan'
                  : 'Stop after this photo'}
            </button>
          ) : (
            <>
              {pending > 0 && (
                <button className="btn" onClick={scan}>
                  Resume scan
                </button>
              )}
              {finished > 0 && !approved.size ? (
                <button
                  className="btn primary"
                  onClick={() => close(scannedItems(records, cards), true)}
                >
                  {manual ? 'Open batch' : checking ? 'Review check' : 'Review counts'}
                </button>
              ) : (
                <button className="btn primary" disabled={!approved.size} onClick={apply}>
                  {manual
                    ? 'Queue ' + (approved.size === 1 ? '1 guide' : approved.size + ' guides')
                    : 'Run ' + photoCount(approved.size) + ' locally'}
                </button>
              )}
            </>
          )}
        </div>
      </Dialog>
      {editing && (
        <AdjustHead
          card={editing}
          layout={layout}
          item={items[editing.index]}
          close={() => edit(undefined)}
          accept={(value) => {
            setCards((list) => list.map((c) => (c.index === value.index ? value : c)))
            choose(value.index, true)
            edit(undefined)
          }}
        />
      )}
      {leaving && (
        <Dialog title="Leave this review?" close={() => ask(false)}>
          <div className="dialog-body">
            <p>
              Leaving clears {approved.size} unused{' '}
              {approved.size === 1 ? 'confirmation' : 'confirmations'}. Adjusted boxes, completed guides
              and estimates stay in the survey.
            </p>
          </div>
          <div className="dialog-footer">
            <button className="btn" onClick={() => ask(false)}>
              Keep reviewing
            </button>
            <button className="btn danger" onClick={go}>
              Leave review
            </button>
          </div>
        </Dialog>
      )}
    </>
  )
}
