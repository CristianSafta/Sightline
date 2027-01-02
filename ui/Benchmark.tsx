import { useEffect, useState } from 'react'
import { ArrowUpRight, ChevronDown, FlaskConical } from 'lucide-react'
import { api, explain } from './api'
import { Notice, Spinner } from './kit'
import { shelfHeat } from './shelfHeat'
import { percent } from './utils'
import { Bias, type Diagnostics } from './Bias'
import { Paired, type Pilot, type Full } from './Paired'
import { Transfer, type TransferReport } from './Transfer'
import { downloadJson } from './portable'
import retail from '../docs/page-retail.json'

type Grid = {
  rows: number
  cols: number
  accuracy: number
  coverage: number
  correct: number
  answered: number
  accuracy_ci: number[]
  positive_accuracy: number
  positive_answered: number
  positive_count: number
  false_shelf_rate: number
  false_shelf_count: number
  control_accuracy: number
  confusion: { labels: string[]; matrix: number[][] }
}
type Data = {
  dataset: string
  model: string
  split: string
  shard: number
  images: number
  subjects: number
  cameras: number
  setup: string
  median_ms: number
  p95_ms: number
  threshold: number
  grids: Grid[]
  sweep: { threshold: number; accuracy: number | null; coverage: number }[]
}
const title = (g: Grid) => g.rows + ' × ' + g.cols
function Breakdown({ data: archived }: { data: Data }) {
  const [local, setLocal] = useState<'gaze' | 'page'>('gaze')
  const data: Data = local === 'gaze' ? archived : retail.local
  const [selected, select] = useState(
    Math.max(
      0,
      data.grids.findIndex((g) => g.rows === 2 && g.cols === 3),
    ),
  )
  const g = data.grids[selected]
  const [threshold, change] = useState(
    Math.max(
      0,
      data.sweep.findIndex((s) => s.threshold === data.threshold),
    ),
  )
  const p = data.sweep[threshold]
  return (
    <>
      <div className="benchmark-lead">
        <div className="panel">
          <div className="section-top wrap">
            <h2>How much detail holds up?</h2>
            <div className="switcher" role="group" aria-label="Diagnostics model">
              <button aria-pressed={local === 'gaze'} onClick={() => setLocal('gaze')}>
                Gaze-LLE
              </button>
              <button aria-pressed={local === 'page'} onClick={() => setLocal('page')}>
                PaGE
              </button>
            </div>
          </div>
          <p>
            Choose a shelf grid to check {data.model} exact target accuracy. “Off shelf” is a valid
            answer for all grids.
          </p>
          <div className="legend">
            <span>
              <i />
              Model
            </span>
            <span>
              <i />
              Head box baseline
            </span>
          </div>
          <div className="resolution">
            {data.grids.map((row, i) => (
              <button
                className={i === selected ? 'chosen' : ''}
                key={title(row)}
                onClick={() => select(i)}
                aria-pressed={selected === i}
              >
                <span
                  className="mini-grid"
                  style={{ gridTemplateColumns: 'repeat(' + row.cols + ',1fr)' }}
                >
                  {Array.from({ length: row.rows * row.cols }, (_, n) => (
                    <span key={n} />
                  ))}
                </span>
                <b>{title(row)}</b>
                <span className="paired-bars">
                  <span>
                    <i style={{ width: percent(row.accuracy, 3) }} />
                  </span>
                  <span>
                    <i style={{ width: percent(row.control_accuracy, 3) }} />
                  </span>
                </span>
                <span className="bar-label">
                  <b>{percent(row.accuracy, 1)}</b>
                  <small>{percent(row.control_accuracy, 1)}</small>
                </span>
              </button>
            ))}
          </div>
        </div>
        <section className="panel result-panel">
          <div className="section-top">
            <h2>{title(g)} grid</h2>
            <span className="badge">{g.rows * g.cols} zones</span>
          </div>
          <div className="big-figure">
            <b>{percent(g.accuracy, 1)}</b>
            <span>accuracy on answered images</span>
          </div>
          <p>
            {g.correct} correct out of {g.answered} answers. 95% interval {percent(g.accuracy_ci[0], 1)}{' '}
            to {percent(g.accuracy_ci[1], 1)}.
          </p>
          <dl>
            <dt>Coverage</dt>
            <dd>{percent(g.coverage, 1)}</dd>
            <dt>On-shelf accuracy</dt>
            <dd>{percent(g.positive_accuracy, 1)}</dd>
            <dt>On-shelf images answered</dt>
            <dd>
              {g.positive_answered} / {g.positive_count}
            </dd>
            <dt>False shelf assignments</dt>
            <dd>
              {g.false_shelf_count} / {data.images - g.positive_count}
            </dd>
          </dl>
          <p>
            On-shelf accuracy isolates the harder question. When the reference target was on this bay,
            which region did the model pick?
          </p>
        </section>
      </div>
      <div className="panel matrix">
        <div className="section-top wrap">
          <h2 id="matrix-heading">Where the model gets confused</h2>
          <label className="select-box">
            <select aria-label="Grid size" value={selected} onChange={(e) => select(+e.target.value)}>
              {data.grids.map((r, i) => (
                <option value={i} key={title(r)}>
                  {title(r)} grid
                </option>
              ))}
            </select>
            <ChevronDown size={14} />
          </label>
        </div>
        <p id="matrix-guide">
          Rows show the reference target. Columns show model predictions. Darker cells contain a larger
          share of each row.
        </p>
        <div
          className="table-wrap"
          role="region"
          aria-labelledby="matrix-heading"
          aria-describedby="matrix-guide"
          tabIndex={0}
        >
          <table aria-label={title(g) + ' grid predictions by reference target'}>
            <thead>
              <tr>
                <th scope="col">Target ↓</th>
                {g.confusion.labels.map((label) => (
                  <th key={label} scope="col">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {g.confusion.matrix.map((values, r) => {
                const total = values.reduce((a, b) => a + b, 0)
                return (
                  <tr key={r}>
                    <th scope="row">{g.confusion.labels[r]}</th>
                    {values.map((v, c) => {
                      const intensity = v / (total || 1)
                      return (
                        <td
                          key={c}
                          title={v + ' / ' + total + ' images'}
                          aria-label={v + ' of ' + total + ' images'}
                          style={
                            r === c && v
                              ? shelfHeat(intensity)
                              : { backgroundColor: 'rgba(226,128,38,' + intensity + ')' }
                          }
                        >
                          {v || '·'}
                        </td>
                      )
                    })}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
      <div className="benchmark-lead">
        <section className="panel sensitivity">
          <h2>When to withhold an estimate</h2>
          <p>
            Explore a stricter evidence threshold on the fixed 2 × 3 grid. The score ranks evidence
            strength. It is uncalibrated.
          </p>
          <div className="quality-pair">
            <div>
              <span>Accuracy</span>
              <b>{percent(p.accuracy, 1)}</b>
            </div>
            <div>
              <span>Coverage</span>
              <b>{percent(p.coverage, 1)}</b>
            </div>
          </div>
          <input
            aria-label="Evidence threshold"
            aria-valuetext={String(p.threshold)}
            type="range"
            min={0}
            max={data.sweep.length - 1}
            value={threshold}
            onChange={(e) => change(+e.target.value)}
          />
          <div className="section-top">
            <span>
              Threshold <b>{p.threshold}</b>
            </span>
            <button
              className="text-btn"
              onClick={() =>
                change(
                  Math.max(
                    0,
                    data.sweep.findIndex((s) => s.threshold === data.threshold),
                  ),
                )
              }
            >
              Reset to {data.threshold}
            </button>
          </div>
          <p>
            These are precomputed comparisons. Changing the chart leaves analysis settings unchanged.
          </p>
        </section>
        <section className="panel method-note">
          <h2>Experiment notes</h2>
          <p>{data.setup}</p>
          <p>
            Across all {data.images} photos, the mean distance from the raw predicted point to the target
            was {retail.mean_distance.gaze.toFixed(3)} for Gaze-LLE and{' '}
            {retail.mean_distance.page.toFixed(3)} for PaGE. We scale both axes to 0–1 and include weak
            estimates here. Smaller distances mean closer predictions. Astra selected a zone, so it has
            no point distance in this test.
          </p>
          <p>
            The baseline votes among the 15 nearest annotated head boxes from other participants in the
            same camera view. Both methods are scored on the same answered images.
          </p>
          <p>
            Median inference {Math.round(data.median_ms)} ms per image. The 95th percentile was{' '}
            {Math.round(data.p95_ms)} ms.{' '}
            {local === 'gaze'
              ? 'Three CPU threads ran alongside a rendering job.'
              : `Measured on ${retail.device}.`}{' '}
            The two runs had different workloads. These timings do not measure relative speed.
          </p>
          <a
            className="text-btn"
            href="https://github.com/upeee/GOO-GAZE2021"
            target="_blank"
            rel="noreferrer"
          >
            Dataset and paper <ArrowUpRight />
          </a>
          <button className="text-btn" onClick={() => downloadJson(data, local + '-results.json')}>
            Download results <ArrowUpRight />
          </button>
        </section>
      </div>
    </>
  )
}
export function Benchmark() {
  const [data, set] = useState<Data>()
  const [pilot, setPilot] = useState<Pilot>()
  const [full, setFull] = useState<Full | null>(null)
  const [details, setDetails] = useState<Diagnostics | null>(null)
  const [moving, setMoving] = useState<TransferReport>()
  const [movingError, issue] = useState('')
  const [tab, choose] = useState<'paired' | 'bias' | 'local' | 'moving'>('paired')
  useEffect(() => {
    if (tab !== 'moving' || moving) return
    const ctrl = new AbortController()
    issue('')
    api<TransferReport>('/api/transfer', 'GET', undefined, ctrl.signal)
      .then(setMoving)
      .catch((e) => {
        if (!ctrl.signal.aborted) issue(explain(e))
      })
    return () => ctrl.abort()
  }, [tab, moving])
  const [error, failed] = useState('')
  useEffect(() => {
    Promise.all([
      api<Data>('/api/benchmark'),
      api<Pilot>('/api/paired'),
      api<Full>('/api/full-comparison'),
      api<Diagnostics>('/api/diagnostics'),
    ])
      .then(([data, paired, full, details]) => {
        set(data)
        setPilot(paired)
        setFull(full)
        setDetails(details)
      })
      .catch((e) => failed(explain(e)))
  }, [])
  return (
    <main className="page benchmark">
      <header className="workspace-top">
        <div>
          <h1>Retail benchmark</h1>
          {tab === 'moving' ? (
            <p>
              Retail Gaze
              {moving && (
                <>
                  {' '}
                  · {moving.tracking.audit.sessions} sequences · {moving.tracking.audit.subjects}{' '}
                  participants
                </>
              )}
            </p>
          ) : (
            data && (
              <p>
                {data.dataset} · {data.images} images · {data.subjects} participants · {data.cameras}{' '}
                cameras
              </p>
            )
          )}
          <a className="text-btn" href="#/actions?study=motion">
            Compare Astra on shopper actions →
          </a>
        </div>
        <div className="switcher bench-tabs" role="group" aria-label="Evaluation type">
          <button aria-pressed={tab === 'paired'} onClick={() => choose('paired')}>
            <FlaskConical />
            Model comparison
          </button>
          <button aria-pressed={tab === 'bias'} onClick={() => choose('bias')}>
            Shelf bias
          </button>
          <button aria-pressed={tab === 'moving'} onClick={() => choose('moving')}>
            Moving shoppers
          </button>
          <button aria-pressed={tab === 'local'} onClick={() => choose('local')}>
            Local diagnostics
          </button>
        </div>
      </header>
      {tab === 'moving' ? (
        movingError ? (
          <Notice>{movingError}</Notice>
        ) : moving ? (
          <Transfer data={moving} />
        ) : (
          <Spinner label="Reading sequence study…" />
        )
      ) : error ? (
        <Notice>{error}</Notice>
      ) : data && pilot && details ? (
        tab === 'paired' ? (
          <Paired pilot={pilot} complete={full} details={details} />
        ) : tab === 'bias' ? (
          <Bias report={details} />
        ) : (
          <Breakdown data={data} />
        )
      ) : (
        <Spinner label="Reading measurements…" />
      )}
    </main>
  )
}
