import { useState } from 'react'
import { ArrowRight, ArrowUpRight, Download, Info } from 'lucide-react'
import { percent } from './utils'
import { type Diagnostics } from './Bias'
import { downloadJson } from './portable'
type Counts = {
  total: number
  answered: number
  correct: number
  on_answered: number
  on_correct: number
  on_total: number
  false_shelf: number
  row: number
  column: number
  bay: number
}
export type PairedResult = {
  images: number
  participants: number
  astra: Counts
  gaze: Counts
  joint: {
    answered: number
    astra_correct: number
    gaze_correct: number
    agreement: number
    difference_ci: [number, number] | null
  }
}
export type Pilot = PairedResult & { repeat: Counts; repeat_agreement: number }
type Extended = PairedResult & { cascade: Counts; routed: number }
export type Full = { extension: Extended; full: Extended }
type Props = { pilot: Pilot; complete: Full | null; details: Diagnostics }
const metrics = [
  [3, 'Exact zone'],
  [1, 'Shelf row'],
  [2, 'Column'],
  [0, 'Bay or outside'],
] as const
type Scope = 'full' | 'extension' | 'pilot'
const pct = (value: number, count: number) => percent(count ? value / count : null, 1)
const diff = (val: number) => (val > 0 ? '+' : '') + (val * 100).toFixed(1)
const delta = (val: number) => (val > 0 ? '+' : '') + val

function Bar({ value, model }: { value: number; model: 'gaze' | 'astra' }) {
  return (
    <span className={'paired-bar ' + model}>
      <span style={{ width: percent(value, 3) }} />
    </span>
  )
}
function CountRow({ label, left, right }: { label: string; left: string; right: string }) {
  return (
    <div className="count-row">
      <span>{label}</span>
      <span>{left}</span>
      <span>{right}</span>
    </div>
  )
}
function Cascade({ report: r }: { report: Extended }) {
  return (
    <section className="panel cascade">
      <div className="section-top wrap">
        <h2>What if Astra reviewed only the missing answers?</h2>
        <span className="badge">Offline simulation</span>
      </div>
      <div className="routing">
        <div>
          <span>Local answers</span>
          <b>{r.gaze.answered}</b>
          <small>of {r.images} photos</small>
        </div>
        <ArrowRight />
        <div>
          <span>Sent for review in simulation</span>
          <b>{r.routed}</b>
          <small>{pct(r.routed, r.images)} of photos</small>
        </div>
        <ArrowRight />
        <div>
          <span>Combined coverage</span>
          <b>{pct(r.cascade.answered, r.images)}</b>
          <small>{r.cascade.answered} answers</small>
        </div>
        <ArrowRight />
        <div>
          <span>Combined accuracy</span>
          <b>{pct(r.cascade.correct, r.cascade.answered)}</b>
          <small>{delta(r.cascade.correct - r.gaze.correct)} correct vs local only</small>
        </div>
      </div>
      <p>
        Keep every Gaze-LLE answer and use the recorded Astra choice only for abstentions. This adds{' '}
        {r.cascade.correct - r.gaze.correct} correct answers and{' '}
        {r.cascade.answered - r.gaze.answered - r.cascade.correct + r.gaze.correct} mistakes. No routing
        service was run, so the workload counts cannot establish API savings.
      </p>
    </section>
  )
}
export function Paired({ pilot, complete, details }: Props) {
  const [onOnly, restrict] = useState(false)
  const [scope, pick] = useState<Scope>(complete ? 'full' : 'pilot')
  const result = complete && scope !== 'pilot' ? complete[scope] : pilot
  const { astra, gaze } = result
  const joint = onOnly ? details[scope].joint_on : details[scope].joint
  const hits = onOnly ? details[scope].joint_on_resolution : details[scope].joint_resolution
  const interval = joint.difference_ci
  function download() {
    downloadJson(
      {
        dataset: 'GOO-Real',
        scope,
        paired_filter: onOnly ? 'on_shelf' : 'all_targets',
        resolution_order: ['bay', 'row', 'column', 'exact'],
        shared_answers: joint,
        shared_resolution: hits,
        all_photos: result,
        diagnostics: details[scope],
        pilot_repeat: { images: pilot.images, agreement: pilot.repeat_agreement, results: pilot.repeat },
      },
      'sightline-paired-' + scope + '-' + (onOnly ? 'on-shelf' : 'all') + '.json',
    )
  }
  return (
    <div className="paired-study">
      <div className="panel paired-head">
        <div className="section-top wrap">
          <div>
            <h2>GPT-6.3 Astra and Gaze-LLE</h2>
            <p>
              {result.images} matched photographs · {result.participants} participants · 2 × 3 shelf grid
            </p>
          </div>
          {complete && (
            <div className="switcher" role="group" aria-label="Study sample">
              {(
                [
                  ['full', 'All 512'],
                  ['extension', 'Follow-up 452'],
                  ['pilot', 'Pilot 60'],
                ] as const
              ).map(([k, v]) => (
                <button key={k} onClick={() => pick(k)} aria-pressed={k === scope}>
                  {v}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="pairing-info">
          <Info />
          <p>
            Blind still-image reads in Codex. Astra saw an annotated image. Gaze-LLE received an image
            and head box, then its prediction was mapped onto the same grid. This experiment cannot
            measure native video performance.
          </p>
        </div>
      </div>
      <div className="benchmark-lead">
        <div className="panel paired-resolution">
          <h2>Accuracy by level of detail</h2>
          <p>
            {onOnly
              ? 'Only photos with targets on this shelf.'
              : 'Includes targets outside the marked bay.'}{' '}
            Both methods answered all {hits.answered} photos in this comparison.
          </p>
          <div className="switcher target-scope" role="group" aria-label="Target filter">
            <button aria-pressed={!onOnly} onClick={() => restrict(false)}>
              All targets
            </button>
            <button aria-pressed={onOnly} onClick={() => restrict(true)}>
              On shelf only
            </button>
          </div>
          <div className="legend">
            <span>
              <i />
              Astra · Codex
            </span>
            <span>
              <i />
              Gaze-LLE
            </span>
          </div>
          <div className="method-bars">
            {metrics.map(([id, title]) => (
              <div key={id}>
                <strong>{onOnly && id === 0 ? 'On shelf' : title}</strong>
                <div>
                  <Bar model="astra" value={hits.astra[id] / hits.answered} />
                  <b>{pct(hits.astra[id], hits.answered)}</b>
                </div>
                <div>
                  <Bar model="gaze" value={hits.gaze[id] / hits.answered} />
                  <b>{pct(hits.gaze[id], hits.answered)}</b>
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="panel shared-results">
          <h2>Images both answered</h2>
          <div className="shared-score">
            <div>
              <span>Astra</span>
              <b>{pct(joint.astra_correct, joint.answered)}</b>
              <small>
                {joint.astra_correct} / {joint.answered}
              </small>
            </div>
            <div>
              <span>Gaze-LLE</span>
              <b>{pct(joint.gaze_correct, joint.answered)}</b>
              <small>
                {joint.gaze_correct} / {joint.answered}
              </small>
            </div>
          </div>
          {interval && (
            <p>
              Exact accuracy differed by{' '}
              {diff((joint.astra_correct - joint.gaze_correct) / joint.answered)} percentage points for
              Astra. The 95% interval runs from {diff(interval[0])} to {diff(interval[1])} points
              {interval[0] <= 0 && interval[1] >= 0 ? ', which includes a tie' : ''}.
            </p>
          )}
          <div className="count-grid">
            <CountRow label="All photos by method" left="Astra" right="Gaze-LLE" />
            <CountRow
              label="Coverage"
              left={pct(astra.answered, result.images)}
              right={pct(gaze.answered, result.images)}
            />
            <CountRow
              label="Correct / answered"
              left={astra.correct + ' / ' + astra.answered}
              right={gaze.correct + ' / ' + gaze.answered}
            />
            <CountRow
              label="On shelf · correct / answered"
              left={astra.on_correct + ' / ' + astra.on_answered}
              right={gaze.on_correct + ' / ' + gaze.on_answered}
            />
            <CountRow
              label="False shelf assignments"
              left={astra.false_shelf + ' / ' + (astra.total - astra.on_total)}
              right={gaze.false_shelf + ' / ' + (gaze.total - gaze.on_total)}
            />
          </div>
        </div>
      </div>
      {complete && scope !== 'pilot' && <Cascade report={complete[scope]} />}
      <div className="benchmark-lead bottom-results">
        <section className="panel method-note">
          <h2>Repeatability on the pilot</h2>
          <p>
            Two independent Astra readers returned the same label on {pilot.repeat_agreement} of{' '}
            {pilot.images} images ({pct(pilot.repeat_agreement, pilot.images)}). The second review
            reversed the order and answered {pilot.repeat.answered}, with {pilot.repeat.correct} correct.
            Only the first review counts in the results.
          </p>
          <p>
            The pilot uses one randomly chosen photograph per participant per camera. The follow-up
            covers the other photos of the same participants.
          </p>
        </section>
        <section className="panel method-note">
          <h2>What this measures</h2>
          <p>
            The 95% interval resamples participants in pairs across methods. The chart uses shared
            answers. The table includes each method’s own answers on all targets and on the shelf. A
            false assignment places an off-shelf target in a shelf zone.
          </p>
          <a
            className="text-btn"
            href="https://openaccess.thecvf.com/content/CVPR2021W/GAZE/html/Tomas_GOO_A_Dataset_for_Gaze_Object_Prediction_in_Retail_Environments_CVPRW_2021_paper.html"
            target="_blank"
            rel="noreferrer"
          >
            GOO-Real paper <ArrowUpRight />
          </a>
          <button className="text-btn" onClick={download}>
            Download results <Download />
          </button>
        </section>
      </div>
    </div>
  )
}
