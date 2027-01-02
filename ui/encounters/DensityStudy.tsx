import { useState } from 'react'
import { ScanLine } from 'lucide-react'
import study from '../../docs/encounter-density.json'

const { adaptive, dense } = study.totals
const films = ['A', 'B', 'C', 'D'] as const
const names = {
  A: 'Green can taken',
  B: 'Green can left in place',
  C: 'Third reach lifts the red can',
  D: 'Third reach grips the seated can',
}
type Case = (typeof films)[number]
type Result = (typeof study.films)[Case]['adaptive' | 'dense']
const dollars = (n: number) => '$' + n.toFixed(3)
const seconds = (ms: number) => (ms / 1000).toFixed(1) + ' s'

function FrameRow({ name, row }: { name: string; row: Result }) {
  const marks = row.full_ms.map((ms) => 'M' + (Math.round((ms * 12) / 1000) + 0.5) + ' 0v1').join('')
  return (
    <div className="sl-frame-row">
      <div className="sl-line">
        <b>{name}</b>
        <strong>
          {row.frames} / {row.playback} frames
        </strong>
      </div>
      <svg viewBox={'0 0 ' + row.playback + ' 1'} preserveAspectRatio="none" aria-hidden="true">
        <path d={marks} stroke="currentColor" strokeWidth=".62" />
      </svg>
      <div className="sl-line">
        <span>
          {row.reads} reads · {seconds(row.elapsed_ms)} · {dollars(row.cost_usd)}
        </span>
        <span>
          {'exact' in row
            ? row.exact.matched + ' / ' + row.exact.labeled + ' actions on time'
            : row.cycles.third_timing
              ? 'Third action on time'
              : 'Third action outside interval'}
        </span>
      </div>
    </div>
  )
}

const summaries = [adaptive, dense]
const rows = [
  ['Verified frames', ...summaries.map((r) => r.frames + ' / ' + r.playback)],
  ['Product outcomes', ...summaries.map((r) => r.product_outcomes + ' / ' + r.requests)],
  ['On time in A and B', ...summaries.map((r) => r.matched + ' / ' + r.labeled)],
  ['Average time per film', ...summaries.map((r) => seconds(r.elapsed_ms / r.requests))],
  ['Average cost per film', ...summaries.map((r) => dollars(r.mean_cost_usd))],
  ['Cost for all four', ...summaries.map((r) => dollars(r.cost_usd))],
]

export function DensityStudy() {
  const [film, setFilm] = useState<Case>('A')
  const pair = study.films[film]
  return (
    <article className="sl-card sl-trial sl-trial-field sl-frame-study" id="frame-study">
      <div className="sl-kicker">
        <ScanLine />
        Astra API · Native video · Eight fresh runs
      </div>
      <h2>Does asking for every frame improve timing?</h2>
      <p>
        Both settings matched {adaptive.matched} of {adaptive.labeled} action intervals. Requesting every
        frame cost <strong>{Math.round((dense.cost_usd / adaptive.cost_usd - 1) * 100)}% more</strong>{' '}
        and supplied the exact frame for all {dense.gaze.targets} gaze targets.
      </p>
      <div className="sl-video-study-grid">
        <section>
          <p>
            We sent the same four movies twice. Adaptive starts at 4 frames per second. The second prompt
            asks for all 12 frames per second. Both runs in this study requested 12 gaze estimates.
          </p>
          <table className="sl-outcomes" aria-label="Native video sampling comparison">
            <thead>
              <tr>
                <th scope="col">Four films</th>
                <th scope="col">Adaptive</th>
                <th scope="col">12 fps</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, first, second]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{first}</td>
                  <td>{second}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section>
          <div className="sl-line sl-pair-title">
            <h3>Verified frames by film</h3>
            <div className="sl-modes" role="group" aria-label="Choose a film for frame coverage">
              {films.map((key) => (
                <button key={key} aria-pressed={film === key} onClick={() => setFilm(key)}>
                  {key}
                </button>
              ))}
            </div>
          </div>
          <div className="sl-frame-pair" aria-live="polite">
            <b>
              {names[film]} · {pair.dense.playback / 12} s
            </b>
            <FrameRow name="Adaptive" row={pair.adaptive} />
            <FrameRow name="12 fps" row={pair.dense} />
          </div>
          <p className="sl-limit">
            Each mark represents one distinct full frame returned by the video reader. Repeats and crops
            can add cost without adding marks. Estimates use API token counts before credits.
          </p>
        </section>
      </div>
      <details className="sl-timing">
        <summary>Action timing and gaze accuracy</summary>
        <div>
          <section>
            <h3>Scripted actions in A and B</h3>
            <p>
              Each timestamp can match one action of the same kind. F1 combines the share of reports that
              matched with the share of scripted actions found.
            </p>
            <table className="sl-outcomes">
              <thead>
                <tr>
                  <th scope="col">Action timing</th>
                  <th scope="col">Adaptive</th>
                  <th scope="col">12 fps</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ['Intervals with a frame', ...summaries.map((r) => r.covered + ' / ' + r.labeled)],
                  ['Missed intervals', adaptive.missed, dense.missed],
                  ['Unmatched reports', adaptive.unmatched, dense.unmatched],
                  ['Exact F1', adaptive.f1.toFixed(3), dense.f1.toFixed(3)],
                  ['Within ±0.2 s', ...summaries.map((r) => r.tolerant + ' / ' + r.labeled)],
                ].map(([label, a, b]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    <td>{a}</td>
                    <td>{b}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section>
            <h3>Gaze in A and B</h3>
            <p>
              Adaptive had a frame at {adaptive.gaze.exact_time} of {adaptive.gaze.targets} target times.
              The 12 fps prompt had {dense.gaze.exact_time}. On the {dense.gaze.common} targets both
              mapped at the exact frame, average error was {adaptive.gaze.mean_px} pixels for adaptive
              and {dense.gaze.mean_px} pixels for 12 fps. Lower is better.
            </p>
            <h3>Repeated reaches in C and D</h3>
            <p>
              Both settings detected the two short reaches in each film. Both timed the lift and return
              correctly in C and placed the grip too early in D.
            </p>
            <p className="sl-limit">
              One run per setting on one animation rig. Results can vary across runs and cameras.
            </p>
          </section>
        </div>
      </details>
    </article>
  )
}
