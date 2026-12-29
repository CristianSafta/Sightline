import { useEffect, useState } from 'react'
import { ArrowRight, Download, EyeOff, Images, MousePointerClick, Columns2 } from 'lucide-react'
import { api, explain } from './api'
import { Spinner, Notice } from './kit'
import { OpenCounts } from './OpenCounts'
import type { Diagnostics } from './Bias'
import { percent } from './utils'
import { downloadJson } from './portable'
import { combine, rollup, trace, photoView, viewQuery, type Matrix, type StudyCounts } from './survey'
import { shelfHeat } from './shelfHeat'
import './retail.css'

const models = { astra: 'Astra · Codex', gaze: 'Gaze-LLE' }
const ids = ['A1', 'A2', 'A3', 'B1', 'B2', 'B3', 'Outside bay', 'Unknown']
const showRate = (n: number, d: number) => percent(d ? n / d : null, 1)
const diff = (d: number) => (d > 0 ? '+' : '') + d

function Trace({
  matrix,
  selected,
  reverse,
  flip,
}: {
  matrix: Matrix
  selected: number
  reverse: boolean
  flip: (value: boolean) => void
}) {
  const isUnknown = selected === 7
  const incoming = !reverse || isUnknown
  const { correct, called, expected, total, bySource } = trace(matrix, selected, incoming)
  const label = ids[selected]
  const peak = Math.max(1, ...bySource)
  return (
    <section className="panel survey-trace">
      <div className="section-top wrap">
        <h2>{isUnknown ? 'Withheld answers' : label + ' · Check the count'}</h2>
        {!isUnknown && <span className="badge">{diff(called - expected)} vs reference</span>}
      </div>
      <div className="switcher" role="group" aria-label="Trace direction">
        <button aria-pressed={incoming} onClick={() => flip(false)}>
          {called} {isUnknown ? 'withheld' : called === 1 ? 'estimate' : 'estimates'}
        </button>
        <button aria-pressed={!incoming} disabled={isUnknown} onClick={() => flip(true)}>
          {expected} {expected === 1 ? 'target' : 'targets'}
        </button>
      </div>

      <div aria-live="polite" aria-atomic="true">
        <p>
          {isUnknown ? (
            total ? (
              'The bars show the targets in photos without an answer.'
            ) : (
              'The method answered every photo in this set.'
            )
          ) : !total ? (
            'There are no ' + (incoming ? 'assignments' : 'reference targets') + ' here.'
          ) : incoming ? (
            <>
              <b>
                {correct} of {called}
              </b>{' '}
              matched. See the reference for each estimate.
            </>
          ) : (
            <>
              <b>
                {expected - correct} of {expected}
              </b>{' '}
              {expected - correct === 1 ? 'was' : 'were'} missed. See the estimates for these targets.
            </>
          )}
        </p>
        <div className="survey-bars">
          {bySource.map((v, i) => (
            <div className={i === selected ? 'exact' : ''} key={i}>
              <span>{ids[i]}</span>
              <div>
                <i style={{ width: percent(v / peak, 3) }} />
              </div>
              <b>{v}</b>
              <span>{showRate(v, total)}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

export function ScoreBars({
  all,
  labels,
}: {
  all: {
    hits: number
    wrong: number
    unknown: number
    skipped?: number
    n: number
    falseShelf: number
    offTargets: number
  }[]
  labels: string[]
}) {
  const includeSkipped = all.some((arm) => (arm.skipped ?? 0) > 0)
  return (
    <>
      <div className="survey-key">
        <span>Correct</span>
        <span>Wrong</span>
        <span>Withheld</span>
        {includeSkipped && <span>Skipped</span>}
      </div>
      <div className="survey-stacks">
        {all.map((arm, i) => (
          <div key={i}>
            <h3>{labels[i]}</h3>
            <div
              className="survey-bar"
              role="img"
              aria-label={
                arm.hits +
                ' correct, ' +
                arm.wrong +
                ' wrong, ' +
                arm.unknown +
                ' withheld' +
                (includeSkipped ? ', ' + (arm.skipped ?? 0) + ' skipped' : '')
              }
            >
              {[arm.hits, arm.wrong, arm.unknown, ...(includeSkipped ? [arm.skipped ?? 0] : [])].map(
                (n, j) => (
                  <i key={j} style={{ width: percent(n / arm.n, 3) }}>
                    {n >= 3 || n / arm.n >= 0.05 ? n : ''}
                  </i>
                ),
              )}
            </div>
            <span>
              {arm.falseShelf} / {arm.offTargets} false shelf calls
            </span>
          </div>
        ))}
      </div>
    </>
  )
}

function Handoff({ survey }: { survey: StudyCounts }) {
  const arms = ['original', 'survey', 'local'] as const
  const labels = { original: 'Astra · benchmark', survey: 'Astra · app prompt', local: 'Gaze-LLE · app' }
  const all = arms.map((arm) => rollup(combine(survey.confusion.map((r) => r[arm]))))
  const interval = survey.scores.difference_vs_original.answered.interval
  return (
    <section className="panel survey-handoff">
      <div className="section-top wrap">
        <h2>What changed in the photo survey?</h2>
        <a href="#/photos/rows" className="text-btn">
          Compare two rows <ArrowRight />
        </a>
      </div>
      <p>
        On the same {all[0].n} photographs, Astra made {all[0].wrong - all[1].wrong} fewer mistakes but
        gave {all[0].hits - all[1].hits} fewer correct answers with the survey workflow. The prompt,
        image preparation and number of photos per reader changed together.
      </p>

      <ScoreBars all={all} labels={arms.map((key) => labels[key])} />
      <details>
        <summary>How this comparison works</summary>
        <p>
          The same 60 images are also in the 512-photo benchmark. Both reads used the same marked head
          and six zones. The survey used one fresh reader per marked PNG. The app’s Gaze-LLE received the
          re-encoded photo and head directly. The answer-rate difference for Astra was{' '}
          {(((all[1].answered - all[0].answered) * 100) / all[0].n).toFixed(1)} percentage points. Its
          95% interval ran from {(100 * interval[0]).toFixed(1)} to {(100 * interval[1]).toFixed(1)}{' '}
          points across 10,000 participant resamples.
        </p>
        <p>
          A correct answer names the exact zone or correctly says outside. False shelf calls count all
          zone choices on outside targets. Unknown answers add no hits. These are offline readings and
          include no paid API measurements.
        </p>
      </details>
    </section>
  )
}

type Props = { create: () => void; query: URLSearchParams; replaceView: (next: string) => void }
function Retail({
  data,
  survey,
  create,
  query,
  replaceView,
}: { data: Diagnostics; survey: StudyCounts } & Props) {
  const current = photoView(query)
  const { subset, which, view, selected, reverse } = current
  const update = (patch: Partial<typeof current>) => replaceView(viewQuery({ ...current, ...patch }))
  const pick = (zone: number) => update({ selected: zone })
  const arm =
    which === 'astra'
      ? subset === 'survey'
        ? 'survey'
        : 'original'
      : subset === 'survey'
        ? 'local'
        : 'original_local'
  const matrix =
    subset === 'full'
      ? data.full.confusion.zone[which].slice(0, 7)
      : combine(survey.confusion.filter((_, i) => view === -1 || view === i).map((row) => row[arm]))
  const m = rollup(matrix)
  const titles = { full: 'All 512', survey: '60 · Photo survey', pilot: '60 · Benchmark' }
  const peak = Math.max(1, ...m.predicted.slice(0, 6))
  const shots = Array.from({ length: 6 }, (_, i) => i)
  const source =
    which === 'astra'
      ? subset === 'survey'
        ? 'GPT-6.3 Astra · Codex · one photo per reader'
        : 'GPT-6.3 Astra · Codex · benchmark prompt'
      : subset !== 'survey'
        ? 'Gaze-LLE · CPU · original photo'
        : 'Gaze-LLE · Intel GPU · survey photo'
  const exportStudy = () =>
    downloadJson(
      {
        dataset: 'GOO-Real',
        scope: titles[subset],
        camera: subset === 'full' || view === -1 ? 'both' : view,
        method: source,
        photos: m.n,
        unit: 'photographs',
        rows: ids.slice(0, 7),
        columns: ids,
        reference_by_estimate: matrix,
        counts: m,
      },
      'sightline-retail-' + subset + '-' + which + '.json',
    )
  return (
    <>
      <header className="workspace-top">
        <div>
          <div className="title-line wrap">
            <h1>Photo surveys</h1>
            <span className="badge">GOO-Real study</span>
          </div>
          <p>
            30 participants · Staged photographs ·{' '}
            <a className="text-btn" href="#/photos/sample">
              Explore 8 synthetic photos <ArrowRight />
            </a>
          </p>
        </div>

        <div className="inline wrap">
          <OpenCounts />
          <a className="btn" href="#/photos/compare">
            <Columns2 />
            Compare surveys
          </a>
          <a href="#/photos/blind" className="btn">
            <EyeOff />
            Try a blind read
          </a>
          <button onClick={create} className="btn primary">
            <Images />
            New photo survey
          </button>
        </div>
      </header>
      <div className="survey-filters">
        <div className="switcher" role="group" aria-label="Photo workflow">
          {(['full', 'pilot', 'survey'] as const).map((k) => (
            <button key={k} aria-pressed={subset === k} onClick={() => update({ subset: k })}>
              {titles[k]}
            </button>
          ))}
        </div>
        {subset !== 'full' && (
          <select
            aria-label="Camera"
            value={view}
            onChange={(e) => update({ view: Number(e.target.value) })}
          >
            <option value={-1}>Both cameras</option>
            <option value={0}>Camera 0</option>
            <option value={1}>Camera 1</option>
          </select>
        )}
        <div className="switcher" role="group" aria-label="Photo estimator">
          {(['astra', 'gaze'] as const).map((k) => (
            <button key={k} aria-pressed={which === k} onClick={() => update({ which: k })}>
              {models[k]}
            </button>
          ))}
        </div>
      </div>
      <div className="survey-grid">
        <section className="panel survey-map">
          <div className="section-top">
            <h2>Where did the looks go?</h2>
            <button className="text-btn" onClick={exportStudy}>
              <Download /> Study matrix JSON
            </button>
          </div>
          <p>
            {m.n} photos · {source}
          </p>
          <div className="survey-parts">
            {[m.shelf, m.off, m.unknown].map((n, i) => {
              const inner = (
                <>
                  <span>{['On shelf', 'Outside bay', 'Unknown'][i]}</span>
                  <b>{n}</b>
                  <small>{showRate(n, m.n)}</small>
                </>
              )
              return !i ? (
                <div key={i}>{inner}</div>
              ) : (
                <button key={i} aria-pressed={selected === i + 5} onClick={() => pick(i + 5)}>
                  {inner}
                </button>
              )
            })}
          </div>

          <div className="survey-tiles">
            {shots.map((i) => {
              const n = m.predicted[i]
              return (
                <button
                  key={ids[i]}
                  aria-label={ids[i] + ', ' + n + ' photos, ' + showRate(n, m.n)}
                  aria-pressed={selected === i}
                  onClick={() => pick(i)}
                  style={shelfHeat(n / peak)}
                >
                  <span>{ids[i]}</span>
                  <b>{n}</b>
                  <small>{showRate(n, m.n)}</small>
                </button>
              )
            })}
          </div>
          <div className="survey-hint">
            <MousePointerClick />
            <span>
              Pick a zone, outside or unknown. Each photo counts once. Darker cells have more assignments
              in this view.
            </span>
          </div>
        </section>
        <Trace
          selected={selected}
          matrix={matrix}
          reverse={reverse}
          flip={(value) => update({ reverse: value })}
        />
      </div>
      <Handoff survey={survey} />
      <footer className="study-footer">
        <p>
          The targets were instructed. These counts cannot establish viewing time, preference or sales.
          Only aggregate results are shown here.
        </p>
        <a href="#/photos/examples" className="text-btn">
          Inspect 12 synthetic examples <ArrowRight />
        </a>
      </footer>
    </>
  )
}
export function SurveyReport({ create, query, replaceView }: Props) {
  const [data, set] = useState<[Diagnostics, StudyCounts]>()
  const [error, fail] = useState('')
  useEffect(() => {
    const c = new AbortController()
    Promise.all([
      api<Diagnostics>('/api/diagnostics', 'GET', undefined, c.signal),
      api<StudyCounts>('/api/survey-study', 'GET', undefined, c.signal),
    ])
      .then(set)
      .catch((e) => {
        if (!c.signal.aborted) fail(explain(e))
      })
    return () => c.abort()
  }, [])
  return (
    <main className="page examples photo-dashboard">
      {data ? (
        <Retail
          data={data[0]}
          survey={data[1]}
          create={create}
          query={query}
          replaceView={replaceView}
        />
      ) : error ? (
        <>
          <Notice tone="error">{error}</Notice>
          <div className="inline wrap">
            <OpenCounts />
            <button className="btn" onClick={create}>
              New photo survey
            </button>
          </div>
        </>
      ) : (
        <Spinner label="Reading photo counts…" />
      )}
    </main>
  )
}
