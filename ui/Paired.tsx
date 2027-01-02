import { useState } from 'react'
import { ArrowRight, ArrowUpRight, ChevronDown, Download, Info } from 'lucide-react'
import { percent } from './utils'
import { type Diagnostics } from './Bias'
import { downloadJson } from './portable'
import retail from '../docs/page-retail.json'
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
  [0, 'Bay or outside'],
  [1, 'Shelf row'],
  [2, 'Column'],
  [3, 'Exact zone'],
] as const
type Scope = 'full' | 'extension' | 'pilot'
const pct = (value: number, count: number) => percent(count ? value / count : null, 1)
const diff = (val: number) => (val > 0 ? '+' : '') + (val * 100).toFixed(1)
const delta = (val: number) => (val > 0 ? '+' : '') + val

const methods = { astra: 'Astra', gaze: 'Gaze-LLE', page: 'PaGE' } as const
type Method = keyof typeof methods
const groups = {
  shared: ['astra', 'gaze', 'page'],
  astra_gaze: ['astra', 'gaze'],
  astra_page: ['astra', 'page'],
  gaze_page: ['gaze', 'page'],
} as const
export type Group = keyof typeof groups
type Matches = Partial<Record<Method, number[]>> & {
  answered: number
  difference_ci: Record<string, number[] | null>
}

export function CompareModels({ group, compare }: { group: Group; compare: (value: Group) => void }) {
  return (
    <label className="select-box">
      <select
        aria-label="Compare models"
        value={group}
        onChange={(e) => compare(e.target.value as Group)}
      >
        {(Object.keys(groups) as Group[]).map((k) => (
          <option key={k} value={k}>
            {k === 'shared' ? 'All three models' : groups[k].map((m) => methods[m]).join(' vs ')}
          </option>
        ))}
      </select>
      <ChevronDown />
    </label>
  )
}

export function SharedScores({ group, hits }: { group: Group; hits: Matches }) {
  const included: readonly Method[] = groups[group]
  const left = group === 'shared' ? 'gaze' : included[0]
  const right = group === 'shared' ? 'page' : included[1]
  const interval = hits.difference_ci[left + '_minus_' + right]

  return (
    <>
      {' '}
      <div className="shared-score retail-scores">
        {included.map((m) => (
          <div key={m} className={'bar-' + m}>
            <span>{methods[m]}</span>
            <b>{pct(hits[m]![3], hits.answered)}</b>
            <small>
              {hits[m]![3]} / {hits.answered}
            </small>
          </div>
        ))}
      </div>
      {interval && (
        <p>
          {methods[left]} minus {methods[right]} was{' '}
          {diff((hits[left]![3] - hits[right]![3]) / hits.answered)} percentage points. The 95% interval
          runs from {diff(interval[0])} to {diff(interval[1])} points
          {interval[0] <= 0 && interval[1] >= 0 ? ', which includes a tie' : ''}.
        </p>
      )}
    </>
  )
}

function Bar({ value, model }: { value: number; model: Method }) {
  return (
    <span className={'paired-bar bar-' + model}>
      <span style={{ width: percent(value, 3) }} />
    </span>
  )
}
function Cascade({ report, scope }: { report: Extended; scope: 'full' | 'extension' }) {
  const [method, choose] = useState<'page' | 'gaze'>('gaze')
  const sheet = retail[scope]
  const r =
    method === 'gaze'
      ? report
      : {
          images: report.images,
          gaze: sheet.models.page,
          cascade: sheet.cascade,
          routed: report.images - sheet.models.page.answered,
        }
  return (
    <section className="panel cascade">
      <div className="section-top wrap">
        <h2>What if Astra reviewed only the missing answers?</h2>
        <div className="switcher" role="group" aria-label="Local model in simulation">
          {(['gaze', 'page'] as const).map((m) => (
            <button key={m} aria-pressed={method === m} onClick={() => choose(m)}>
              {methods[m]}
            </button>
          ))}
        </div>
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
        Keep every {methods[method]} answer and use the recorded Astra choice only for abstentions. This
        adds {r.cascade.correct - r.gaze.correct} correct answers and{' '}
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
  const [group, compare] = useState<Group>('shared')
  const included: readonly Method[] = groups[group]
  const sheet = retail[scope]
  const key: Group | `${Group}_on` = onOnly ? `${group}_on` : group
  const hits: Matches = sheet[key]
  const totals = sheet.models
  function download() {
    downloadJson(
      {
        dataset: 'GOO-Real',
        scope,
        paired_filter: onOnly ? 'on_shelf' : 'all_targets',
        resolution_order: ['bay', 'row', 'column', 'exact'],
        methods: included,
        shared_answers: hits.answered,
        shared_resolution: hits,
        all_photos: totals,
        comparisons: sheet,
        page_model: retail.model,
        bootstrap: retail.bootstrap,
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
            <h2>GPT-6.3 Astra, Gaze-LLE and PaGE</h2>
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
            Each model received the shopper’s head location. Astra saw six cells marked on one shelf bay.
            We mapped Gaze-LLE and PaGE predictions onto the same grid. A target in the next bay counts
            as outside. These results cover still photos only.
          </p>
        </div>
      </div>
      <div className="benchmark-lead">
        <div className="panel paired-resolution">
          <div className="section-top wrap">
            <h2>Accuracy by level of detail</h2>
            <CompareModels group={group} compare={compare} />
          </div>
          <p>
            {onOnly
              ? 'Only photos with targets inside the marked bay.'
              : 'Includes targets outside the marked bay.'}{' '}
            The selected models all answered {hits.answered} of{' '}
            {onOnly ? totals.page.on_total : result.images} photos.
          </p>
          <div className="switcher target-scope" role="group" aria-label="Target filter">
            <button aria-pressed={!onOnly} onClick={() => restrict(false)}>
              All targets
            </button>
            <button aria-pressed={onOnly} onClick={() => restrict(true)}>
              Inside bay only
            </button>
          </div>
          <div className="legend">
            {included.map((m) => (
              <span key={m} className={'bar-' + m}>
                <i />
                {m === 'astra' ? 'Astra · Codex' : methods[m]}
              </span>
            ))}
          </div>
          <div className="method-bars">
            {metrics.map(([id, title]) => (
              <div key={id}>
                <strong style={{ gridRow: '1 / span ' + included.length }}>
                  {onOnly && id === 0 ? 'Inside bay' : title}
                </strong>
                {included.map((m) => (
                  <div
                    key={m}
                    role="img"
                    aria-label={methods[m] + ' ' + pct(hits[m]![id], hits.answered)}
                  >
                    <Bar model={m} value={hits.answered ? hits[m]![id] / hits.answered : 0} />
                    <b>{pct(hits[m]![id], hits.answered)}</b>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
        <div className="panel shared-results">
          <h2>
            {group === 'shared' ? 'Images all three answered' : 'Images both answered'} · Exact zone
          </h2>
          <SharedScores group={group} hits={hits} />{' '}
          <div className="count-grid">
            <div className="count-row retail-counts">
              <span>All {result.images} photos</span>
              {groups.shared.map((m) => (
                <span key={m}>{methods[m]}</span>
              ))}
            </div>
            {(
              [
                ['Coverage', (c) => pct(c.answered, c.total)],
                ['Correct / answered', (c) => c.correct + ' / ' + c.answered],
                ['Correct / all', (c) => pct(c.correct, c.total)],
                ['Inside bay · correct / answered', (c) => c.on_correct + ' / ' + c.on_answered],
                ['False bay assignments', (c) => c.false_shelf + ' / ' + (c.total - c.on_total)],
              ] as [string, (counts: Counts) => string][]
            ).map(([title, format]) => (
              <div key={title} className="count-row retail-counts">
                <span>{title}</span>
                {groups.shared.map((m) => (
                  <span key={m}>{format(totals[m])}</span>
                ))}
              </div>
            ))}
          </div>
          <p>
            Coverage is the share of photos with an answer. “Correct / all” includes unanswered photos in
            the denominator.
          </p>
        </div>
      </div>
      {complete && scope !== 'pilot' && <Cascade report={complete[scope]} scope={scope} />}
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
            The 95% interval resamples participants across the selected models’ shared answers. Changing
            the models can change the photos included. A false assignment places a target from outside
            the bay into one of its six cells.
          </p>
          <p>
            We ran {retail.model} on the original GOO-Real photos. Both local models used the same rule
            to withhold weak predictions. Their scores may have different scales.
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
