import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import {
  ArrowRight,
  ArrowDown,
  Box,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Database,
  Download,
  Film,
  Images,
  ScanEye,
  PackageOpen,
  RotateCcw,
} from 'lucide-react'
import { api, explain } from './api'
import { PhotoSpatial } from './SpatialDialog'
import { MarkedFrame, PhotoStrip, type PhotoData } from './PhotoStudy'
import { OpenCounts } from './OpenCounts'
import { downloadTotals } from './PhotoReports'
import { Dialog, Notice, Spinner } from './kit'
import { asset, downloadJson } from './portable'
import { shelfHeat } from './shelfHeat'
import { clock, percent } from './utils'
import {
  matchesGroup,
  sampleCounts,
  sources,
  titleFor,
  type Source,
  type RowResults,
  type SampleStudy,
  type BatchResults,
} from './sampleCounts'
import { SampleBatch } from './SampleBatch'
import { CameraStudy } from './CameraStudy'
import { ConfirmationStudy } from './ConfirmationStudy'
import './replay.css'
import './photoReplay.css'

type Props = { query: URLSearchParams; replaceView: (q: string) => void; create: () => void }
type Study = SampleStudy

// Keep tab order in step with the single-column layout on small screens.
const compact = () => window.matchMedia('(max-width: 860px)')
function subscribeLayout(update: () => void) {
  const query = compact()
  query.addEventListener('change', update)
  return () => query.removeEventListener('change', update)
}

function RunRecord({
  record,
  close,
  open,
}: {
  record: BatchResults
  close: () => void
  open: (i: number) => void
}) {
  const { posts, matched, report } = record.replay
  const bytes = new TextEncoder().encode(JSON.stringify(report, null, 2)).length
  const label = (s: string) =>
    s === 'A1' ? 'Upper' : s === 'B1' ? 'Lower' : s === 'off' ? 'Outside' : 'Unknown'
  return (
    <Dialog title="Installed batch check" className="shelf-report replay-record" close={close}>
      <div className="dialog-body stack-gap">
        <div>
          <h3>One guide per reader</h3>
          <p>
            Auki QR Lab found the shelf corners. A local detector suggested {posts['suggest-head']} head
            boxes. Each marked image went to a separate {record.reader} reader. The app accepted their
            first replies as unverified JSON.
          </p>
        </div>
        <div>
          <h3>Replies in arrival order</h3>
          <p>
            We reversed the order to check that each answer still reached the right photo. Select a row
            to inspect it.
          </p>
        </div>
        <div className="replay-ledger">
          <div>
            <span>Received</span>
            <span>Photo</span>
            <span>Answer</span>
            <span>Target</span>
          </div>
          {matched.map((id, place) => {
            const index = record.cases.findIndex((x) => x.id === id)
            const entry = record.cases[index]
            return (
              <button
                key={id}
                onClick={() => open(index)}
                aria-label={'Inspect batch photo ' + (index + 1)}
              >
                <span>{place + 1}</span>
                <span>{index + 1}</span>
                <span>{label(entry.zone)}</span>
                <span>{entry.target === 'unknown' ? 'Transition' : label(entry.target)}</span>
              </button>
            )
          })}
        </div>
        <div>
          <h3>One report, no survey photos</h3>
          <p>
            The stored report counted {report.on_shelf} on the shelf, {report.off} outside and{' '}
            {report.unknown} unknown. A new server and browser exported the same {bytes} bytes. This copy
            keeps the installed app’s original method label. The dashboard and practice downloads have
            their own labels.
          </p>
          <button
            className="text-btn"
            onClick={() => downloadJson(report, 'sightline-original-counts.json')}
          >
            <Download /> Original counts JSON
          </button>
          <small className="record-digest">
            SHA-256 <code>{record.replay.counts_sha256}</code>
          </small>
        </div>
      </div>
      <div className="dialog-footer">
        <button className="btn" onClick={close}>
          Done
        </button>
        <button
          className="btn primary"
          onClick={() => downloadJson(record, 'sightline-synthetic-check.json')}
        >
          <Download />
          Run record JSON
        </button>
      </div>
    </Dialog>
  )
}

function Dashboard({ study, query, replaceView, create }: Props & { study: Study }) {
  const browser = useRef<HTMLElement>(null)
  const cameras = useRef<HTMLElement>(null)
  const [batch, loadBatch] = useState(false)
  const [toolsOpen, setToolsOpen] = useState(false)
  const mobile = useSyncExternalStore(subscribeLayout, () => compact().matches)
  const calibration = query.get('study') === 'scale'
  const openCalibration = (visible: boolean) => {
    const params = new URLSearchParams(query)
    if (visible) params.set('study', 'scale')
    else params.delete('study')
    replaceView(params.toString())
  }
  const [record, readRecord] = useState(false)
  const selected = query.get('method')
  const method: Source =
    selected === 'cells' || selected === 'gaze' || selected === 'rows' ? selected : 'batch'
  const data = useMemo(
    () =>
      Object.fromEntries(
        (Object.keys(sources) as Source[]).map((s) => [s, sampleCounts(study, s)]),
      ) as Record<Source, ReturnType<typeof sampleCounts>>,
    [study],
  )
  const { frames, layout, report: r, correct, missed, withheld, transitions } = data[method]
  const requested = query.get('group') ?? ''
  const group = frames.some((f) => matchesGroup(f.result.zone, requested)) ? requested : ''
  const indices = frames.flatMap((f, i) => (matchesGroup(f.result.zone, group) ? [i] : []))
  const p = Number(query.get('photo')) - 1
  const index = indices.includes(p) ? p : indices[0]
  const at = indices.indexOf(index)
  const selectedFrame = frames[index]
  const { source: shot, result, target, status } = selectedFrame
  const forZone = (id: string) => titleFor(layout, id)
  const short = (id: string) =>
    layout.cols === 1 && (id === 'A1' || id === 'B1')
      ? id === 'A1'
        ? 'Upper'
        : 'Lower'
      : id === 'off'
        ? 'Outside'
        : id
  const reader = method === 'gaze' ? 'Gaze-LLE' : 'Astra'
  const saved = method === 'gaze' ? 'Saved Gaze-LLE estimates' : 'Saved Astra reviews in Codex'
  const details = method === 'batch' ? 'No live model calls' : 'Reference marks'
  const savedMethod = sources[method] + (layout.cols === 1 ? ' · Codex replay' : ' · Reference marks')
  const video = shot.video.zone
  const videoAnswer =
    video === 'unknown'
      ? 'Withheld'
      : video === 'off'
        ? 'Outside'
        : (video.startsWith('A') ? 'Upper' : 'Lower') + ' (' + video + ')'
  const verdict = [
    target === 'unknown' ? 'Transition' : 'Target ' + short(target),
    reader + (result.zone === 'unknown' ? ' withheld' : ' chose ' + short(result.zone)),
  ].join(' · ')
  const show = (i: number, filter = group, mode = method) => {
    const params = new URLSearchParams()
    if (mode !== 'batch') params.set('method', mode)
    if (filter) params.set('group', filter)
    params.set('photo', String(i + 1))
    replaceView(params.toString())
  }
  const revealPhoto = (i: number, filter: string, mode = method) => {
    show(i, filter, mode)
    const panel = browser.current
    const frame = panel?.querySelector('.replay-moment')?.getBoundingClientRect()
    const below = panel?.querySelector('.example-controls')?.getBoundingClientRect().bottom
    if (panel && frame && (frame.top < 0 || (below ?? frame.bottom) > window.innerHeight)) {
      panel.focus({ preventScroll: true })
      panel.scrollIntoView({ block: 'start', behavior: 'instant' })
    }
  }
  const choose = (key: string) => {
    const next = key === group ? '' : key
    const i = next ? frames.findIndex((f) => matchesGroup(f.result.zone, next)) : index
    if (i !== -1) revealPhoto(i, next)
  }
  const next = (step: number) => show(indices[(at + indices.length + step) % indices.length])
  const miss = frames.findIndex((f) => f.status === 'Miss')
  const lowerTarget = layout.cols === 1 ? frames.findIndex((f) => f.target === 'B1') : -1
  const inspectingLower = lowerTarget === index
  const methods = (
    <div className="switcher" role="group" aria-label="Saved estimator">
      {(Object.keys(sources) as Source[]).map((id) => (
        <button key={id} aria-pressed={id === method} onClick={() => show(index, '', id)}>
          {sources[id]}
        </button>
      ))}
    </div>
  )
  const totals: [string, number][] = [
    ['shelf', r.on_shelf],
    ['off', r.off],
    ['unknown', r.unknown],
  ]
  return (
    <>
      <header className="workspace-top">
        <div>
          <div className="title-line wrap">
            <h1>Shelf attention</h1>
            <span className="badge">8 synthetic photos</span>
          </div>
          <p>{mobile ? savedMethod : saved + ' · ' + details}</p>
        </div>
        <button
          className="btn small-btn replay-tools-toggle"
          aria-label="Survey tools"
          aria-expanded={toolsOpen}
          aria-controls="replay-tools"
          onClick={() => setToolsOpen(!toolsOpen)}
        >
          Tools <ChevronDown />
        </button>
        <div className="inline wrap" id="replay-tools">
          <button className="text-btn" onClick={() => readRecord(true)}>
            <Database /> Inspect SQLite run
          </button>
          <OpenCounts />
          <button className="btn" onClick={() => downloadTotals(r)}>
            <Download />
            Counts JSON
          </button>
          <button className="btn" onClick={create}>
            <Images />
            New photo survey
          </button>
          <button className="btn" onClick={() => loadBatch(true)}>
            Replay Astra QR batch <ArrowRight />
          </button>
        </div>
      </header>
      <div className="replay-switch">
        {!mobile && methods}
        <div className="replay-links">
          <button className="btn small-btn replay-calibration" onClick={() => openCalibration(true)}>
            <Box /> Auki calibration
          </button>
          <a href="#/shopper?view=evidence" className="text-btn replay-transfer">
            Attention shifts <ArrowRight />
          </a>
          <a href="#/shopper" className="btn primary replay-domain">
            <ScanEye /> After a look
          </a>
        </div>
      </div>
      <div className="examples-grid replay-columns">
        <section
          className="panel example-browser"
          ref={browser}
          tabIndex={-1}
          aria-label="Selected photo"
        >
          <div className="replay-moment">
            <span
              className={'replay-verdict replay-' + status.toLowerCase()}
              role="status"
              id="photo-verdict"
            >
              {verdict}
            </span>
            <span className="replay-video" id="photo-video">
              Astra video · <b>{videoAnswer}</b>
            </span>
            <a
              className="text-btn"
              aria-describedby="photo-verdict photo-video"
              href={'#/study/demo?at=' + shot.ms + '&run=demo-video&view=tracking'}
            >
              <Film />
              Watch at {clock(shot.ms, 2)}
            </a>
          </div>
          <MarkedFrame photo={shot} layout={layout} estimate={result} show />
          <div className="example-controls">
            <button
              className="icon"
              aria-label="Previous sample photo"
              disabled={indices.length < 2}
              onClick={() => next(-1)}
            >
              <ChevronLeft />
            </button>
            <strong>
              Photo {index + 1}{' '}
              <span>{group ? '· ' + (at + 1) + ' of ' + indices.length + ' matching' : 'of 8'}</span>
            </strong>
            <button
              className="icon"
              aria-label="Next sample photo"
              disabled={indices.length < 2}
              onClick={() => next(1)}
            >
              <ChevronRight />
            </button>
            {group ? (
              <button className="text-btn" onClick={() => choose('')}>
                <RotateCcw />
                Show all 8
              </button>
            ) : lowerTarget >= 0 && !inspectingLower && r.zones[1].count === 0 ? (
              <button
                className="text-btn replay-trace"
                onClick={() => {
                  browser.current?.focus({ preventScroll: true })
                  revealPhoto(lowerTarget, '')
                }}
              >
                <span>{r.zones[0].count} upper · 0 lower</span> Why? <ArrowRight />
              </button>
            ) : null}
          </div>
          {inspectingLower && (
            <div className="replay-paired" role="group" aria-label="Two Astra readings of this photo">
              {(['batch', 'rows'] as const).map((key) => {
                const answer = data[key].frames[index].result.zone
                return (
                  <button
                    key={key}
                    data-current={method === key}
                    aria-pressed={method === key}
                    onClick={() => revealPhoto(index, '', key)}
                  >
                    <span>{key === 'batch' ? 'Detected marks' : 'Reference marks'}</span>
                    <strong>{answer === 'unknown' ? 'Withheld' : titleFor(layout, answer)}</strong>
                  </button>
                )
              })}
            </div>
          )}
          <PhotoStrip
            photos={frames.map((f) => f.source)}
            index={index}
            go={(i) => show(i)}
            matches={(p) => indices.includes(frames.findIndex((f) => f.source === p))}
          />
          {mobile && <div className="replay-switch">{methods}</div>}
          <div className="replay-answer" aria-live="polite">
            <div>
              <small>
                Photo {index + 1} · {reader}
                {inspectingLower && (method === 'batch' ? ' · Detected marks' : ' · Reference marks')}
              </small>
              <h3>{forZone(result.zone)}</h3>
              <p>{result.reason}</p>
            </div>
            <div>
              <small>Scripted target</small>
              <h3>{target === 'unknown' ? 'Transition' : forZone(target)}</h3>
              <span className={'badge replay-' + status.toLowerCase()}>
                {status === 'Transition' ? 'Unscored' : status}
              </span>
            </div>
          </div>
        </section>
        <section className="panel replay-totals">
          <div>
            <h2>Attention by photo</h2>
            <p>
              {method === 'batch'
                ? 'Auki QR Lab located the shelf. Astra estimated which row the shopper looked toward.'
                : 'Choose a count to see the pictures behind it.'}
            </p>
          </div>
          <div className="replay-breakout">
            {totals.map(([id, n]) => (
              <button key={id} disabled={!n} onClick={() => choose(id)} aria-pressed={group === id}>
                <span>{forZone(id)}</span>
                <b>{n}</b>
                <small>{percent(n / r.photos, 1)}</small>
              </button>
            ))}
          </div>
          <div className="totals-meter" aria-hidden="true">
            {totals.map(([label, n]) => (
              <span key={label} style={{ width: percent(n / r.photos, 4) }} />
            ))}
          </div>
          <div className={'replay-grid ' + (layout.cols === 1 ? 'by-row' : 'by-cell')}>
            {r.zones.map((z) => {
              // A zero has no assigned photos to filter. In the scripted two-row
              // example the known target explains it without changing the reader.
              const traceTarget = !z.count && z.id === 'B1' && lowerTarget >= 0
              return (
                <button
                  key={z.id}
                  disabled={!z.count && !traceTarget}
                  onClick={() => (traceTarget ? revealPhoto(lowerTarget, '') : choose(z.id))}
                  aria-label={
                    traceTarget
                      ? 'Lower row, 0 photos. See target in photo ' + (lowerTarget + 1)
                      : undefined
                  }
                  aria-pressed={traceTarget ? undefined : group === z.id}
                  className={traceTarget ? 'replay-zero' : undefined}
                  style={shelfHeat(z.count / r.photos)}
                >
                  <span>
                    {layout.cols === 1 ? z.name : z.id}
                    {traceTarget && (
                      <em>
                        {inspectingLower
                          ? 'Target in photo ' + (lowerTarget + 1)
                          : 'Why zero? See photo ' + (lowerTarget + 1)}{' '}
                        {!inspectingLower && <ArrowRight />}
                      </em>
                    )}
                  </span>
                  <b>{z.count}</b>
                  <small>{percent(z.count / r.photos, 1)}</small>
                </button>
              )
            })}
          </div>
          <div className="replay-score">
            <div className="section-top wrap">
              <h3>Against the script</h3>
              {inspectingLower ? (
                <button
                  className="text-btn"
                  onClick={() => revealPhoto(index, '', method === 'batch' ? 'rows' : 'batch')}
                >
                  {method === 'batch' ? 'Compare reference marks' : 'Compare detected marks'}{' '}
                  <ArrowRight />
                </button>
              ) : miss >= 0 ? (
                <button className="text-btn" onClick={() => revealPhoto(miss, '')}>
                  Show a miss <ArrowRight />
                </button>
              ) : null}
            </div>
            <div>
              <b>{correct} correct</b>
              <b>{missed} wrong</b>
              <b>{withheld} unknown</b>
            </div>
            <p>
              All {r.photos} photos count above. The score excludes {transitions} transitions.
              {inspectingLower && ' Changing marks switches all eight readings.'}
            </p>
          </div>
          <div className="replay-footnote">
            <p>
              {inspectingLower
                ? 'Neither photo reader found the lower row. A separate Astra reader matched the target on video. The grid and head guides also differed.'
                : method === 'batch'
                  ? 'A local detector suggested the heads. Four estimates went to the upper row. Select a count to inspect the photos behind it.'
                  : method === 'rows'
                    ? 'Astra picked the upper row five times. One of those targets was on the lower row.'
                    : method === 'cells'
                      ? 'With six cells, Astra chose outside once and withheld the other seven answers.'
                      : 'The local model chose blood orange twice, outside the bay once and unknown five times.'}
            </p>
            <div className="inline wrap">
              <button
                className="text-btn"
                onClick={() => {
                  cameras.current?.focus({ preventScroll: true })
                  cameras.current?.scrollIntoView({ block: 'start' })
                }}
              >
                Check 78 retail photos <ArrowDown />
              </button>
              <a href="#/photos" className="text-btn">
                512 retail photos <ArrowRight />
              </a>
            </div>
          </div>
        </section>
      </div>
      <section className="panel replay-batch">
        <PackageOpen />
        <div>
          <h2>What survived a restart?</h2>
          <p>
            The installed app matched eight replies in reverse order and saved one report in SQLite. A
            fresh session exported identical counts without the photos or new model calls.
          </p>
        </div>
        <button className="btn" onClick={() => readRecord(true)}>
          View matched replies <ArrowRight />
        </button>
      </section>
      <CameraStudy ref={cameras} reveal={query.get('study') === 'camera'} photo={index + 1} />
      <footer className="replay-context">
        <p>
          The eight animated photos test the workflow. GOO-Real uses staged targets. Neither measures how
          long someone looked or whether they wanted to buy.
        </p>
        <a href="#/actions" className="text-btn">
          Compare a look and a reach <ArrowRight />
        </a>
        <a href="#/actions?study=transfer" className="text-btn">
          Should staff check slot B? <ArrowRight />
        </a>
        <a href="#/photos/compare?example=move" className="text-btn">
          Follow a moved product <ArrowRight />
        </a>
        <a href="#/photos/blind" className="text-btn">
          Try a blind read <ArrowRight />
        </a>
      </footer>
      {batch && <SampleBatch study={study} close={() => loadBatch(false)} />}
      {calibration && (
        <PhotoSpatial
          report={r}
          source="sample"
          frame={{
            src: asset(shot.asset),
            width: 1280,
            height: 720,
            corners: layout.corners,
            calibration: method === 'batch' ? 'qr' : 'reference',
          }}
          close={() => openCalibration(false)}
          showScaleTest
        />
      )}
      {record && (
        <RunRecord
          record={study.batch}
          close={() => readRecord(false)}
          open={(i) => {
            readRecord(false)
            revealPhoto(i, '', 'batch')
          }}
        />
      )}
    </>
  )
}

export function PhotoReplay(props: Props) {
  if (props.query.get('study') === 'agreement') return <ConfirmationStudy {...props} />
  return <Replay {...props} />
}

function Replay(props: Props) {
  const [data, load] = useState<Study>()
  const [problem, fail] = useState('')
  useEffect(() => {
    const ctrl = new AbortController()
    Promise.all([
      api<PhotoData>('/api/photo-study', 'GET', undefined, ctrl.signal),
      api<RowResults>('/api/rows-study', 'GET', undefined, ctrl.signal),
      api<BatchResults>('/api/batch-study', 'GET', undefined, ctrl.signal),
    ])
      .then(([photos, rows, batch]) => {
        if (ctrl.signal.aborted) return
        for (const id of Object.keys(sources) as Source[]) sampleCounts({ photos, rows, batch }, id)
        load({ photos, rows, batch })
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(explain(e))
      })
    return () => ctrl.abort()
  }, [])
  return (
    <main className="page examples replay">
      {problem ? (
        <>
          <Notice tone="error">{problem}</Notice>
          <a href="#/photos" className="text-btn">
            Photo surveys <ArrowRight />
          </a>
        </>
      ) : data ? (
        <Dashboard {...props} study={data} />
      ) : (
        <Spinner label="Opening sample survey…" />
      )}
    </main>
  )
}
