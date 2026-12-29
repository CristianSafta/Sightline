import { type Study, type Run, type Metrics, runName, isFrameReview, isVideoReview } from './api'
import { keyColor, percent, refName, seconds, zoneName } from './utils'
import './report.css'
import { asset } from './portable'

const levels = [
  ['exact', 'Exact zone'],
  ['row', 'Row'],
  ['column', 'Column'],
  ['bay', 'Shelf or away'],
] as const

export function Resolution({ metrics: m }: { metrics: Metrics }) {
  if (!m.answered || !m.resolution) return null
  return (
    <section className="resolution-test">
      <h3>What if we group nearby targets?</h3>
      <div>
        {levels.map(([id, name]) => {
          const ratio = m.resolution[id] / m.answered
          return (
            <div className="resolution-level" key={id}>
              <span>{name}</span>
              <b>{percent(ratio, 1)}</b>
              <div className="bar">
                <span style={{ width: percent(ratio, 3), background: 'var(--blue)' }} />
              </div>
            </div>
          )
        })}
      </div>
      <p>
        Same {m.answered} answered samples, rescored at four levels. A clear look away must still match.
        Unknown predictions stay withheld.
      </p>
    </section>
  )
}

export function DwellTable({ study, run }: { study: Study; run: Run }) {
  const m = run.metrics!
  return (
    <div className="table-wrap dwell-table">
      <table>
        <thead>
          <tr>
            <th>Target</th>
            <th>Full clip</th>
            <th>Share</th>
            {m.scored > 0 && (
              <>
                <th>Scored time</th>
                <th>Reference</th>
                <th>Difference</th>
              </>
            )}
          </tr>
        </thead>
        <tbody>
          {[...Object.keys(study.polygons), 'off', 'unknown'].map((id) => {
            const d = m.durations[id]
            const delta = m.predicted_ms[id] - m.reference_ms[id]
            return (
              <tr key={id}>
                <td>
                  <span className="inline">
                    <span className="dot" style={{ background: keyColor(id, study.layout) }} />
                    {id.length === 2 && <b>{id}</b>}
                    {zoneName(study.layout, id)}
                  </span>
                </td>
                <td>{seconds(d, 2)}</td>
                <td>{percent(d / study.media.duration_ms, 1)}</td>
                {m.scored > 0 && (
                  <>
                    <td>{seconds(m.predicted_ms[id], 2)}</td>
                    <td>{id === 'unknown' ? '—' : seconds(m.reference_ms[id], 2)}</td>
                    <td>{id === 'unknown' ? '—' : (delta > 0 ? '+' : '') + seconds(delta, 2)}</td>
                  </>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export function PrintReport({ study, run }: { study: Study; run: Run }) {
  const m = run.metrics!
  const meta = run.result!.metadata
  const minutes = study.media.duration_ms / 60_000
  const price = typeof meta.cost_usd === 'number' ? meta.cost_usd : null
  return (
    <article className="print-report">
      <header>
        <div className="brand">
          <img alt="" width={29} src={asset('/mark.svg')} />
          Sightline
        </div>
        <span>
          Attention report · {study.id.slice(0, 10)} / {run.id.slice(0, 12)}
        </span>
      </header>
      <h1>{study.title}</h1>
      <p>
        {runName(run)} · {study.media.demo ? 'Synthetic scene' : 'Local clip'} ·{' '}
        {seconds(study.media.duration_ms, 2)} · {study.windows.length} half-second samples including any
        partial final window
      </p>
      <div className="print-totals">
        {[
          ['On shelf', seconds(m.on_shelf_ms, 2)],
          ['Off shelf', seconds(m.durations.off, 2)],
          ['Unknown', seconds(m.durations.unknown, 2)],
          ['Accuracy', percent(m.accuracy, 1)],
          ['Coverage', percent(m.coverage, 1)],
        ].map(([name, value]) => (
          <div key={name}>
            <span>{name}</span>
            <b>{value}</b>
          </div>
        ))}
      </div>
      <DwellTable study={study} run={run} />
      {m.durations.unknown === study.media.duration_ms ? (
        <p>
          All samples are unknown. There is no measured evidence of which products received attention.
          Accuracy is undefined.
        </p>
      ) : m.scored ? (
        <p>
          {refName(study)} reference · {m.correct} correct of {m.answered} answered. Coverage counts{' '}
          {m.answered} answers in {m.scored} scorable intervals. Scored time and differences exclude
          unclear and unlabelled reference intervals.
        </p>
      ) : (
        <p>
          Accuracy and coverage require independent reference labels. This run has no scorable reference.
        </p>
      )}
      <Resolution metrics={m} />
      <section>
        <h3>Run notes</h3>
        <p>
          {run.bundled ? 'Packaged example' : new Date(run.created).toISOString()} · {run.result!.model}{' '}
          · {run.result!.version}
          {run.elapsed_ms !== null && ' · ' + seconds(run.elapsed_ms) + ' runtime'}
          {price !== null &&
            ' · $' +
              price.toFixed(4) +
              ' estimated, $' +
              (price / minutes).toFixed(4) +
              ' per video minute'}
        </p>
        {isFrameReview(run) && (
          <p>
            GPT-6.3 Astra in Codex read sampled images at 4 fps. This run has no API receipt or measured
            cost.
          </p>
        )}
        {isVideoReview(run) && (
          <p>
            GPT-6.3 Astra in Codex inspected video frames using Video Understanding. Reader notes
            document the sampled times. No paid API receipt or measured cost.
          </p>
        )}
        {run.method === 'manual' && !isFrameReview(run) && !isVideoReview(run) && (
          <p>Pasted observations. The model and viewed frames are unverified.</p>
        )}
        {typeof meta.coverage_warning === 'string' && <p>{meta.coverage_warning}</p>}
        <p>
          Estimates describe apparent looking direction. They cannot establish eye fixation or buying
          intent.
          {study.reference_kind === 'scripted'
            ? ' The reference is an animation script. It cannot validate real shopper behaviour.'
            : ''}
        </p>
      </section>
    </article>
  )
}
