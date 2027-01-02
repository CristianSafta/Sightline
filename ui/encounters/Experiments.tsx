import { ArrowRight, Camera, ChartNoAxesCombined, Eye, Hand, Layers, MoveRight } from 'lucide-react'
import checks from '../../docs/encounter-checks.json'
import cues from '../../docs/attention-cues.json'
import brief from '../../docs/encounter-labels.json'
import reachStudy from '../../docs/encounter-native-reach.json'
import comparison from '../../docs/encounter-page.json'
import long from '../../docs/encounter-selection.json'
import retail from '../../docs/page-retail.json'
import { seconds } from '../utils'
import { DensityStudy } from './DensityStudy'
import { HeldOutStudy } from './HeldOutStudy'
import { GazeStudy, PairStudy } from './PairStudy'
import { ShopBenchAstra } from './ShopBenchAstra'
import { ShopBenchStudy } from './ShopBenchStudy'
import { VideoStudy } from './VideoStudy'

const evidence = [
  'A paperback left the shelf, turned and remained in hand.',
  'One blue bag came out. A second bag stayed visible behind it.',
  'Folded garments were raised at the edge and settled back on the stack.',
  'A finger pointed toward the display. No product lift was reported.',
]
function Fields() {
  const astr = checks.rows.reduce((n, s) => s.astra.target + n, 0)
  const local = checks.rows.reduce((n, s) => s.local.target + n, 0)
  const page: Record<string, { target: number }> = comparison.fields
  const mapped = checks.rows.reduce((n, s) => page[s.scene].target + n, 0)
  return (
    <article className="sl-card sl-trial sl-trial-field">
      <div className="sl-kicker">
        <Camera />
        Video check · Four real clips
      </div>
      <h2>Can we follow a product when the eyes are hard to see?</h2>
      <p>
        At the same 48 moments, Astra mapped {astr} gaze points, Gaze-LLE mapped {local} and PaGE mapped{' '}
        {mapped}. We also asked Astra to describe visible actions separately.
      </p>
      <div className="sl-table">
        <div className="sl-line sl-table-head">
          <span>Scene</span>
          <span>Astra gaze</span>
          <span>Gaze-LLE</span>
          <span>PaGE</span>
          <span>Astra’s action reading</span>
        </div>
        {checks.rows.map((r, i) => (
          <div key={r.scene} className="sl-line">
            <span>
              <strong>{r.scene}</strong> <small>{seconds(r.duration_ms)}</small>
            </span>
            <span>
              <em>Astra </em>
              {r.astra.target} / 12
            </span>
            <span>
              <em>Gaze-LLE </em>
              {r.local.target} / 12
            </span>
            <span>
              <em>PaGE </em>
              {page[r.scene].target} / 12
            </span>
            <span>{evidence[i]}</span>
          </div>
        ))}
      </div>
      <p className="sl-limit">
        These totals measure coverage. No eye tracker measured where the shoppers looked. Both local
        models used the same automatic head detections. Astra read the images in Codex.
      </p>
    </article>
  )
}

function ReachTest() {
  const video = reachStudy.native
  const count = reachStudy.labeled
  const methods = [
    { name: 'Native video', where: 'OpenAI API', data: video },
    { name: '12 selected pictures', where: 'Codex', data: long.chosen },
    { name: '12 evenly spaced pictures', where: 'Codex', data: long.even },
  ]
  return (
    <article className="sl-card sl-trial sl-trial-field sl-native-reach" id="reach-study">
      <div className="sl-kicker">
        <Hand />
        MERL Shopping · {long.clips} people · One overhead camera
      </div>
      <h2>Can Astra spot a reach in real footage?</h2>
      <p>
        Researchers marked {count} reaches in eight {long.seconds_per_clip}-second clips of people
        shopping in a staged store. We scored the same clips three ways. Each reported reach could match
        one label if its evidence frame fell inside the marked interval.
      </p>
      <div className="sl-reach-test">
        {methods.map(({ name, where, data }) => (
          <section key={name} aria-label={name}>
            <div>
              <b>{name}</b>
              <small>{where}</small>
            </div>
            <div className="sl-reach-track" aria-hidden>
              {Array.from({ length: count }, (_, i) => (
                <i key={i} className={i < data.exact.matched ? 'matched' : ''} />
              ))}
            </div>
            <span>
              <strong>
                {data.exact.matched} of {count}
              </strong>{' '}
              matched
            </span>
            <small>
              {data.exact.missed} missed · {data.exact.unmatched} unmatched reports
            </small>
          </section>
        ))}
      </div>
      <p className="sl-limit">
        The original eyes-only workflow left all 96 gaze samples unclear but matched 14 reaches,
        including four between the selected pictures. A separate study allowing head-pose inference
        mapped {cues.video.extended.mapped} of 96 points. These videos have no measured gaze targets, so
        only coverage can be checked.
      </p>
      <details className="sl-timing sl-reach-detail">
        <summary>See timing, coverage and extra detections</summary>
        <p>
          Each workflow saw the same visits. The API used the full MP4 and answered both gaze and action
          questions. The Codex sessions judged actions from pictures. A late timestamp can miss a real
          gesture. Coverage counts reaches with a picture before the movement and at least one during it.
          F1 balances missed reaches and extra reports. A score of 1 would mean every reach matched with
          no extra reports.
        </p>
        <table className="sl-outcomes" aria-label="Reach detection on the same eight clips">
          <thead>
            <tr>
              <th scope="col">Measure</th>
              <th scope="col">Video</th>
              <th scope="col">Selected</th>
              <th scope="col">Even</th>
            </tr>
          </thead>
          <tbody>
            {[
              ['Usable clips', ...methods.map(({ data }) => data.usable + ' / ' + long.clips)],
              ['Covered', ...methods.map(({ data }) => data.covered + ' / ' + count)],
              ['Reports', ...methods.map(({ data }) => data.reported)],
              ['Inside interval', ...methods.map(({ data }) => data.exact.matched + ' / ' + count)],
              ['F1', ...methods.map(({ data }) => data.exact.f1.toFixed(2))],
              ['Within ±0.2 s', ...methods.map(({ data }) => data.tolerant.matched + ' / ' + count)],
            ].map(([title, ...values]) => (
              <tr key={title}>
                <th scope="row">{title}</th>
                {values.map((value, i) => (
                  <td key={methods[i].name}>{value}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          The video reader accessed {video.frames} full frames across {video.reads} reads. Selected
          pictures used a motion check and an extra Astra review to choose 12 from 36 previews. Even
          spacing used 12 frames at fixed intervals.
        </p>
        <p>
          In a separate check on twelve four-second clips, Astra flagged all {brief.reach.correct} visits
          with a reach and none of the {brief.control.n} without one. Its picture landed inside the
          labeled reach {brief.reach.inside} times. These clips reused eight of the same people.
        </p>
        <p className="sl-limit">
          MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. Singh et al., CVPR
          2016. The labels cover reach timing. They cannot confirm a pickup or sale.
        </p>
      </details>
    </article>
  )
}

export function Experiments({ shopbench = false }: { shopbench?: boolean }) {
  return (
    <div className="sl-experiments">
      <div className="sl-line sl-title">
        <div>
          <h1>Experiments</h1>
          <p>What the models can show, what we tested and where they fall short.</p>
        </div>
      </div>
      <div className="sl-trials">
        <HeldOutStudy />
        <ShopBenchAstra available={shopbench} />
        <ShopBenchStudy available={shopbench} />
        <VideoStudy />
        <DensityStudy />
        <ReachTest />
        <PairStudy />
        <GazeStudy />
        <article className="sl-card sl-trial">
          <div className="sl-kicker">
            <Layers />
            Controlled · 14 animated visits
          </div>
          <h2>Can a heatmap predict a reach?</h2>
          <p>
            We paired two starting looks with seven different endings. The shopper could reach for the
            same row, switch rows or never reach.
          </p>
          <div className="sl-totals">
            <div>
              <b>6</b>Same row
            </div>
            <div>
              <b>6</b>Other row
            </div>
            <div>
              <b>2</b>No reach
            </div>
          </div>
          <p className="sl-limit">
            The same first look can precede different actions. These are scripted combinations of reused
            movements.
          </p>
          <a href="#/shopper" className="text-btn">
            Compare the animations <ArrowRight />
          </a>
        </article>
        <article className="sl-card sl-trial">
          <div className="sl-kicker">
            <Eye />
            GOO-Real · 512 annotated photos
          </div>
          <h2>Which model finds the shelf target?</h2>
          <p>
            All three models got a marked head position. We scored the {retail.full.shared.answered}{' '}
            photos all three answered against the shoppers’ assigned targets.
          </p>
          <table className="sl-outcomes" aria-label="Accuracy on photos all three models answered">
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col">Bay or outside</th>
                <th scope="col">Exact cell or outside</th>
              </tr>
            </thead>
            <tbody>
              {(
                [
                  ['Astra', 'astra'],
                  ['Gaze-LLE', 'gaze'],
                  ['PaGE', 'page'],
                ] as const
              ).map(([label, key]) => (
                <tr key={key}>
                  <th scope="row">{label}</th>
                  {[0, 3].map((index) => (
                    <td key={index}>
                      {((100 * retail.full.shared[key][index]) / retail.full.shared.answered).toFixed(1)}
                      %
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sl-limit">
            Astra saw six cells in one shelf bay. We mapped both local models’ predictions to that grid.
            The neighboring bay counted as outside. Adding PaGE can change which photos qualify.
          </p>
          <a href="#/benchmark" className="text-btn">
            Explore the benchmark <ArrowRight />
          </a>
        </article>
        <article className="sl-card sl-trial">
          <div className="sl-kicker">
            <Hand />
            MERL Shopping · 87 labeled moments
          </div>
          <h2>Do extra frames help read an action?</h2>
          <p>
            Astra classified the same 87 moments from one, two or five pictures. With two pictures it had
            to infer what happened between them.
          </p>
          <div className="sl-totals">
            <div>
              <b>
                53<small>/87</small>
              </b>
              One still
            </div>
            <MoveRight />
            <div>
              <b>
                62<small>/87</small>
              </b>
              Two views
            </div>
            <MoveRight />
            <div>
              <b>
                65<small>/87</small>
              </b>
              Five views
            </div>
          </div>
          <p className="sl-limit">
            These were preselected moments from 15 people. Finding the right moment automatically is a
            separate problem.
          </p>
          <a href="#/actions?study=motion" className="text-btn">
            Inspect the action test <ArrowRight />
          </a>
        </article>
        <Fields />
      </div>
      <details className="sl-audit">
        <summary>More experiments and research tools</summary>
        <div className="sl-more">
          <a href="#/shopper?view=evidence">
            <ChartNoAxesCombined />
            Real-world evidence
          </a>
          <a href="#/photos/sample">Photo calibration</a>
          <a href="#/swap">Shelf swap</a>
          <a href="#/actions?study=transfer">Shelf changes</a>
          <a href="#/study/demo">Video workspace</a>
          <a href="#/library">Study library</a>
        </div>
      </details>
      <p className="sl-footnote">
        The four 3D films A–D and the native video reach test use recorded API runs. Performance on a new
        camera, shopper or product can differ.
      </p>
    </div>
  )
}
