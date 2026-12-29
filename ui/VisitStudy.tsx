import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowRight, Download, Film } from 'lucide-react'
import { api, explain, type Box, type Layout } from './api'
import { type Comparable, type ProductMove, mismatch, productMatch, validateCounts } from './comparison'
import { Notice, Spinner, reveal } from './kit'
import { MarkedFrame } from './PhotoStudy'
import { downloadJson } from './portable'
import { clock } from './utils'
import './visitStudy.css'

type ImageRecord = { ms: number; head: Box }
type Survey = { report: Comparable; choices: string[]; counts_sha256: string }
type Study = {
  record: {
    reader: string
    reports: [Survey, Survey, Survey, Survey]
    inputs: { images: { original: ImageRecord[]; rotated: ImageRecord[] } }
  }
  targets: string[]
  original_rows: string[]
}
export type Trace = {
  pair: [Survey, Survey]
  targets: string[]
  open: (photo: number, overlay?: 'target' | 'estimate') => void
}
const position = (report: Comparable, zone: string, target = false) => {
  if (zone === 'off') return 'Outside'
  if (zone === 'unknown') return target ? 'Transition' : 'Unknown'
  return zone + ' · ' + report.zones.find((z) => z.id === zone)!.name
}
const rowName = (z: string) =>
  ({ A1: 'Upper row', B1: 'Lower row', off: 'Outside', unknown: 'Unknown' })[z]
function inspect(study: Study) {
  const { record, targets, original_rows } = study
  const { original, rotated } = record.inputs.images
  if (
    [...record.reports.map((r) => r.choices), original, rotated, targets, original_rows].some(
      (r) => r.length !== 8,
    )
  )
    throw Error('Missing a survey picture.')
  for (const i of [0, 2]) {
    const a = validateCounts(record.reports[i].report),
      b = validateCounts(record.reports[i + 1].report)
    if (mismatch(a, b) || !productMatch(a, b) || a.photos !== 8 || b.photos !== 8)
      throw Error('Incompatible sample surveys.')
  }
  return study
}

function totals(choices: string[], targets: string[]) {
  const right = choices.filter((z, i) => targets[i] !== 'unknown' && z === targets[i]).length
  const wrong = choices.filter(
    (z, i) => targets[i] !== 'unknown' && z !== targets[i] && z !== 'unknown',
  ).length
  const missing = targets.filter((t, i) => t !== 'unknown' && choices[i] === 'unknown').length
  return right + ' right · ' + wrong + ' wrong · ' + missing + ' unknown'
}

function Scene({
  survey,
  shot,
  index,
  target,
  original,
  mark,
  row,
}: {
  survey: Survey
  shot: ImageRecord
  index: number
  target: string
  original: boolean
  mark: 'estimate' | 'target' | 'none'
  row?: string
}) {
  const { report: r, choices } = survey
  const layout: Layout = {
    head: shot.head,
    corners: r.period.corners,
    rows: r.rows,
    cols: r.cols,
    names: Object.fromEntries(r.zones.map((z) => [z.id, z.name])),
  }
  const zone = choices[index]
  const state =
    target === 'unknown'
      ? 'Transition'
      : zone === 'unknown'
        ? 'Withheld'
        : zone === target
          ? 'Correct'
          : 'Error'
  const asset = (original ? '/api/photo-study/demo/' : '/api/visit-study/') + shot.ms + '.jpg'
  return (
    <section className="visit-side" aria-label={r.period.display + ' layout'}>
      <div className="section-top wrap">
        <h3>
          {original ? 'Earlier' : 'Later'} · {r.period.display}
        </h3>
        <small data-state={state}>{state}</small>
      </div>
      <MarkedFrame
        photo={{ asset, head: shot.head }}
        layout={layout}
        show={mark !== 'none'}
        estimate={{ zone: mark === 'target' ? target : zone }}
      />
      <dl>
        <div>
          <dt>Estimate</dt>
          <dd>{position(r, zone)}</dd>
        </div>
        <div>
          <dt>Script</dt>
          <dd>{position(r, target, true)}</dd>
        </div>
        {row && (
          <div>
            <dt>Two-row run</dt>
            <dd>{rowName(row)}</dd>
          </div>
        )}
      </dl>
    </section>
  )
}

type Origin = { mapDay?: string; mapReader?: string; children: (trace: Trace) => ReactNode }
function Evidence({ study, children, mapDay, mapReader }: Origin & { study: Study }) {
  const mapped = mapDay === 'first' || mapDay === 'moved'
  const manual = mapped && mapReader === 'manual'
  const [local, setLocal] = useState(!manual)
  const [photo, setPhoto] = useState(manual && mapDay === 'moved' ? 6 : 5)
  const [mark, setMark] = useState<'estimate' | 'target' | 'none'>('estimate')
  const frame = useRef<HTMLElement>(null)
  const { record, targets, original_rows } = study
  const [a, b, c, d] = record.reports
  const pair: [Survey, Survey] = local ? [c, d] : [a, b]
  const survey = pair[mapDay === 'first' ? 0 : 1]
  const product = survey.report.zones.find((z) => z.name === 'Blood orange')
  const { original, rotated } = record.inputs.images
  const rowCalls = original_rows.filter((z) => z === 'A1' || z === 'B1').length
  const changed = pair[0].choices.filter((z, i) => z !== pair[1].choices[i]).length
  function open(i: number, overlay: 'target' | 'estimate' = 'estimate') {
    setPhoto(i)
    setMark(overlay)
    reveal(frame.current)
  }
  return (
    <>
      <div className="delta-intro">
        <div>
          <h2>{local ? 'Right count, wrong photo' : 'A row was clearer than a product'}</h2>
          <p>
            {local ? (
              <>
                After the move, Gaze-LLE counted one look at Blood orange. The script also has one.{' '}
                <b>Compare photos 6 and 7</b> to see why they disagree.
              </>
            ) : (
              <>
                On the original shelf, Astra made <b>{rowCalls} row assignments</b> when asked for two
                rows. Asked for six cells, separate readers named no product in either layout.
              </>
            )}
          </p>
        </div>
        <div className="switcher" role="group" aria-label="Survey estimator">
          <button aria-pressed={local} onClick={() => setLocal(true)}>
            Gaze-LLE · local
          </button>
          <button aria-pressed={!local} onClick={() => setLocal(false)}>
            Astra · Codex
          </button>
        </div>
      </div>
      <section
        ref={frame}
        tabIndex={-1}
        className="panel visit-proof"
        aria-label="Same moment in both layouts"
      >
        {mapped && product && (
          <div className="visit-origin">
            <div>
              <b>
                {mapDay === 'first' ? 'June 1' : 'June 2'} · {product.id} · Blood orange ·{' '}
                {product.count} / {survey.report.photos}
              </b>
              <div>
                {product.count === 0
                  ? 'No photos assigned. Inspect the scripted target.'
                  : 'Assigned photos'}
                {(product.count ? survey.choices : targets).map(
                  (id, i) =>
                    id === product.id && (
                      <button
                        key={i}
                        className="text-btn"
                        onClick={() => open(i, product.count ? 'estimate' : 'target')}
                      >
                        Photo {i + 1}
                      </button>
                    ),
                )}
              </div>
            </div>
            <a
              className="text-btn"
              href={
                '#/actions?study=domain&survey=1&layout=' + mapDay + '&reader=' + survey.report.method
              }
            >
              View on map <ArrowRight />
            </a>
          </div>
        )}
        <div className="visit-top">
          <div>
            <b>Photo {photo + 1} of 8</b>
            <small>{clock(original[photo].ms, 2)}</small>
          </div>
          <div className="visit-strip" role="group" aria-label="Matched photos">
            {original.map((shot, i) => (
              <button
                key={shot.ms}
                aria-pressed={i === photo}
                aria-label={'Show photo ' + (i + 1)}
                onClick={() => setPhoto(i)}
              >
                {i + 1}
              </button>
            ))}
          </div>
          <div className="switcher" role="group" aria-label="Photo overlay">
            <button aria-pressed={mark === 'estimate'} onClick={() => setMark('estimate')}>
              Estimate
            </button>
            <button aria-pressed={mark === 'target'} onClick={() => setMark('target')}>
              Script
            </button>
            <button aria-pressed={mark === 'none'} onClick={() => setMark('none')}>
              Photo
            </button>
          </div>
        </div>
        <div
          className="visit-pictures"
          data-focus={mapped ? mapDay : undefined}
          aria-live="polite"
          aria-atomic="true"
        >
          <Scene
            original
            survey={pair[0]}
            shot={original[photo]}
            index={photo}
            target={targets[photo]}
            mark={mark}
            row={local ? undefined : original_rows[photo]}
          />
          <Scene
            original={false}
            survey={pair[1]}
            shot={rotated[photo]}
            index={photo}
            target={targets[photo]}
            mark={mark}
          />
        </div>
        <div className="visit-insight">
          <p>
            {local ? (
              photo === 5 ? (
                <>
                  On the later shelf the script points to <b>Raspberry at A2</b>. The estimate moved to
                  Blood orange at A1.
                </>
              ) : photo === 6 ? (
                <>
                  The script points to <b>Blood orange at A1</b> after the move. Gaze-LLE gave no answer
                  for that photo.
                </>
              ) : targets[photo] === 'unknown' ? (
                'This is a turn between targets. It counts toward the eight photos and is left out of scoring.'
              ) : (
                'The box marks the detected head. Switch between Estimate and Script to check the highlighted cell. Outside and unknown have no cell.'
              )
            ) : (
              <>
                The original two-row and six-cell guides used the same normalized pictures and head
                boxes. Their grids, questions and readers differed.
              </>
            )}
          </p>
          {local ? (
            <button className="text-btn" onClick={() => open(photo === 5 ? 6 : 5)}>
              {photo === 5 ? 'See the missed target · 7' : 'See the wrong call · 6'} <ArrowRight />
            </button>
          ) : (
            <a className="text-btn" href={'#/photos/sample?photo=' + (photo + 1)}>
              Open two-row result <ArrowRight />
            </a>
          )}
        </div>
      </section>
      <div className="visit-caveat">
        <span>
          One animation, two renders · 8 photos each · Fictional dates · No shopper demand measured
        </span>
        <a className="text-btn" href="#/swap">
          <Film /> Watch the shelf swap
        </a>
      </div>
      {children({ pair, targets, open })}
      <details className="panel visit-methods">
        <summary>Check the saved reports and scores</summary>
        <p>
          We sampled the same eight moments and used the same QR shelf setup. A local detector marked
          each head independently. The marks differ slightly in all eight pairs. {changed} of 8 estimates
          changed across layouts. Every photo stayed in the totals. Scores use six stable targets in each
          render.
        </p>
        <div>
          {pair.map(({ report: r, choices, counts_sha256 }, i) => (
            <section key={r.period.display}>
              <h3>
                {r.period.display} · {r.period.start.slice(0, 10)}
              </h3>
              <p>{totals(choices, targets)}</p>
              <button
                className="text-btn"
                onClick={() =>
                  downloadJson(r, 'demo-' + r.method + '-' + r.period.display.toLowerCase() + '.json')
                }
              >
                <Download />
                {i ? 'Later' : 'Earlier'} counts JSON
              </button>
              <small>SHA-256 · {counts_sha256}</small>
            </section>
          ))}
        </div>
        <p>
          {local
            ? 'Gaze-LLE ran locally on the normalized photos with the confirmed head boxes.'
            : 'Each marked picture went to a separate GPT-6.3 Astra reader in Codex. The app accepted their first answers as unverified manual imports.'}{' '}
          We saved counts in SQLite, reopened the library and downloaded the same bytes. The pictures
          shown here are the synthetic source JPEGs. Operator reports retain counts only.
        </p>
        <p className="tiny">
          These surveys deliberately repeat events. Use separate events when comparing your own surveys.
        </p>
        <button
          className="text-btn"
          onClick={() => downloadJson(study, 'sightline-synthetic-visits.json')}
        >
          <Download />
          Both methods, targets and query results
        </button>
      </details>
    </>
  )
}

export function VisitStudy({ children, ...origin }: Origin) {
  const [data, load] = useState<Study>()
  const [error, fail] = useState('')
  useEffect(() => {
    const ctrl = new AbortController()
    api<Study>('/api/visit-study', 'GET', undefined, ctrl.signal)
      .then(inspect)
      .then((s) => {
        if (!ctrl.signal.aborted) load(s)
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(explain(e))
      })
    return () => ctrl.abort()
  }, [])
  if (error) return <Notice tone="error">{error}</Notice>
  if (!data) return <Spinner label="Matching the two layouts…" />
  return (
    <Evidence study={data} {...origin}>
      {children}
    </Evidence>
  )
}

export function VisitTrail({ trace, move }: { trace: Trace; move: ProductMove }) {
  const { pair, targets, open } = trace
  return (
    <div className="visit-trail" role="group" aria-label={'Check photos for ' + move.product}>
      {pair.map(({ report, choices }, i) => {
        const cell = i ? move.to : move.from
        return (
          <div key={i}>
            <b>
              {report.period.display} · {cell}
            </b>
            {[choices, targets].map((items, j) => {
              const matches = items.flatMap((z, k) => (z === cell ? [k] : []))
              const label = j ? 'Script' : 'Counted'
              return (
                <div key={j}>
                  <span>{label}</span>
                  {matches.length === 0
                    ? 'None'
                    : matches.map((k) => (
                        <button
                          className="text-btn"
                          key={k}
                          onClick={() => open(k, j ? 'target' : 'estimate')}
                          aria-label={report.period.display + ' ' + label + ' photo ' + (k + 1)}
                        >
                          Photo {k + 1}
                        </button>
                      ))}
                </div>
              )
            })}
          </div>
        )
      })}
    </div>
  )
}
