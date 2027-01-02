import { Film } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { MountedVideo } from '../MountedVideo'
import study from '../../docs/shopbench-phase2.json'
import revision from '../../docs/shopbench-reach.json'
import inspection from '../../docs/shopbench-inspection.json'
import {
  adaptive,
  stills,
  dense,
  names,
  methods,
  type Mode,
  type Row,
  count,
  money,
  pct,
  Compare,
} from './ShopBenchMetrics'
import { ReachRevision } from './ReachRevision'

const options = [
  ['inspection', 'Inspection scoring'],
  ['stills', 'Stills vs video'],
  ['dense', 'Every frame'],
  ['gaze', 'Gaze and reach'],
  ['review', 'Case review'],
  ['revision', 'Revised reaches'],
  ['spend', 'Cost and scoring'],
] as const
type Tab = (typeof options)[number][0]
const secs = (ms: number) => (ms / 1000).toFixed(2) + ' s'
const interval = (ci: (number | null)[] | null) =>
  ci?.map((n) => (n == null ? '—' : (n * 100).toFixed(1))).join(' to ')

function Pairing({ denseMode }: { denseMode: boolean }) {
  const [onlyPairs, setPairs] = useState(false)
  const { comparisons } = study
  const matched = onlyPairs ? comparisons.pairs : comparisons.stills
  const a = (denseMode ? comparisons.dense : matched).methods[adaptive]
  const b = denseMode ? comparisons.dense.methods[dense] : matched.methods[stills]
  const delta = denseMode ? comparisons.dense.paired[dense].outcome : matched.paired[stills].outcome
  const timing = denseMode ? comparisons.dense.paired[dense].timed_f1 : matched.paired[stills].timed_f1
  const title = denseMode ? 'Every frame' : 'Stills'
  const columns: [string, string] = ['Adaptive', title]
  const left = a.actions,
    right = b.actions
  const x = a.pairs,
    y = b.pairs
  const paired = (key: 'second' | 'repeated' | 'seated' | 'turned', name: string): Row => [
    name,
    count(x[key].strict, x[key].pairs),
    count(y[key].strict, y[key].pairs),
  ]
  return (
    <div className="sl-video-study-grid">
      <section>
        <h3>{denseMode ? 'Does reading every frame help?' : 'How much do selected pictures miss?'}</h3>
        {denseMode ? (
          <p>
            Both workflows received the same {a.clips} silent movies. Astra confirmed all frames in{' '}
            <b>
              {b.complete_frames} of {b.clips}
            </b>{' '}
            dense runs. Adaptive video averaged {a.mean_frames} full frames per clip.
          </p>
        ) : (
          <div className="sl-modes" role="group" aria-label="Shared cases">
            <button aria-pressed={!onlyPairs} onClick={() => setPairs(false)}>
              All {comparisons.stills.cases.length} shared
            </button>
            <button aria-pressed={onlyPairs} onClick={() => setPairs(true)}>
              {comparisons.pairs.cases.length} paired clips
            </button>
          </div>
        )}
        <Compare
          title="Same clips"
          columns={columns}
          rows={[
            [
              'Ordered outcomes',
              count(left.exact_outcomes, a.clips),
              count(right.exact_outcomes, b.clips),
            ],
            [
              'Full action sequence',
              count(left.exact_paths, a.clips),
              count(right.exact_paths, b.clips),
            ],
            ['Timed action F1', pct(left.f1), pct(right.f1)],
            ['F1 with ±1 frame', pct(a.one_frame_f1), pct(b.one_frame_f1)],
            [
              'Touches during grip',
              count(left.by_kind.touch.matched, left.by_kind.touch.expected),
              count(right.by_kind.touch.matched, right.by_kind.touch.expected),
            ],
            ['Touches on approach', a.touch.early, b.touch.early],
            [
              'Windows with a frame',
              pct(left.input_coverage.fraction),
              pct(right.input_coverage.fraction),
            ],
            [
              'False lifts',
              count(left.false_lift_cases, left.no_lift_cases),
              count(right.false_lift_cases, right.no_lift_cases),
            ],
            [
              'Lift and return found',
              count(a.controls.found, a.controls.temporary),
              count(b.controls.found, b.controls.temporary),
            ],
            ...(a.controls.no_reach > 0
              ? [
                  [
                    'False reaches',
                    count(a.controls.false_reach, a.controls.no_reach),
                    count(b.controls.false_reach, b.controls.no_reach),
                  ] as Row,
                  [
                    'False touches on short attempts',
                    count(a.controls.false_touch, a.controls.attempts_only),
                    count(b.controls.false_touch, b.controls.attempts_only),
                  ] as Row,
                ]
              : []),
            ['Cost per visit', money(a.per_clip, 3), money(b.per_clip, 3)],
            ['Median wait', a.median_s.toFixed(1) + ' s', b.median_s.toFixed(1) + ' s'],
          ]}
        />
        <p className="sl-limit">
          Outcomes require every lift, return, basket placement, move to a different slot and final hold,
          in order, for the correct product. Timed F1 checks the action windows. A touch on approach
          identifies the right drink before the scripted grip is established. It misses the timing check.
        </p>
      </section>
      <section>
        <h3>Did Astra get both endings right?</h3>
        <p>
          The same shopper starts each pair with identical movements. Both endings must pass, including
          an explicit touch for a grip in place.
        </p>
        <Compare
          title="Complete pairs"
          columns={columns}
          rows={[
            paired('second', 'Second pickup'),
            paired('repeated', 'Two short attempts'),
            ...(!denseMode
              ? [paired('seated', 'Grip or take'), paired('turned', 'Turn and return or keep')]
              : []),
            ['All checks passed', count(x.all.strict, x.all.pairs), count(y.all.strict, y.all.pairs)],
            [
              'With ±1 frame for attempts',
              count(x.all.one_frame, x.all.pairs),
              count(y.all.one_frame, y.all.pairs),
            ],
            ['Outcomes alone', count(x.all.outcomes, x.all.pairs), count(y.all.outcomes, y.all.pairs)],
          ]}
        />
        <p>
          In {x.repeated.pairs * 2} repeated-reach clips, adaptive video placed two distinct attempts
          inside the right windows {x.repeated.both_attempts} times.{' '}
          {denseMode ? 'Every-frame video' : 'Selected stills'} did so {y.repeated.both_attempts} times.
          A premature touch or lift also fails this pair.
        </p>
        <p className="sl-limit">
          Compared with adaptive video, {denseMode ? 'requesting every frame' : 'using stills'} gained{' '}
          {delta.gained} correct outcomes and lost {delta.lost} on these {a.clips} clips.
          {timing.ci95 && (
            <>
              {' '}
              The 95% interval for the difference in timed F1 was {interval(timing.ci95)} percentage
              points, resampling {a.shoppers} shoppers.
            </>
          )}
        </p>
      </section>
    </div>
  )
}

function Gaze() {
  const [mode, choose] = useState<Mode>(adaptive)
  const [switches, setSwitches] = useState(false)
  const row = study.methods[mode]
  const { opening, gaze, basis } = row
  const group = switches ? row.joint.switch : row.joint.all
  const namesJoint = [
    ['astra', 'Astra'],
    ['page', 'PaGE'],
    ['gazelle', 'Gaze-LLE'],
  ] as const
  return (
    <>
      <div className="sl-modes" role="group" aria-label="Astra action reader">
        {methods.map((k) => (
          <button key={k} aria-pressed={k === mode} onClick={() => choose(k)}>
            {names[k]}
          </button>
        ))}
      </div>
      <div className="sl-video-study-grid">
        <section>
          <h3>Where did the shopper look first?</h3>
          <p>
            Astra hit{' '}
            <b>
              {opening.astra} of {opening.n}
            </b>{' '}
            distinct openings. PaGE hit {opening.page} and Gaze-LLE hit {opening.gazelle} on those same
            frames.
          </p>
          <Compare
            title="Gaze hits"
            columns={['First look', 'Whole visit']}
            rows={[
              [
                'Eye-supported',
                count(opening.eyes_hits, opening.eyes),
                count(basis.eyes_hits, basis.eyes),
              ],
              [
                'Inferred',
                count(opening.inferred_hits, opening.inferred),
                count(basis.inferred_hits, basis.inferred),
              ],
              ['All eligible', count(opening.astra, opening.n), count(gaze.hits, gaze.eligible)],
              [
                'If inferred points are hidden',
                count(opening.eyes_hits, opening.n),
                count(gaze.hits - basis.inferred_hits, gaze.eligible),
              ],
            ]}
          />
          <p>
            When the eyes are unclear, Astra can estimate attention from head pose, body orientation and
            the scene together. These cues supported {basis.inferred} of {basis.eyes + basis.inferred}{' '}
            mapped points.
          </p>
          <p className="sl-limit">
            Each cue row uses only its own estimates. The total includes offscreen decisions and counts
            unclear answers as misses. Whole visits use 12 scheduled times per clip. Points must land
            within 5% of the image diagonal. The last row filters the same answers. An eyes-only prompt
            could produce different estimates.
          </p>
        </section>
        <section>
          <h3>Did the hand go to the same drink?</h3>
          <p>
            In {row.joint.switch.n} of {row.joint.all.n} two-drink visits with a reach, the shopper
            reached for a different product. Keep Astra’s actions fixed and change just the opening gaze
            estimate.
          </p>
          <div className="sl-modes" role="group" aria-label="First reach destination">
            <button aria-pressed={!switches} onClick={() => setSwitches(false)}>
              All reaches
            </button>
            <button aria-pressed={switches} onClick={() => setSwitches(true)}>
              Other drink
            </button>
          </div>
          <Compare
            title="Gaze source"
            columns={['Look + reach', 'With outcome']}
            rows={namesJoint.map(([k, name]) => [
              name,
              count(group[k].link, group.n),
              count(group[k].joint, group.n),
            ])}
          />
          <p className="sl-limit">
            Both product IDs must be right. The last column also requires the full ordered outcome.
            Paired endings count separately here since each has its own actions.
          </p>
        </section>
      </div>
    </>
  )
}

function Visit({ id, request }: { id: string; request: { ms: number } }) {
  const video = useRef<HTMLVideoElement>(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    const el = video.current
    if (!el) return
    const seek = () => {
      el.pause()
      el.currentTime = (Math.round((request.ms * 12) / 1000) + 0.5) / 12
    }
    if (el.readyState > 0) seek()
    else el.addEventListener('loadedmetadata', seek)
    return () => el.removeEventListener('loadedmetadata', seek)
  }, [request])
  if (error)
    return <p role="alert">Video unavailable. The saved answers and timestamps are still available.</p>
  return (
    <MountedVideo
      ref={video}
      muted
      playsInline
      controls
      preload="metadata"
      aria-label="ShopBench case video"
      src={'/api/shopbench/videos/' + id + '.mp4'}
      onError={() => setError(true)}
    />
  )
}

function Review({ available }: { available: boolean }) {
  const [id, select] = useState('e4411acf2ea2')
  const [mode, choose] = useState<string>(adaptive)
  const [request, seek] = useState({ ms: 0 })
  const item = study.review.find((c) => c.id === id) ?? study.review[0]
  const result = item.runs.find((r) => r.mode === mode) ?? item.runs[0]
  const misses: number[] = result.missed
  const packages = new Set(result.package_errors)
  function point(t: number) {
    return available ? (
      <button className="sl-visit-time" aria-pressed={t === request.ms} onClick={() => seek({ ms: t })}>
        {secs(t)}
      </button>
    ) : (
      <b>{secs(t)}</b>
    )
  }
  return (
    <div className="sl-video-study-grid sl-case-review">
      <section>
        <label>
          Development visit
          <select
            value={item.id}
            onChange={(e) => {
              select(e.target.value)
              seek({ ms: 0 })
            }}
          >
            {study.review.map((c) => (
              <option key={c.id} value={c.id}>
                {c.scenario.replaceAll('_', ' ')} · {c.shopper}
              </option>
            ))}
          </select>
        </label>
        <div className="sl-modes" role="group" aria-label="Review examples">
          <button
            aria-pressed={item.id === 'e4411acf2ea2'}
            onClick={() => {
              select('e4411acf2ea2')
              choose(adaptive)
              seek({ ms: 9500 })
            }}
          >
            Grip timing
          </button>
          <button
            aria-pressed={item.id === 'd6c901f84def'}
            onClick={() => {
              select('d6c901f84def')
              choose(adaptive)
              seek({ ms: 2333 })
            }}
          >
            False touch
          </button>
        </div>
        {available && <Visit key={item.id} id={item.id} request={request} />}
        <h3>Scripted actions</h3>
        <p className="sl-limit">
          First look at {item.first}.{' '}
          {available
            ? 'Choose a time in either list to inspect the frame.'
            : 'Times are measured from the start of the visit.'}
        </p>
        {item.truth.length === 0 && <p>No scripted product actions.</p>}
        <ol aria-label="Action windows">
          {item.truth.map((e, i) => (
            <li key={i}>
              <span>
                {point(e.start_ms)} – {secs(e.end_ms)}
              </span>
              <span>
                {e.kind} · {e.product}
              </span>
              <span className={misses.includes(i) ? 'sl-miss' : ''}>
                {misses.includes(i) ? 'Missed' : 'Hit'}
              </span>
            </li>
          ))}
        </ol>
      </section>
      <section>
        <div role="group" aria-label="Available readings" className="sl-modes">
          {item.runs.map((r) => (
            <button key={r.mode} aria-pressed={r.mode === result.mode} onClick={() => choose(r.mode)}>
              {names[r.mode]}
            </button>
          ))}
        </div>
        <h3>Astra’s reading</h3>
        {item.id === 'd6c901f84def' && result.mode === adaptive && (
          <p>
            The hand overlaps the Apple bottle in this view. At 2.33 s Astra reported contact. The 3D
            motion stops short and the hand withdraws empty.
          </p>
        )}
        <p>
          First look {result.opening ? 'correct' : 'missed'}{' '}
          {result.basis === 'inferred' ? '· inferred' : result.basis === 'eyes' ? '· eye-supported' : ''}
          .{' '}
          {result.outcome == null
            ? 'Actions unassessed.'
            : result.outcome
              ? 'Ordered outcome correct.'
              : 'Ordered outcome missed.'}
        </p>
        {!result.events.length && result.outcome != null && <p>No scored action claims.</p>}
        <ol aria-label="Astra action times">
          {result.events.map((e, i) => (
            <li key={i}>
              {point(e.ms)}
              <span>
                {e.kind} · {e.product ?? 'unresolved'}
                <small>{e.label ?? 'No label'}</small>
              </span>
              <span className={e.matched ? '' : 'sl-miss'}>{e.matched ? 'Hit' : 'Unmatched'}</span>
            </li>
          ))}
        </ol>
        {packages.size > 0 && (
          <p className="sl-limit">
            Package mismatch for {[...packages].join(', ')}. The product score checks the drink
            independently of its container.
          </p>
        )}
        <p className="sl-limit">
          A timed hit requires the right product and action inside the scripted window. A late
          observation can still describe the correct outcome. Each observation and window can match once.
        </p>
      </section>
    </div>
  )
}

function Spending() {
  return (
    <div className="sl-video-study-grid">
      <section>
        <h3>Where the budget went</h3>
        <p>
          Estimated{' '}
          <b>
            {money(study.cost)} of {money(study.budget, 0)}
          </b>{' '}
          for {study.requests} model requests. Every workflow ran once per selected clip.
        </p>
        <Compare
          title="Workflow"
          columns={['Clips', 'Usage']}
          rows={methods.map((k) => [names[k], study.methods[k].clips, money(study.methods[k].cost)])}
        />
        <div className="sl-spend-track" aria-hidden="true">
          {methods.map((k) => (
            <span key={k} style={{ width: (100 * study.methods[k].cost) / study.budget + '%' }} />
          ))}
        </div>
        <p className="sl-limit">
          Estimates use reported token usage at Standard rates. All {study.deleted} temporary video
          uploads have confirmed deletion. Stills uses separate gaze, picture selection and action
          requests. Video lets Astra choose its reads. Every frame requests all 12 frames per second.
        </p>
        <p className="sl-limit">
          The same pilot pair counts toward the total. The runner reserved the cost of the next request
          before sending it. Only local gaze methods have been scored on the other 432 videos.
        </p>
      </section>
      <section>
        <h3>Which labels changed the score?</h3>
        <p>
          The pilot identified a color mismatch. Berry’s wrap looks pink or red. We accept either when
          only one drink matches. Missing and conflicting labels stay unresolved. Each column counts
          correct ordered outcomes across all clips run per workflow.
        </p>
        <Compare
          title="Workflow"
          columns={['Original', 'With aliases']}
          rows={methods.map((k) => {
            const r = study.methods[k]
            return [
              names[k],
              count(r.labels.original_outcomes, r.clips),
              count(r.actions.exact_outcomes, r.clips),
            ]
          })}
        />
        <p className="sl-limit">
          A can described as a bottle still counts as a packaging error. This affected{' '}
          {study.methods[adaptive].labels.package_clips} adaptive,{' '}
          {study.methods[stills].labels.package_clips} stills and{' '}
          {study.methods[dense].labels.package_clips} every-frame readings. Timing and product order use
          the same rules in both columns.
        </p>
        <p className="sl-limit">
          These are development results on six synthetic shoppers. Repeated choreography and shared
          assets limit how well these numbers predict store performance.
        </p>
      </section>
    </div>
  )
}

const examples = [
  ['292810cb83ff', 'Basket'],
  ['63c1285da8ca', 'Quick return'],
  ['006b5fb34a5f', 'Turn and return'],
] as const

function InspectionStudy({ available }: { available: boolean }) {
  const [shared, setShared] = useState(false)
  const groups = shared ? inspection.shared : inspection.methods
  const [id, setId] = useState<keyof typeof inspection.examples>('292810cb83ff')
  const sample = inspection.examples[id]
  const [request, seek] = useState({ ms: 3167 })
  const columns: [string, string] = ['Turn only', 'Turn or close']
  return (
    <div className="sl-reach-revision">
      <div className="sl-video-study-grid sl-case-review">
        <section>
          <h3>Same readings, two definitions</h3>
          <div className="sl-modes" role="group" aria-label="Inspection cohort">
            <button aria-pressed={!shared} onClick={() => setShared(false)}>
              All visits per workflow
            </button>
            <button aria-pressed={shared} onClick={() => setShared(true)}>
              {inspection.shared[adaptive].after.clips} shared visits
            </button>
          </div>
          <Compare
            title="Full sequence"
            columns={columns}
            rows={methods.map((k) => {
              const { before, after } = groups[k]
              return [names[k], count(before.path, before.clips), count(after.path, after.clips)]
            })}
          />
          <p className="sl-limit">
            A full sequence requires every action and drink in order. Product outcomes stayed correct on
            every visit. The workflows overlap.
          </p>
          <Compare
            title="Timed action F1"
            columns={columns}
            rows={methods.map((k) => [
              names[k],
              pct(groups[k].before.timed_f1),
              pct(groups[k].after.timed_f1),
            ])}
          />
          <Compare
            title="All times correct"
            columns={columns}
            rows={methods.map((k) => {
              const { before, after } = groups[k]
              return [
                names[k],
                count(before.timed_path, before.clips),
                count(after.timed_path, after.clips),
              ]
            })}
          />
          <p className="sl-limit">
            Timed F1 scores individual actions. The last table requires the full sequence and every
            timestamp inside its action window.
          </p>
        </section>
        <section>
          <h3>Adaptive video · Three examples</h3>
          <div className="sl-modes" role="group" aria-label="Inspection examples">
            {examples.map(([key, label]) => (
              <button
                key={key}
                aria-pressed={id === key}
                onClick={() => {
                  setId(key)
                  seek({ ms: inspection.examples[key].claim ?? 3167 })
                }}
              >
                {label}
              </button>
            ))}
          </div>
          {available && <Visit key={id} id={id} request={request} />}
          <div className="sl-limit">
            Inspection window {secs(sample.window.start_ms)} to {secs(sample.window.end_ms)} ·{' '}
            {sample.claim === null ? 'No inspection reported' : 'Reported at ' + secs(sample.claim)}
          </div>
          <div className="sl-inspection-steps">
            {(
              [
                ['old', 'Turn only'],
                ['new', 'Turn or close'],
                ['prediction', 'Astra'],
              ] as const
            ).map(([key, label]) => (
              <p key={key}>
                <b>{label}</b>
                {sample[key].map((act, i) => (
                  <span key={i}>
                    {i ? ' → ' : ''}
                    {act === 'inspect' ? <strong>inspect</strong> : act}
                  </span>
                ))}
              </p>
            ))}
          </div>
          <p>
            {id === '292810cb83ff'
              ? 'The can moves from 33 cm to 26 cm from the shopper’s eye on the way to the basket. Astra recorded the lift and placement. The brief approach is now required, making this the one missed adaptive sequence in the full study.'
              : id === '63c1285da8ca'
                ? 'The shopper draws the green can closer and returns it without a separate turn. Astra’s inspection now matches the answer key.'
                : 'The shopper brings the orange can close and turns it. Both definitions count one inspection.'}
          </p>
        </section>
      </div>
      <p className="sl-limit">
        All 504 lifts in this synthetic dataset bring the drink close. The score measures agreement with
        Astra’s instructions. It cannot establish shopper intent. The original turn labels remain
        available in the answer files. The other tabs show the earlier studies with turn-only scoring.
      </p>
    </div>
  )
}

export function ShopBenchAstra({ available }: { available: boolean }) {
  const [tab, select] = useState<Tab>(() =>
    new URLSearchParams(window.location.hash.split('?')[1]).get('study') === 'reach'
      ? 'revision'
      : 'inspection',
  )
  const updated = tab === 'revision'
  const aligned = tab === 'inspection'
  const result = inspection.methods[adaptive]
  const latest = revision.methods[adaptive]
  const combined = revision.combined[adaptive]
  return (
    <article className="sl-card sl-trial sl-trial-field sl-shop-astra">
      <div className="sl-bench-line">
        <div className="sl-kicker">
          <Film />
          {aligned
            ? 'ShopBench · v1.2 inspection study'
            : updated
              ? 'ShopBench · v1.1 motion study · Turn only'
              : 'ShopBench · Phase 2 · v1 · Turn only'}
        </div>
        <span className="sl-limit">
          {aligned ? (
            'Offline replay · $0 additional cost'
          ) : (
            <>
              {money(updated ? revision.cost : study.cost)} estimated ·{' '}
              {money(updated ? revision.limit : study.budget, 0)} budget
            </>
          )}
        </span>
      </div>
      {aligned ? (
        <>
          <h2>What counts as an inspection?</h2>
          <p className="sl-limit">
            {inspection.readings} saved readings · {result.after.clips} development videos · GPT-6.3
            Astra · No new requests
          </p>
          <p>
            <b>
              Adaptive video matched {result.after.path} of {result.after.clips} full sequences, up from{' '}
              {result.before.path}.
            </b>{' '}
            We now count a turn or bringing the product close, as instructed in Astra’s prompt. All{' '}
            {result.gained.length} earlier misses now pass. One basket visit changed from a pass to a
            miss.
          </p>
        </>
      ) : updated ? (
        <>
          <h2>Can Astra distinguish a stopped reach from a touch?</h2>
          <p className="sl-limit">
            {revision.readings} of {revision.planned} Astra readings · {latest.clips} adaptive videos ·
            42 local visits · Same six shoppers
          </p>
          <p>
            <b>
              Adaptive video found {latest.corrected.matched} of {latest.corrected.attempts} interrupted
              reaches
            </b>
            , up from {latest.original.matched}. Combining the {combined.fresh} new readings with{' '}
            {combined.reused} unchanged videos gives {combined.path} of {combined.total} full sequences,
            up from {study.methods[adaptive].actions.exact_paths}. All {combined.outcome} product
            outcomes still match.
          </p>
        </>
      ) : (
        <>
          <h2>How much video does Astra need?</h2>
          <p className="sl-limit">
            {study.readings} saved readings · {study.clips} distinct videos · {study.shoppers} synthetic
            shoppers · {study.scenarios} scenarios · GPT-6.3 Astra with contextual gaze
          </p>
          <p>
            <b>
              Adaptive video got {study.methods[adaptive].actions.exact_outcomes} of{' '}
              {study.methods[adaptive].clips} product outcomes right
            </b>{' '}
            with color synonyms, but only {study.methods[adaptive].actions.exact_paths} full action
            sequences. Requesting every frame cost{' '}
            {Math.round(
              100 * (study.methods[dense].cost / study.comparisons.dense.methods[adaptive].cost - 1),
            )}
            % more on the same {study.methods[dense].clips} clips and tied on timed action F1.
          </p>
        </>
      )}
      <div role="group" className="sl-bench-nav" aria-label="Astra benchmark">
        {options.map(([k, label]) => (
          <button key={k} aria-pressed={tab === k} onClick={() => select(k)}>
            {label}
          </button>
        ))}
      </div>
      {aligned && <InspectionStudy available={available} />}
      {tab === 'stills' && <Pairing denseMode={false} />}
      {tab === 'dense' && <Pairing denseMode />}
      {tab === 'gaze' && <Gaze />}
      {tab === 'review' && <Review available={available} />}
      {tab === 'revision' && <ReachRevision />}
      {tab === 'spend' && <Spending />}
    </article>
  )
}
