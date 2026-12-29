import { useState, useEffect } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Download,
  Grid2X2,
  Images,
  Rows2,
} from 'lucide-react'
import { api, explain } from './api'
import { Notice, Spinner } from './kit'
import { MarkedFrame, PhotoStrip, type PhotoData } from './PhotoStudy'
import { ScoreBars } from './SurveyReport'
import { downloadJson } from './portable'
import { clock } from './utils'
import './rows.css'

const labels = { A1: 'Upper row', B1: 'Lower row', off: 'Outside bay', unknown: 'Unknown' }
type Zone = keyof typeof labels
type Outcome = {
  correct: number
  wrong: number
  withheld: number
  n: number
  false_shelf: number
  off_targets: number
  counts: number[]
  confusion: number[][]
}
type Pair = { collapsed: Outcome; direct: Outcome; changes: number[][] }
type Item = {
  sid: string
  ms: number
  jpeg_sha256: string
  target: Zone
  collapsed: Zone
  direct: Zone
  choice: string
}
type Experiment = {
  synthetic: { photos: Item[]; scores: Pair }
  scores: { all: Pair; camera: Pair[]; change: { interval: number[]; net: number; per_photo: number } }
  local_same: number
}
type Props = {
  query: URLSearchParams
  replaceView: (next: string) => void
  create: () => void
}
const views = ['Both cameras', 'Camera 0', 'Camera 1']
const fmt = (x: number) => (x > 0 ? '+' : '') + (100 * x).toFixed(1)
function bar(a: Outcome) {
  return {
    n: a.n,
    hits: a.correct,
    wrong: a.wrong,
    unknown: a.withheld,
    falseShelf: a.false_shelf,
    offTargets: a.off_targets,
  }
}

function RetailRows({
  study,
  view,
  select,
}: {
  study: Experiment
  view: number
  select: (i: number) => void
}) {
  const { all, camera, change } = study.scores
  const { collapsed, direct, changes } = view < 0 ? all : camera[view]
  const lower = direct.confusion[1][1]
  const [lo, hi] = change.interval
  return (
    <section className="panel survey-handoff row-evidence">
      <div className="section-top wrap">
        <h2>Does it help on retail photos?</h2>
        <div className="switcher" role="group" aria-label="Retail camera">
          {views.map((name, i) => (
            <button key={name} aria-pressed={view === i - 1} onClick={() => select(i - 1)}>
              {name}
            </button>
          ))}
        </div>
      </div>
      <p>
        GOO-Real · {direct.n} staged photos · 30 participants. Both methods get credit for the right row
        or a correct look outside the bay.
      </p>
      <ScoreBars
        all={[bar(collapsed), bar(direct)]}
        labels={['Combine six cells', 'Ask for two rows']}
      />
      <div className="row-notes" aria-live="polite">
        <div>
          <h3>What about the {collapsed.withheld} withheld?</h3>
          <p>
            When asked about rows directly, Astra got <b>{changes[2][0]} right</b>, got {changes[2][1]}{' '}
            wrong and left {changes[2][2]} unanswered.
          </p>
        </div>
        <div>
          <h3>Check the lower row</h3>
          <p>
            Of {direct.counts[1]} lower-row calls, <b>{lower} matched</b> the target and{' '}
            {direct.confusion[2][1]} were actually outside. There were{' '}
            {direct.confusion[1].reduce((a, b) => a + b, 0)} lower-row targets.
          </p>
        </div>
      </div>
      <details>
        <summary>See every change and the uncertainty</summary>
        <div className="changes-grid">
          <div>
            <h3>Six cells to two rows · {views[view + 1]}</h3>
            <table>
              <thead>
                <tr>
                  <th scope="col">First → Then</th>
                  <th scope="col">Correct</th>
                  <th scope="col">Wrong</th>
                  <th scope="col">Withheld</th>
                </tr>
              </thead>
              <tbody>
                {changes.map((counts, i) => (
                  <tr key={i}>
                    <th scope="row">{['Correct', 'Wrong', 'Withheld'][i]}</th>
                    {counts.map((n, k) => (
                      <td key={k}>{n}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              Each photo contributes once. The row gives the result after grouping six cells. The column
              gives the result of asking for two rows.
            </p>
          </div>
          <div>
            <h3>Across both cameras</h3>
            <p>
              The change in correct decisions per picture was {fmt(change.per_photo)} percentage points.
              A 95% interval from 10,000 participant resamples ran from {fmt(lo)} to {fmt(hi)} points.
              The interval does not include reader variability.
            </p>
            <p>
              The grid, answer choices and Codex reader changed together. Both methods used the same
              marked heads and photos. Gaze-LLE receives unmarked pixels. All {study.local_same} local
              checks agreed after grouping, including the 12 synthetic photos.
            </p>
          </div>
        </div>
      </details>
    </section>
  )
}

function Example({
  study,
  source,
  query,
  create,
  replaceView,
}: Props & { study: Experiment; source: PhotoData }) {
  const { photos, layout } = source
  const requested = Number(query.get('photo'))
  const index =
    Number.isInteger(requested) && requested >= 1 && requested <= photos.length ? requested - 1 : 1
  const camera = query.get('camera')
  const view = camera === '0' || camera === '1' ? Number(camera) : -1
  const direct = query.get('grid') !== 'six'
  const update = (next: { photo?: number; camera?: number; rows?: boolean }) => {
    const params = new URLSearchParams()
    const i = next.photo ?? index
    const which = next.camera ?? view
    params.set('photo', String(i + 1))
    if (!(next.rows ?? direct)) params.set('grid', 'six')
    if (which !== -1) params.set('camera', String(which))
    replaceView(params.toString())
  }
  const go = (i: number) => update({ photo: (i + photos.length) % photos.length })
  const shot = photos[index]
  const paired = study.synthetic.photos[index]
  const pick = direct ? paired.direct : paired.collapsed
  const scores = study.synthetic.scores
  const missed = study.synthetic.photos
    .map((v, i) => ({ v, i }))
    .filter(({ v }) => v.target !== 'unknown' && v.direct !== 'unknown' && v.target !== v.direct)
  const miss = missed.find(({ i }) => i > index) ?? missed[0]
  const area = direct ? { ...layout, cols: 1, names: {} } : layout
  const isScored = paired.target !== 'unknown'
  const mismatch = isScored && pick !== 'unknown' && pick !== paired.target
  const status = !isScored ? 'Not scored' : pick === 'unknown' ? 'Withheld' : mismatch ? 'Miss' : 'Match'
  const description = direct
    ? paired.choice.endsWith('.head')
      ? 'The reader used head direction alone.'
      : paired.choice.endsWith('.eyes')
        ? 'The reader cited eye and head direction.'
        : paired.direct === 'off'
          ? 'The reader saw a look away from the display.'
          : 'The reader could not distinguish a target.'
    : shot.photo.reason
  return (
    <>
      <header className="workspace-top">
        <div>
          <div className="title-line wrap">
            <h1>Six cells or two rows?</h1>
            <span className="badge">Grid study</span>
          </div>
          <p>Same photo and head box · Two independent GPT-6.3 Astra reads in Codex</p>
        </div>
        <div className="inline wrap">
          <a className="btn" href="#/photos?set=survey">
            <ArrowLeft />
            Photo surveys
          </a>
          <button className="btn" onClick={() => downloadJson(study, 'sightline-row-check.json')}>
            <Download />
            Study JSON
          </button>
          <button className="btn primary" onClick={create}>
            <Images />
            New photo survey
          </button>
        </div>
      </header>
      <div className="examples-grid">
        <section className="panel example-browser">
          <MarkedFrame
            photo={shot}
            layout={area}
            estimate={direct ? { zone: paired.direct, reason: description } : shot.photo}
            show
          />
          <div className="example-controls">
            <button className="icon" aria-label="Previous example" onClick={() => go(index - 1)}>
              <ChevronLeft />
            </button>
            <strong>
              Photo {index + 1} <span>of {photos.length}</span>
            </strong>
            <button className="icon" aria-label="Next example" onClick={() => go(index + 1)}>
              <ChevronRight />
            </button>
            <span className="row-source">Synthetic · {clock(shot.ms, 2)}</span>
          </div>
          <PhotoStrip photos={photos} index={index} go={go} />
        </section>
        <section className="panel row-result">
          <div>
            <h2>Which row did Astra see?</h2>
            <p>Select a saved answer to see its grid.</p>
          </div>
          <div className="row-methods">
            <button aria-pressed={!direct} onClick={() => update({ rows: false })}>
              <Grid2X2 />
              <span>Combine six cells</span>
              <b>{labels[paired.collapsed]}</b>
            </button>
            <button aria-pressed={direct} onClick={() => update({ rows: true })}>
              <Rows2 />
              <span>Ask for two rows</span>
              <b>{labels[paired.direct]}</b>
            </button>
          </div>
          <div aria-live="polite" aria-atomic="true" className="row-answer">
            <div className="section-top wrap">
              <span className={'badge' + (mismatch ? ' row-miss' : '')}>{status}</span>
              <b>Script · {isScored ? labels[paired.target] : 'Transition'}</b>
            </div>
            <p>{description}</p>
          </div>
          <div className="row-synthetic">
            <h3>All 12 synthetic photos</h3>
            <p>
              Asking for two rows gave {scores.direct.correct} correct answers on {scores.direct.n}{' '}
              scored photos. Every lower-row target was called upper. Two transitions are excluded.
            </p>
            {miss && (
              <button className="text-btn" onClick={() => update({ photo: miss.i, rows: true })}>
                {mismatch ? 'Show another miss' : 'Show a miss'} <ArrowRight />
              </button>
            )}
          </div>
        </section>
      </div>
      <RetailRows study={study} view={view} select={(i) => update({ camera: i })} />
      <footer className="study-footer">
        <p>
          Try 2 rows and 1 column in a survey when you only need shelf height. Validate both rows and
          looks away for your camera.
        </p>
        <a className="text-btn" href="#/photos/sample?study=camera">
          Check 78 photos with detected heads <ArrowRight />
        </a>
      </footer>
    </>
  )
}

export function RowsStudy(props: Props) {
  const [data, set] = useState<[Experiment, PhotoData]>()
  const [error, fail] = useState('')
  useEffect(() => {
    const c = new AbortController()
    Promise.all([
      api<Experiment>('/api/rows-study', 'GET', undefined, c.signal),
      api<PhotoData>('/api/photo-study', 'GET', undefined, c.signal),
    ])
      .then(([study, source]) => {
        const records = study.synthetic.photos
        if (
          records.length !== source.photos.length ||
          records.some(
            (item, i) =>
              item.sid !== source.photos[i].sid ||
              item.ms !== source.photos[i].ms ||
              item.jpeg_sha256 !== source.photos[i].jpeg_sha256,
          )
        )
          throw new Error('These studies use different photos. Reopen a complete build.')
        set([study, source])
      })
      .catch((e) => {
        if (!c.signal.aborted) fail(explain(e))
      })
    return () => c.abort()
  }, [])
  return (
    <main className="page examples rows-study">
      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : data ? (
        <Example {...props} study={data[0]} source={data[1]} />
      ) : (
        <Spinner label="Comparing the same photos…" />
      )}
    </main>
  )
}
