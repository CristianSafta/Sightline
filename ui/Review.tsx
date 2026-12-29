import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { AlertTriangle, ArrowRight, Check, ChevronLeft, ChevronRight, EyeOff, Undo2 } from 'lucide-react'
import {
  api,
  explain,
  type Study,
  type Run,
  studyUrl,
  runName,
  isFrameReview,
  isVideoReview,
} from './api'
import { Dialog, Notice, Spinner } from './kit'
import { useDraftGuard } from './useDraftGuard'
import { CueImport, canImportCues, type CueDraft } from './CueImport'
import { Player, usePlayer } from './Player'
import { DwellTable, Resolution } from './Report'
import { portable } from './portable'
import {
  clock,
  focusWindow,
  keyColor,
  middle,
  percent,
  rangeText,
  refName,
  runTitle,
  unscoredShelfTime,
  seconds,
  zoneName,
} from './utils'

export function Review({
  study,
  close,
  update,
  initial,
}: {
  study: Study
  close: () => void
  update: (s: Study) => void
  initial: number
}) {
  const fixed = study.reference_kind === 'scripted'
  const [initialReview] = useState(() => ({ values: study.reference, revision: study.revision }))
  const [labels, setLabels] = useState([...initialReview.values])
  const stale = study.revision !== initialReview.revision
  const [auto, setAuto] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [discard, setDiscard] = useState<{ resume?: () => void }>()
  const keepEditing = useRef<HTMLButtonElement>(null)
  const returnFocus = useRef<HTMLElement | null>(null)
  const [draft, setDraft] = useState<CueDraft>()
  const [confirmed, confirm] = useState(false)
  const [history, setHistory] = useState<{ index: number; value: string | null }[]>([])
  const controls = usePlayer(study, middle(study.windows[initial]))
  const ix = focusWindow(study, controls.time)
  const choices = [...Object.keys(study.polygons), 'off', 'unknown']
  const count = labels.filter(Boolean).length
  const changed = labels.some((l, i) => l !== initialReview.values[i])
  const askDiscard = (resume?: () => void) => {
    if (busy) return
    if (!discard && document.activeElement instanceof HTMLElement)
      returnFocus.current = document.activeElement
    controls.video.current?.pause()
    setDiscard({ resume })
  }
  useDraftGuard(changed, askDiscard)
  useLayoutEffect(() => {
    if (discard) keepEditing.current?.focus({ preventScroll: true })
    else {
      returnFocus.current?.focus({ preventScroll: true })
      returnFocus.current = null
    }
  }, [discard])
  const cueEligible = canImportCues(study)
  const savedCue = study.cue_review
  const cueStale = !!draft && !cueEligible
  const allowed = (value: string | null) =>
    !draft || value === 'unknown' || value === draft.review.values[ix]
  const apply = (next?: CueDraft) => {
    setError('')
    setHistory([])
    setDraft(next)
    setLabels(next ? [...next.review.values] : [...initialReview.values])
    confirm(false)
    controls.jump(next?.review.conflicts[0] ?? 0)
  }
  const select = (value: string | null) => {
    if (fixed || busy || !allowed(value)) return
    if (draft && labels[ix] !== value) confirm(false)
    setHistory((h) => [...h, { index: ix, value: labels[ix] }])
    setLabels(labels.map((l, i) => (i === ix ? value : l)))
    if (auto && ix < labels.length - 1) controls.jump(ix + 1)
    else controls.jump(ix)
  }
  const undo = () => {
    if (busy) return
    const previous = history.at(-1)
    if (previous) {
      if (draft) confirm(false)
      setHistory(history.slice(0, -1))
      setLabels(labels.map((l, i) => (i === previous.index ? previous.value : l)))
      controls.jump(previous.index)
    }
  }
  const save = async () => {
    if (busy || stale || cueStale || (draft && !confirmed)) return
    setBusy(true)
    try {
      update(
        await api<Study>(studyUrl(study.id) + (draft ? '/reference/cues' : '/reference'), 'PUT', {
          ...(draft ? { ...draft.files, confirmed } : {}),
          values: labels,
          revision: initialReview.revision,
        }),
      )
      close()
    } catch (e) {
      setError(explain(e))
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.metaKey || e.altKey || e.ctrlKey || discard || e.repeat || busy) return
      if (/^[1-9]$/.test(e.key) && choices[+e.key - 1]) select(choices[+e.key - 1])
      if (e.key.toLowerCase() === 'o') select('off')
      if (e.key.toLowerCase() === 'u') select('unknown')
      if (e.key.toLowerCase() === 'z') undo()
      if (e.key === 'Backspace') {
        e.preventDefault()
        select(draft ? 'unknown' : null)
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })
  return (
    <Dialog
      title={fixed ? 'Scripted reference' : 'Review without predictions'}
      wide
      close={() => {
        if (busy) return
        if (discard) setDiscard(undefined)
        else if (changed) askDiscard()
        else close()
      }}
    >
      <div className="dialog-body" inert={!!discard}>
        {stale && (
          <Notice tone="warn">
            Another tab saved labels during this review. Your draft is visible here. Close the review and
            reload the page for the latest labels.
          </Notice>
        )}
        {cueStale && !stale && (
          <Notice tone="warn">
            An analysis started during this review. The timed review can no longer be imported.
          </Notice>
        )}
        {savedCue && (
          <p className="cue-history">
            Timed review · {savedCue.cohort} · {savedCue.condition} ·{' '}
            {savedCue.reviews === 2 ? 'Two reviews' : 'One review'} · {savedCue.scorable} scored at
            import.{' '}
            {savedCue.revision !== study.revision || changed
              ? 'Labels have changed since import. The pilot scorer requires the original reviewed labels.'
              : 'Editing labels here will mark this import as changed for pilot scoring.'}
          </p>
        )}
        {!portable && (draft || (cueEligible && !changed)) && (
          <CueImport
            {...{ study, busy, setBusy, draft, confirmed, confirm, apply }}
            fail={setError}
            jump={controls.jump}
            count={labels.filter((v) => v && v !== 'unknown').length}
          />
        )}
        <div className="review-grid">
          <div>
            <Player study={study} controls={controls} review />
            <div className="sample-ribbon">
              {labels.map((id, i) => (
                <button
                  key={i}
                  aria-current={i === ix ? 'step' : undefined}
                  aria-label={clock(study.windows[i][0]) + ' ' + zoneName(study.layout, id)}
                  className={(i === ix ? 'here ' : '') + (id === 'unknown' ? 'unknown' : '')}
                  onClick={() => controls.jump(i)}
                  style={{ backgroundColor: keyColor(id, study.layout) }}
                />
              ))}
            </div>
            <div className="review-summary">
              <span>
                {count} of {labels.length} labelled
              </span>
              {!fixed && count < labels.length && (
                <button className="text-btn" onClick={() => controls.jump(labels.indexOf(null))}>
                  Next unlabelled <ArrowRight size={14} />
                </button>
              )}
            </div>
          </div>
          <div className="review-side">
            <div className="section-top">
              <h3>
                Sample {ix + 1} / {labels.length}
              </h3>
              <span className="inline">
                <button
                  className="icon"
                  disabled={ix === 0}
                  aria-label="Previous interval"
                  onClick={() => controls.jump(ix - 1)}
                >
                  <ChevronLeft />
                </button>
                <button
                  className="icon"
                  disabled={ix === labels.length - 1}
                  aria-label="Next interval"
                  onClick={() => controls.jump(ix + 1)}
                >
                  <ChevronRight />
                </button>
              </span>
            </div>
            <span className="mono muted">{rangeText(study.windows[ix])}</span>
            {fixed ? (
              <>
                <div className="fixed-label">
                  <span className="dot" style={{ background: keyColor(labels[ix], study.layout) }} />
                  <b>{zoneName(study.layout, labels[ix])}</b>
                </div>
                <p>
                  This is the animation’s intended target at {clock(middle(study.windows[ix]), 2)}.
                  Transitions marked unknown are excluded from scoring.
                </p>
                {!portable && (
                  <p>To make your own labels, choose “Copy layout” from the workspace menu.</p>
                )}
              </>
            ) : (
              <>
                <p>
                  {draft ? (
                    ix % 5 === 0 ? (
                      'Movement interval. Leave this half-second unknown.'
                    ) : draft.review.values[ix] === 'unknown' ? (
                      'The review could not confirm this hold. It stays unknown.'
                    ) : (
                      'Keep the reviewed target or mark this half-second unknown.'
                    )
                  ) : (
                    <>Which zone appears to be the target at {clock(middle(study.windows[ix]), 2)}?</>
                  )}
                </p>
                <div className="choices">
                  {choices.map((id, i) => (
                    <button
                      key={id}
                      className={labels[ix] === id ? 'selected' : ''}
                      disabled={busy || !allowed(id)}
                      onClick={() => select(id)}
                      style={{ '--color': keyColor(id, study.layout) } as CSSProperties}
                    >
                      <span className="dot" />
                      {id.length === 2 ? id + ' · ' : ''}
                      {zoneName(study.layout, id)}
                      {(i < 9 || id.length > 2) && (
                        <kbd>{id === 'off' ? 'O' : id === 'unknown' ? 'U' : i + 1}</kbd>
                      )}
                    </button>
                  ))}
                </div>
                <label className="check">
                  <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
                  Advance after each label
                </label>
                <p>
                  Choose unknown if the direction is ambiguous. Use off shelf only for a clear look away.
                </p>
              </>
            )}
          </div>
        </div>
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
          </Notice>
        )}
      </div>
      {discard && (
        <div className="dialog-footer">
          <span className="muted" role="alert">
            Discard unsaved labels?
          </span>
          <button className="btn" ref={keepEditing} onClick={() => setDiscard(undefined)}>
            Keep editing
          </button>
          <button
            className="btn danger"
            onClick={() => {
              close()
              discard.resume?.()
            }}
          >
            Discard
          </button>
        </div>
      )}
      {!fixed && (
        <div className="dialog-footer" style={discard ? { display: 'none' } : undefined}>
          <button className="btn left" disabled={!history.length || busy} onClick={undo}>
            <Undo2 />
            Undo
          </button>
          <button
            className="btn"
            onClick={() => select(draft ? 'unknown' : null)}
            disabled={labels[ix] === (draft ? 'unknown' : null) || busy}
          >
            {draft ? 'Set unknown' : 'Clear label'}
          </button>
          <button
            className="btn primary"
            onClick={save}
            disabled={!changed || busy || stale || cueStale || (!!draft && !confirmed)}
          >
            {busy ? <Spinner /> : <Check />}Save labels
          </button>
        </div>
      )}
    </Dialog>
  )
}

export function QualityDialog({
  study,
  run,
  close,
  go,
  review,
}: {
  study: Study
  run: Run
  close: () => void
  go: (run: Run, index: number) => void
  review: () => void
}) {
  const [selected, choose] = useState(run.id)
  const current = study.runs.find((r) => r.id === selected) ?? run
  const rows = study.runs.filter((r) => r.status === 'done')
  const info = current.result!
  const metrics = current.metrics!
  const duration = study.media.duration_ms
  const cost = typeof info.metadata.cost_usd === 'number' ? info.metadata.cost_usd : null
  const evidenceFor = (m: NonNullable<Run['metrics']>) =>
    m.answered > m.correct ? 'mistakes' : m.scored < study.windows.length ? 'unscored' : 'all'
  const [filter, setFilter] = useState<'all' | 'mistakes' | 'unknown' | 'unscored'>(evidenceFor(metrics))
  const [expanded, setExpanded] = useState(false)
  const items = info.observations
    .map((o, i) => ({ i, o, ref: study.reference[i] }))
    .filter(({ o, ref }) => {
      if (filter === 'all') return true
      if (filter === 'unknown') return o.zone === 'unknown'
      if (filter === 'unscored') return !ref || ref === 'unknown'
      return ref && ref !== 'unknown' && o.zone !== 'unknown' && ref !== o.zone
    })
  return (
    <Dialog title="Model comparison" wide close={close}>
      <div className="dialog-body stack-gap">
        <p>
          {study.title} · {seconds(duration)} · {study.windows.length} observations · {refName(study)}{' '}
          reference
        </p>
        <div className="table-wrap comparison-table">
          <table>
            <thead>
              <tr>
                <th>Analysis</th>
                <th>Accuracy</th>
                <th>Coverage</th>
                <th>On shelf · full clip</th>
                <th>Time error · scored</th>
                <th>Runtime</th>
                <th>Est. cost</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const m = r.metrics!,
                  delta = m.dwell_delta_ms,
                  price = r.result!.metadata.cost_usd
                return (
                  <tr key={r.id} className={current.id === r.id ? 'highlighted' : ''}>
                    <td>
                      <button
                        className="text-btn"
                        aria-pressed={current.id === r.id}
                        onClick={() => {
                          choose(r.id)
                          setFilter(evidenceFor(m))
                        }}
                      >
                        {runTitle(r)}
                      </button>
                    </td>
                    <td data-label="Accuracy">{percent(m.accuracy, 1)}</td>
                    <td data-label="Coverage">{percent(m.coverage, 1)}</td>
                    <td data-label="On shelf · full clip">{seconds(m.on_shelf_ms)}</td>
                    <td data-label="Time error · scored">
                      {delta === null ? '—' : (delta > 0 ? '+' : '') + seconds(delta)}
                    </td>
                    <td data-label="Runtime">{r.elapsed_ms === null ? '—' : seconds(r.elapsed_ms)}</td>
                    <td data-label="Est. cost">
                      {typeof price === 'number'
                        ? '$' + price.toFixed(3)
                        : r.method === 'gaze'
                          ? 'Local'
                          : '—'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <div className="audit">
          <div>
            <h3>Scoring</h3>
            <p>
              Accuracy counts correct zones and clear looks away among answered samples. Coverage is the
              share answered out of all scorable samples. Time error compares only scorable shelf time
              with the reference. The full-clip total includes {seconds(unscoredShelfTime(metrics), 2)}{' '}
              from unscored samples.
            </p>
          </div>
          <div>
            <h3>{runName(current)}</h3>
            {metrics.scored > 0 ? (
              <p>
                {metrics.correct} correct of {metrics.answered} answered.{' '}
                {metrics.scored - metrics.answered} abstentions.{' '}
                {metrics.away
                  ? metrics.false_shelf +
                    ' false shelf assignments in ' +
                    metrics.away +
                    ' off-shelf samples.'
                  : 'No off-shelf examples to score.'}{' '}
                {study.windows.length - metrics.scored} samples lack a clear reference.
              </p>
            ) : (
              <p>No scorable labels. Add a reference to measure this run.</p>
            )}
            <button className="text-btn" onClick={review}>
              <EyeOff />
              {study.reference_kind === 'scripted' ? 'Inspect reference' : 'Label without predictions'}
            </button>
          </div>
        </div>
        <Resolution metrics={metrics} />
        <details>
          <summary>Time by target and reference</summary>
          <DwellTable study={study} run={current} />
          <p>
            Scored time includes only intervals with a clear reference. Time differences are calculated
            on these same intervals.
          </p>
        </details>
        {study.reference_kind === 'review' && (
          <Notice>
            {study.first_enqueue_revision == null ||
            study.first_enqueue_revision < 0 ||
            current.reference_revision_at_enqueue == null
              ? 'This study has no record of when its labels were set relative to the first run.'
              : study.first_enqueue_revision !== study.revision ||
                  current.reference_revision_at_enqueue !== study.revision
                ? 'Labels changed after the first analysis was requested. Scores use the current review and are for exploration.'
                : current.reference_complete_at_enqueue
                  ? 'Labels were complete before the first request in this study. Other copies or earlier viewing are outside this record.'
                  : 'Labels were incomplete at the first request. Finish review before the first run to take part in a blind evaluation.'}
          </Notice>
        )}
        {study.reference_kind === 'scripted' && (
          <Notice>
            These labels describe an animated shopper’s intended targets. They help test the pipeline.
            Results on real retail images are in Benchmark.
          </Notice>
        )}
        {isFrameReview(current) && (
          <Notice>
            GPT-6.3 Astra in Codex read the guide and full frames sampled at 4 fps without reference
            labels. The model name comes from the session. There is no native video API receipt, measured
            cost or runtime.
          </Notice>
        )}
        {isVideoReview(current) && (
          <Notice>
            GPT-6.3 Astra in Codex inspected the silent video and guide using Video Understanding. The
            reader logged {String(info.metadata.reported_frames)} distinct timestamps at 4 fps. These
            notes come from the review session. There is no paid API receipt, cost or runtime
            measurement.
          </Notice>
        )}
        {current.method === 'manual' && !isFrameReview(current) && !isVideoReview(current) && (
          <Notice tone="warn">
            This is a pasted answer. The provider and frame coverage are unverified.
          </Notice>
        )}
        {current.method === 'gaze' && typeof info.metadata.tracked_samples === 'number' && (
          <p>
            {info.metadata.tracking === 'detector' ? 'Head detector' : 'Optical flow'} returned a box in{' '}
            {info.metadata.tracked_samples} of {study.windows.length} samples. Check the Tracking overlay
            for drift or switches between people.
          </p>
        )}
        {cost !== null && (
          <p>
            Estimated tokens cost ${cost.toFixed(4)} · ${((cost * 60000) / duration).toFixed(4)} per clip
            minute. Check actual provider billing separately.
          </p>
        )}
        <div className="section-top wrap">
          <h3>Sample evidence</h3>
          <div className="switcher evidence-switcher">
            <button onClick={() => setFilter('mistakes')} aria-pressed={filter === 'mistakes'}>
              Mismatches
            </button>
            <button onClick={() => setFilter('unknown')} aria-pressed={filter === 'unknown'}>
              Unknown
            </button>
            <button onClick={() => setFilter('unscored')} aria-pressed={filter === 'unscored'}>
              Unscored
            </button>
            <button onClick={() => setFilter('all')} aria-pressed={filter === 'all'}>
              All
            </button>
          </div>
        </div>
        {items.length ? (
          <div className="table-wrap evidence">
            <table>
              <thead>
                <tr>
                  <th>Window</th>
                  <th>Estimate</th>
                  <th>Reference</th>
                  <th>Evidence</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {items.map(({ i, o, ref }) => (
                  <tr key={i}>
                    <td>
                      <button className="text-btn mono" onClick={() => go(current, i)}>
                        {rangeText(study.windows[i])}
                      </button>
                    </td>
                    <td data-label="Estimate">{zoneName(study.layout, o.zone)}</td>
                    <td data-label="Reference">{zoneName(study.layout, ref)}</td>
                    <td className="reason">{o.reason}</td>
                    <td>
                      <button
                        className="icon"
                        aria-label={'Jump to sample ' + (i + 1)}
                        onClick={() => go(current, i)}
                      >
                        <ArrowRight />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No samples match this filter.</p>
        )}
        <details open={expanded} onToggle={(e) => setExpanded(e.currentTarget.open)}>
          <summary>Run details and reproducibility</summary>
          {current.bundled === 1 && (
            <p>
              <AlertTriangle size={14} /> Packaged sample. Runtime reflects the computer that generated
              it.
            </p>
          )}
          <pre>
            {JSON.stringify(
              {
                model: info.model,
                version: info.version,
                clip: study.media.digest,
                layout: study.id,
                reference_revision: study.revision,
                ...info.metadata,
              },
              null,
              2,
            )}
          </pre>
        </details>
      </div>
    </Dialog>
  )
}
