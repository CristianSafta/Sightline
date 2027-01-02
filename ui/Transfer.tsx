import { useState } from 'react'
import { ArrowUpRight, Download, Info } from 'lucide-react'
import { downloadJson } from './portable'
import { CompareModels, SharedScores, type Group } from './Paired'
import transfer from '../docs/page-transfer.json'
import { percent } from './utils'

type Track = {
  scored: number
  returned: number
  iou_gt_0_5: number
  stationary_iou_gt_0_5: number
}
type Answers = {
  total: number
  answered: number
  correct: number
  on_total: number
  on_answered: number
  on_correct: number
  false_shelf: number
  bay: number
}
type Joint = {
  answered: number
  astra_correct: number
  gaze_correct: number
  difference_ci: [number, number]
  contributing_participants: number
  valid_draws: number
}
type Study = {
  sampled: number
  images: number
  no_label: number
  participants: number
  sessions: number
  majority_count: number
  astra: Answers
  gaze: Answers
  annotated_head: Answers
  track_present: number
  share_error: { astra: number; tracked: number; annotated_head: number }
}
type TargetScope = 'all' | 'on' | 'off'
type Distribution = { total: number; cell: number; off: number; unknown: number }
export type TransferReport = {
  diagnostics: {
    draws: number
    strata: Record<'flow' | 'control' | 'detector', Record<TargetScope, Joint>>
    predictions: Record<
      'astra' | 'detector' | 'flow',
      Record<'all' | 'labelled' | 'unlabelled', Distribution>
    >
  }
  tracking: { audit: { sessions: number; subjects: number }; all: Track; early: Track; late: Track }
  detector: { all: { overall: Track; early: Track; late: Track } }
  transfer: Study
  updated: Study & {
    change: {
      net_correct: number
      new_answers: number
      new_correct: number
      lost_answers: number
      lost_correct: number
      joint_gains: number
      joint_losses: number
    }
  }
}
const signed = (n: number) => (n > 0 ? '+' : '') + n.toFixed(1)
const num = (n: number) => n.toLocaleString('en-US')
const ratio = (a: number, b: number) => (b ? percent(a / b, 1) : '—')
const timings = [
  ['all', 'Full sequence'],
  ['early', 'First half'],
  ['late', 'Second half'],
] as const

function Tracks({ data: d }: { data: TransferReport }) {
  const [time, period] = useState<'all' | 'early' | 'late'>('all')
  const flow = d.tracking[time]
  const detection = d.detector.all[time === 'all' ? 'overall' : time]
  const { scored: n } = flow
  const methods = [
    ['Head detector', detection.iou_gt_0_5, detection.returned],
    ['Optical flow', flow.iou_gt_0_5, flow.returned],
    ['Fixed first box', flow.stationary_iou_gt_0_5, n],
  ] as const
  return (
    <section className="panel transfer-track">
      <div className="section-top wrap">
        <h2>Can we follow a moving shopper?</h2>
        <div className="switcher" role="group" aria-label="Sequence segment">
          {timings.map(([key, label]) => (
            <button key={key} aria-pressed={key === time} onClick={() => period(key)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <p>
        We marked a head once. On {num(n)} later frames with labels, how often did each box match the
        reference?
      </p>
      <div className="legend">
        <span>
          <i />
          Match
        </span>
        <span>
          <i />
          Miss
        </span>
        <span>
          <i />
          No box
        </span>
      </div>
      <div className="track-breakdown" aria-live="polite">
        {methods.map(([name, good, total]) => (
          <div key={name}>
            <div className="section-top">
              <strong>{name}</strong>
              <b>{ratio(good, n)}</b>
            </div>
            <div className="track-meter" aria-hidden="true">
              <span style={{ width: percent(good / n, 4) }} />
              <span style={{ width: percent((total - good) / n, 4) }} />
            </div>
            <small>
              {num(good)} matches · {num(total - good)} misses · {num(n - total)} withheld
            </small>
          </div>
        ))}
      </div>
      <p>
        A match needs more than 50% intersection over union with the labelled head box. The fixed box
        stays at the starting position.
      </p>
    </section>
  )
}

function JointScores({ data: { diagnostics }, scope }: { data: TransferReport; scope: TargetScope }) {
  const choices = [
    ['Head detector', 'detector'],
    ['Optical flow', 'flow'],
    ['Given boxes', 'control'],
  ] as const
  const [mode, choose] = useState(0)
  const [group, compare] = useState<Group>('shared')
  const key: Group | `${Group}_on` | `${Group}_off` = scope === 'all' ? group : `${group}_${scope}`
  const matches = transfer.matched[key]
  const s = diagnostics.strata[choices[mode][1]][scope]
  const n = s.answered
  return (
    <section className="panel transfer-joint">
      <h2>
        {scope === 'off'
          ? 'Who spotted a look outside?'
          : scope === 'on'
            ? 'Who found the exact cell?'
            : 'How often is the target right?'}
      </h2>
      <p>
        {scope === 'off'
          ? 'Targets outside the bay only. '
          : scope === 'on'
            ? 'Targets on the bay only. '
            : ''}
        Only shared answers count here. The head detector comparison uses the same boxes for both local
        models. Optical flow and given boxes are earlier Gaze-LLE controls.
      </p>
      <div className="switcher" role="group" aria-label="Local head input">
        {choices.map(([label], i) => (
          <button key={label} aria-pressed={mode === i} onClick={() => choose(i)}>
            {label}
          </button>
        ))}
      </div>
      {mode === 0 ? (
        <>
          <div className="section-top wrap detector-comparison">
            <strong>{matches.answered} shared answers</strong>
            <CompareModels group={group} compare={compare} />
          </div>
          <SharedScores hits={matches} group={group} />
        </>
      ) : (
        <>
          <div className="shared-score">
            {(
              [
                ['Astra · Codex', s.astra_correct],
                ['Gaze-LLE', s.gaze_correct],
              ] as const
            ).map(([name, correct]) => (
              <div key={name}>
                <span>{name}</span>
                <b>{ratio(correct, n)}</b>
                <span>
                  {correct} / {n}
                </span>
              </div>
            ))}
          </div>
          <p>
            The difference for Astra was {signed((100 * (s.astra_correct - s.gaze_correct)) / n)}{' '}
            percentage points. The 95% interval across participant resamples runs from{' '}
            {signed(100 * s.difference_ci[0])} to {signed(100 * s.difference_ci[1])} points.{' '}
            {scope !== 'all' && (
              <>
                This exploratory split has shared answers from {s.contributing_participants} people.
                {s.valid_draws < diagnostics.draws
                  ? ' Resamples with no shared answers were omitted.'
                  : ''}
              </>
            )}
          </p>
        </>
      )}
      <div className="pairing-info">
        <Info />
        <p>
          {mode === 0
            ? 'The detector followed the shopper from the starting head box. Gaze-LLE and PaGE each read a single image per estimate. Astra had ordered stills and a grid guide.'
            : mode === 2
              ? 'Here the local model received a labelled head box at every scored sample. This isolates the gaze step. Astra still received only the starting box.'
              : 'Both methods started from the same head. Astra saw ordered stills and a grid guide. The local model followed the head through intervening frames.'}
        </p>
      </div>
    </section>
  )
}

export function Transfer({ data }: { data: TransferReport }) {
  const { transfer: b, updated: f } = data
  const [scope, filter] = useState<TargetScope>('all')
  const { labelled, unlabelled } = data.diagnostics.predictions.astra
  const results = data.diagnostics.strata.detector
  const methods = [
    ['Astra · Codex', b.astra, b.share_error.astra],
    ['Gaze-LLE · detector', f.gaze, f.share_error.tracked],
    ['PaGE · detector', transfer.matched.models.page, transfer.share_error],
    ['Gaze-LLE · flow', b.gaze, b.share_error.tracked],
    ['Gaze-LLE · given boxes', b.annotated_head, b.share_error.annotated_head],
  ] as const
  return (
    <div className="moving-study">
      <div className="section-top wrap target-controls">
        <h2>Which targets count?</h2>
        <div className="switcher" role="group" aria-label="Scored targets">
          <button aria-pressed={scope === 'all'} onClick={() => filter('all')}>
            All targets
          </button>
          <button aria-pressed={scope === 'on'} onClick={() => filter('on')}>
            On shelf only
          </button>
          <button aria-pressed={scope === 'off'} onClick={() => filter('off')}>
            Outside bay
          </button>
        </div>
      </div>
      <div className="benchmark-lead">
        <JointScores data={data} scope={scope} />
        <Tracks data={data} />
      </div>
      <section className="panel transfer-totals">
        <h2>What if we count every labelled sample?</h2>
        <p>
          {scope === 'off'
            ? 'Here all ' +
              (b.images - b.astra.on_total) +
              ' targets were outside this bay. A shelf assignment is a mistake. Look at coverage as well as the error count.'
            : scope === 'on'
              ? 'Only the ' +
                b.astra.on_total +
                ' targets on the marked display count here. A correct answer must identify the exact cell.'
              : 'An exact answer is one of six cells or outside the marked display. Withheld answers reduce coverage.'}
        </p>
        <div className="transfer-list" role="table" aria-label="All sampled targets">
          <div role="row">
            {[
              'Method',
              'Answered',
              'Correct overall',
              'Correct if answered',
              scope === 'off'
                ? 'False shelf calls'
                : scope === 'on'
                  ? 'Called outside'
                  : 'Zone share error',
            ].map((k) => (
              <span role="columnheader" key={k}>
                {k}
              </span>
            ))}
          </div>
          {methods.map(([label, a, err]) => {
            const part = (total: number, on: number) =>
              scope === 'off' ? total - on : scope === 'on' ? on : total
            const n = part(a.total, a.on_total),
              ans = part(a.answered, a.on_answered),
              good = part(a.correct, a.on_correct)
            return (
              <div role="row" key={label}>
                <strong role="rowheader">{label}</strong>
                <span role="cell" data-label="Answered">
                  {ratio(ans, n)}
                  <small>
                    {ans} / {n}
                  </small>
                </span>
                <span role="cell" data-label="Correct overall">
                  {ratio(good, n)}
                  <small>
                    {good} / {n}
                  </small>
                </span>
                <span role="cell" data-label="Correct if answered">
                  {ratio(good, ans)}
                  <small>
                    {good} / {ans}
                  </small>
                </span>
                <span
                  role="cell"
                  data-label={
                    scope === 'off'
                      ? 'False shelf calls'
                      : scope === 'on'
                        ? 'Called outside'
                        : 'Zone share error'
                  }
                >
                  {scope === 'off' ? (
                    a.false_shelf
                  ) : scope === 'on' ? (
                    a.answered - a.bay - a.false_shelf
                  ) : (
                    <>{(err * 100).toFixed(1)} pp</>
                  )}
                </span>
              </div>
            )
          })}
        </div>
        <p>
          {scope === 'off'
            ? 'Withheld answers do not count as correct or as false shelf calls.'
            : scope === 'on'
              ? 'Called outside counts answers that placed an on-shelf target outside the marked area.'
              : 'Zone share error is the average absolute difference in each cell’s share of labelled samples, in percentage points. Every session and cell has equal weight. Unknowns stay unassigned.'}
        </p>
      </section>
      <div className="benchmark-lead">
        <section className="panel method-note">
          <h2>Where Astra and Gaze-LLE differ</h2>
          <p>
            Among {results.on.answered} shared answers on the shelf, Astra identified{' '}
            {results.on.astra_correct - results.on.gaze_correct} more cells correctly than Gaze-LLE with
            the detector. On {results.off.answered} shared answers outside the bay, Astra made{' '}
            {results.off.answered - results.off.astra_correct} false shelf calls and Gaze-LLE made{' '}
            {results.off.answered - results.off.gaze_correct}.
          </p>
          <p>
            Only {results.off.contributing_participants} people contributed to that outside comparison.
            Gaze-LLE withheld {b.images - b.astra.on_total - (f.gaze.answered - f.gaze.on_answered)} of{' '}
            {b.images - b.astra.on_total} outside targets overall. The two methods can look different
            when coverage changes.
          </p>
        </section>
        <section className="panel method-note">
          <h2>Do the missing labels matter?</h2>
          <p>
            Astra called {unlabelled.off} of {unlabelled.total} unlabelled samples outside the bay (
            {ratio(unlabelled.off, unlabelled.total)}), compared with {labelled.off} of {labelled.total}{' '}
            labelled samples ({ratio(labelled.off, labelled.total)}).
          </p>
          <p>
            Those {unlabelled.total} targets are unknown. This difference in predictions makes it risky
            to generalize the measured error rates to every frame.
          </p>
        </section>
        <section className="panel method-note">
          <h2>What the detector changed</h2>
          <p>
            Optical flow returned a head for {b.track_present} of {b.images} labelled samples. Refreshing
            its position from the image brought that to {f.track_present}. Gaze-LLE made{' '}
            {Math.abs(f.change.net_correct)} {f.change.net_correct >= 0 ? 'more' : 'fewer'} correct calls
            overall.
          </p>
          <p>
            The detector added {f.change.new_answers} answers, including {f.change.new_correct} correct
            calls. It lost {f.change.lost_answers} answers, {f.change.lost_correct} of them correct.
            Among shared answers, {f.change.joint_gains} changed from wrong to right and{' '}
            {f.change.joint_losses} from right to wrong.
          </p>
          <p>We tried this change after seeing failures here. It needs a fresh test in a new scene.</p>
        </section>
        <section className="panel method-note">
          <h2>What the study covers</h2>
          <p>
            Retail Gaze used instructed looks. We sampled 16 moments per sequence. Of {b.sampled}{' '}
            samples, {b.no_label} lacked targets. The other {b.images} span {b.sessions} sequences.
            Always choosing the most common label here would get {b.majority_count} right.
          </p>
          <p>
            Astra could use later stills for context. The local tracker worked forward. Sample counts
            cannot establish looking time or native video performance.
          </p>
          <a
            className="text-btn"
            href="https://doi.org/10.1109/DASA54658.2022.9765224"
            target="_blank"
            rel="noreferrer"
          >
            Retail Gaze paper <ArrowUpRight />
          </a>
          <button
            className="text-btn"
            onClick={() => downloadJson({ ...data, page: transfer }, 'retail-gaze-results.json')}
          >
            Download results <Download />
          </button>
        </section>
      </div>
    </div>
  )
}
