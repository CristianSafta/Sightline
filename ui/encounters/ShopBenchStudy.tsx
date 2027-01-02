import { ArrowUpRight, ScanEye } from 'lucide-react'
import { useState } from 'react'
import study from '../../docs/shopbench-dev.json'
import dense from '../../docs/shopbench-dense.json'
import hand from '../../docs/shopbench-hand.json'
import timing from '../../docs/shopbench-timing.json'
import tracking from '../../docs/shopbench-track.json'
import { OpeningStudy } from './OpeningStudy'
import { ShopBenchFrames } from './ShopBenchFrames'

const variants = [
  ['page', 'PaGE'],
  ['gazelle', 'Gaze-LLE'],
  ['center', 'Image center'],
] as const
const groups = {
  overall: 'All development clips',
  multi_action: 'Multiple actions',
  look_crosses: 'Look and reach differ',
  look_matches: 'Look and reach match',
  small_head_turn: 'Small head turn',
  high_view: 'High camera',
  side_view: 'Side camera',
  partial_occlusion: 'Foreground rail',
  rear_duplicate: 'Duplicate behind product',
  no_lift: 'No lift',
  dim: 'Dim lighting',
  bottle: 'Bottle present',
}

const panels = [
  ['opening', 'First look'],
  ['reach', 'Gaze and reach'],
  ['whole', 'Whole clip'],
  ['timing', 'Frame selection'],
  ['tracking', 'Product tracking'],
] as const
const gallery = '/api/shopbench/index.html'
type Props = { available: boolean }

function Browse({ query = '', label }: { query?: string; label: string }) {
  return (
    <a href={gallery + query} target="_blank" rel="noopener" className="text-btn">
      {label} <ArrowUpRight />
    </a>
  )
}

function Schedule({ every, choose }: { every: boolean; choose: (value: boolean) => void }) {
  return (
    <div role="group" aria-label="Gaze sample schedule" className="sl-modes sl-clock">
      <button aria-pressed={!every} onClick={() => choose(false)}>
        12 per clip
      </button>
      <button aria-pressed={every} onClick={() => choose(true)}>
        Every frame
      </button>
    </div>
  )
}

function ReachStudy({ available }: Props) {
  const [every, setEvery] = useState(false)
  const { matched, crossed, no_reach, single } = hand.openings
  const { sampled, full } = hand.conflicts
  const phases = every ? dense.phases : hand.phases
  const entries = [
    ['First look · same drink', matched],
    ['First look · other drink', crossed],
    ...(every ? [['Before first reach', dense.phases.before_motion] as const] : []),
    ['Approaching a grip', phases.approach],
    ['Stopping short', phases.attempt],
    ['Holding a drink', phases.grip],
    ...(every ? [['Look and reach differ', dense.phases.conflict] as const] : []),
  ] as const
  return (
    <div className="sl-video-study-grid">
      <section>
        <h3>Does the first look predict the reach?</h3>
        <p>
          In{' '}
          <b>
            {crossed.visits} of {matched.visits + crossed.visits}
          </b>{' '}
          visits with two drinks and a reach, the shopper looked at one drink and went for the other.
          PaGE found the opening target in {crossed.page.hits} of those {crossed.visits} visits. Gaze-LLE
          found it in {crossed.gazelle.hits}.
        </p>
        <p>
          PaGE placed {crossed.page.closer_look} of its {crossed.page.mapped} reported points nearer the
          first drink than the future hand destination. Gaze-LLE did so for {crossed.gazelle.closer_look}{' '}
          of {crossed.gazelle.mapped}, but every point was still outside the scoring radius.
        </p>
        <p className="sl-limit">
          Here each visit counts once at the opening, including shared starts. We excluded{' '}
          {no_reach.visits} visits without a reach and {single.visits} with only one front product from
          that comparison. The 3D script supplies hand destinations. Both models estimate gaze only.
        </p>
        {every && (
          <p>
            In the {dense.phases.before_motion.visits} visits with a reach or short attempt, PaGE hit the
            first target at least once before the hand moved in {dense.any_before_motion.page} visits.
            Gaze-LLE did so in {dense.any_before_motion.gazelle}.
          </p>
        )}
        {available && <Browse query="?split=dev&tag=look_crosses" label="Inspect switches" />}
      </section>
      <section>
        <div className="sl-bench-line">
          <h3>Gaze hits during a visit</h3>
          <Schedule every={every} choose={setEvery} />
        </div>
        <table className="sl-outcomes" aria-label="Gaze by movement phase">
          <thead>
            <tr>
              <th scope="col">Moment</th>
              <th scope="col">PaGE</th>
              <th scope="col">Gaze-LLE</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(([label, g]) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                <td>
                  {g.page.hits} / {g.samples}
                </td>
                <td>
                  {g.gazelle.hits} / {g.samples}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          During all {phases.grip.samples} scored grip samples, the shopper was already looking at the
          held drink. A correct point could follow either cue.
        </p>
        {every ? (
          <p className="sl-limit">
            The pre-reach count includes the opening and later frames while the shopper still looks at
            the first drink. The last row repeats approach frames with different targets. Just{' '}
            {dense.phases.moving_conflict.samples} were past movement onset.
          </p>
        ) : (
          <p className="sl-limit">
            Eyes and reach differed during {full.approach_conflicts} approach frames across{' '}
            {full.conflict_visits} visits. Just {sampled.approach_conflicts} fell on the sample clock,
            both at movement onset.
          </p>
        )}
      </section>
    </div>
  )
}

const requirements = [
  ['touch', 'Established grip', 'A selected picture falls within the grip window.'],
  ['lift', 'Beginning of a lift', 'The drink has started to move but may still be behind the rail.'],
  ['attempt', 'Stopped short', 'A selected picture falls in the short attempt window.'],
  [
    'clearance',
    'Temporary removal',
    'The returning drink fully clears the shelf and at least 80 pixels remain visible.',
  ],
  [
    'repeated',
    'Both attempts · matched pairs',
    'Two separate short attempts before a grip or pickup in the six matched pairs.',
  ],
  [
    'all_repeated',
    'Both attempts · all visits',
    'Includes six extra visits with short reaches toward two different drinks.',
  ],
  [
    'unchanged',
    'Every removal · restored shelf',
    'At least one clear picture of every temporary removal in each visit.',
  ],
  [
    'opening',
    'Exact first frame',
    'This checks the first frame, even if the shopper looks the same a moment later.',
  ],
  [
    'original',
    'Earlier study · four visit types',
    'Opening, ending and the relevant short attempt, grip or fully cleared product in 24 visits.',
  ],
] as const

function FrameStudy() {
  const [metric, setMetric] = useState<(typeof requirements)[number][0]>('touch')
  const result = (id: string) => timing.methods.find((m) => m.id === id)!.hits
  const key = result('key')
  const even = result('even5')
  const twelve = result('even12')
  const total = timing.totals[metric]
  const top5 = Math.max(...timing.methods.filter((m) => m.budget === 5).map((m) => m.hits[metric]))
  return (
    <div className="sl-video-study-grid">
      <section>
        <h3>Which frames should we keep?</h3>
        <p>
          For grips, start with <b>Key views</b>. Five pictures captured {key.touch} of{' '}
          {timing.totals.touch} grips, more than the {twelve.touch} captured by twelve evenly spaced
          pictures.
        </p>
        <p>
          For temporary removals, <b>even spacing</b> worked better among these three five-picture
          methods. It showed the drink fully clear in {even.clearance} of {timing.totals.clearance}{' '}
          returns. Key views showed {key.clearance}.
        </p>
        <p>
          None of the five-picture methods caught both short attempts in the {timing.totals.repeated}{' '}
          matched visits. Twelve even pictures caught both in {twelve.repeated}.
        </p>
        <p className="sl-limit">
          These counts measure whether the evidence was available. Recognizing the action is a separate
          task. Chrome verified all {timing.verified_frames.toLocaleString('en-US')} frames with{' '}
          {timing.fallbacks} fallbacks.
        </p>
        <p className="sl-limit">
          In the return-then-take example from shopper S04, Key views show two grips. Five even pictures
          show the first drink clear of the shelf at 4.08 s.
        </p>
      </section>
      <section>
        <label>
          Evidence
          <select value={metric} onChange={(e) => setMetric(e.target.value as typeof metric)}>
            {requirements.map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <div aria-live="polite" className="sl-bench-bars">
          {timing.methods.map((m) => {
            const n = m.hits[metric]
            return (
              <div key={m.id} data-best={m.budget === 5 && n === top5 && n > 0} data-budget={m.budget}>
                <div className="sl-bench-line">
                  <span>
                    {m.label}
                    {m.budget === 5 && m.id !== 'even5' ? ' · 5' : ''}
                  </span>
                  <b>
                    {n} / {total} · {Math.round((100 * n) / total)}%
                  </b>
                </div>
                <div aria-hidden="true">
                  <i style={{ width: (100 * n) / total + '%' }} />
                </div>
              </div>
            )
          })}
          <p className="sl-limit">
            {requirements.find(([id]) => id === metric)![2]} Twelve even pictures use the local gaze
            schedule.
          </p>
        </div>
      </section>
    </div>
  )
}

function TrackingStudy() {
  const t = tracking.summary
  const { selected5, even5, rule, points } = t
  return (
    <div className="sl-video-study-grid">
      <section>
        <h3>When the product disappears, check the gap</h3>
        <p>
          We gave the tracker the starting center of each of {t.units} front products. In {t.restored}{' '}
          visits, someone picked up a drink and the shelf ended as it began.
        </p>
        <table className="sl-outcomes" aria-label="Product review with five frames">
          <thead>
            <tr>
              <th scope="col">Five pictures</th>
              <th scope="col">Tracking</th>
              <th scope="col">Even</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">At least one removal</th>
              <td>
                {selected5.restored_hits} / {t.restored}
              </td>
              <td>
                {even5.restored_hits} / {t.restored}
              </td>
            </tr>
            <tr>
              <th scope="row">All removals in a visit</th>
              <td>
                {selected5.all_restored_events} / {t.restored}
              </td>
              <td>
                {even5.all_restored_events} / {t.restored}
              </td>
            </tr>
            <tr>
              <th scope="row">Returns across all visits</th>
              <td>
                {selected5.event_hits} / {t.return_events}
              </td>
              <td>
                {even5.event_hits} / {t.return_events}
              </td>
            </tr>
          </tbody>
        </table>
        <p className="sl-limit">
          Each of the {t.gap_hits_selected_only} extra visits showed the drink clear of the shelf during
          a gap in its track. The tracker scans the entire clip to choose the five pictures.
        </p>
        <p className="sl-limit">
          In shopper S06’s quick return, the gap at 3.75 s reveals the orange drink off the shelf.
        </p>
      </section>
      <section>
        <h3>Could the tracker confirm a return?</h3>
        <p>
          On {points.clear_visible.toLocaleString('en-US')} visible frames of products clear of the
          shelf, the tracker supplied {points.clear_observed} positions.{' '}
          <b>None were within 12 pixels</b> of the moving product’s center.
        </p>
        <table className="sl-outcomes" aria-label="Return decisions from product tracks">
          <thead>
            <tr>
              <th scope="col">Actual visit</th>
              <th scope="col">Return</th>
              <th scope="col">Still</th>
              <th scope="col">Withheld</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Shelf restored</th>
              <td>{rule.restored_calls}</td>
              <td>{rule.restored_stays}</td>
              <td>{t.restored - rule.restored_calls - rule.restored_stays}</td>
            </tr>
            <tr>
              <th scope="row">No lift</th>
              <td>{rule.false_alarms}</td>
              <td>{rule.control_stays}</td>
              <td>{t.controls - rule.false_alarms - rule.control_stays}</td>
            </tr>
          </tbody>
        </table>
        <p>
          The rule answered {rule.assessed} of {t.restored + t.controls} visits and missed every return.
          Use the selected pictures for review.
        </p>
        <p className="sl-limit">
          This rule requires movement away from the original position and back again. The other{' '}
          {t.changed} visits ended with changed stock and contribute only to frame and event counts.
        </p>
      </section>
    </div>
  )
}

function WholeStudy({ available }: Props) {
  const [group, setGroup] = useState<keyof typeof groups>('overall')
  const [every, setEvery] = useState(false)
  const standard = group === 'overall' ? study.overall : study.tags[group]
  const allFrames = group === 'overall' ? dense.overall : dense.tags[group]
  const row = every ? allFrames : standard
  const common = dense.overlap.gazelle.common + dense.overlap.page.common
  const same = dense.overlap.gazelle.identical + dense.overlap.page.identical
  return (
    <div className="sl-video-study-grid">
      <section>
        <h3>How close are the gaze estimates to the drink?</h3>
        {every ? (
          <p>
            Across all {dense.frames.toLocaleString('en-US')} frames, PaGE hit{' '}
            {dense.overall.page.hits.toLocaleString('en-US')} of{' '}
            {dense.overall.eligible.toLocaleString('en-US')} eligible targets and offscreen looks.
            Gaze-LLE hit {dense.overall.gazelle.hits.toLocaleString('en-US')}.
          </p>
        ) : (
          <p>
            At 12 sample times per clip, PaGE hit {study.overall.page.hits.toLocaleString('en-US')} of{' '}
            {study.overall.eligible.toLocaleString('en-US')} scored moments. Gaze-LLE hit{' '}
            {study.overall.gazelle.hits}. Both models and the image-center baseline reproduced their
            original readings on every visit.
          </p>
        )}
        <p>
          A hit falls within {Math.round(study.radius_px)} pixels of the scripted target or correctly
          identifies a look offscreen. Unclear answers count as misses. We skip blinks and gaze
          transitions.
        </p>
        {every ? (
          <p className="sl-limit">
            At shared times, {same.toLocaleString('en-US')} of {common.toLocaleString('en-US')} model
            readings matched exactly. Counting every frame gives longer visits and longer actions more
            weight. A different hit rate can reflect that mix.
          </p>
        ) : (
          <p className="sl-limit">
            The full collection has {study.videos} visits from {study.shoppers} shoppers. In{' '}
            {study.pairs} pairs the first frames match but the next action changes. These development
            results describe six synthetic shoppers.
          </p>
        )}
        {available && <Browse label={`Browse all ${study.videos} videos and answers`} />}
      </section>
      <section>
        <div className="sl-bench-line">
          <h3>Gaze estimates</h3>
          <Schedule every={every} choose={setEvery} />
        </div>
        <label>
          Development clips
          <select value={group} onChange={(e) => setGroup(e.target.value as keyof typeof groups)}>
            {Object.entries(groups).map(([value, title]) => (
              <option value={value} key={value}>
                {title}
              </option>
            ))}
          </select>
        </label>
        <table className="sl-outcomes" aria-label="ShopBench gaze estimates">
          <thead>
            <tr>
              <th scope="col">Method</th>
              <th scope="col">Answered</th>
              <th scope="col">Hits</th>
              <th scope="col">Hit rate</th>
            </tr>
          </thead>
          <tbody>
            {variants.map(([id, title]) => {
              const value = id === 'center' ? (every ? null : standard.center) : row[id]
              if (!value) return null
              return (
                <tr key={id}>
                  <th scope="row">{title}</th>
                  <td>{value.answered.toLocaleString('en-US')}</td>
                  <td>{value.hits.toLocaleString('en-US')}</td>
                  <td>{((100 * value.hits) / row.eligible).toFixed(1)}%</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <p className="sl-limit" aria-live="polite">
          {row.eligible.toLocaleString('en-US')} scored moments across {row.clips} clips. Gaze-LLE marked{' '}
          {row.gazelle.false_away} in-frame targets as offscreen. PaGE marked {row.page.false_away} as
          offscreen.
        </p>
        {available && group !== 'overall' && (
          <Browse query={'?split=dev&tag=' + group} label={`Inspect these ${row.clips} clips`} />
        )}
      </section>
    </div>
  )
}

export function ShopBenchStudy({ available }: Props) {
  const [panel, setPanel] = useState<(typeof panels)[number][0]>('opening')
  return (
    <article className="sl-card sl-trial sl-trial-field sl-benchmark">
      <div className="sl-bench-line">
        <div className="sl-kicker">
          <ScanEye />
          ShopBench · Phase 1
        </div>
        {available && <Browse query="?split=dev" label={`Explore ${timing.clips} clips`} />}
      </div>
      <h2>Local experiments on {timing.clips} shopping videos</h2>
      <p className="sl-limit">
        {timing.shoppers} synthetic shoppers · {study.scenarios} scenarios each ·{' '}
        {timing.verified_frames.toLocaleString('en-US')} frames · {study.test} videos reserved for
        testing on different shoppers
      </p>
      <div role="group" className="sl-bench-nav" aria-label="ShopBench experiments">
        {panels.map(([id, label]) => (
          <button key={id} aria-pressed={panel === id} onClick={() => setPanel(id)}>
            {label}
          </button>
        ))}
      </div>
      {panel === 'opening' && <OpeningStudy />}
      {panel === 'reach' && <ReachStudy available={available} />}
      {panel === 'timing' && <FrameStudy />}
      {panel === 'tracking' && <TrackingStudy />}
      {available && (panel === 'timing' || panel === 'tracking') && (
        <ShopBenchFrames key={panel} tracker={panel === 'tracking'} />
      )}
      {panel === 'whole' && <WholeStudy available={available} />}
    </article>
  )
}
