import { useState } from 'react'
import {
  ArrowRight,
  Download,
  ExternalLink,
  MousePointer2,
  History,
  ScanEye,
  Timer,
  Clock3,
  Hand,
  Video,
  Clapperboard,
  ScanLine,
  Scale,
} from 'lucide-react'
import head from '../docs/head-control.json'
import timing from '../docs/visit-windows.json'
import marks from '../docs/hand-timing.json'
import lift from '../docs/kit-lift.json'
import packets from '../docs/visit-replies.json'
import { downloadJson } from './portable'
import { MotionReadings } from './MotionReadings'
import triage from '../docs/triage.json'
import { ShelfReplay } from './ShelfReplay'
import { TableReplay } from './TableReplay'
import { VirtualShelf } from './VirtualShelf'
import { AfterPickup } from './AfterPickup'
import { MeasuredLink } from './MeasuredLink'
import './evidenceControls.css'

const panels = [
  ['video', 'Retail cameras', Video],
  ['shelf', 'Shelf scale', Scale],
  ['workcell', 'Real replay', Clapperboard],
  ['gaze', 'Eye trackers', ScanEye],
  ['before', 'Before pickup', Clock3],
  ['after', 'After pickup', History],
  ['motion', 'Find motion', ScanLine],
  ['timing', 'Frame timing', Timer],
  ['lift', 'Lift or hold', Hand],
] as const

export function EvidenceTabs({ study }: { study: string | null }) {
  const selected = panels.find(([tag]) => tag === study)?.[0] ?? 'video'
  return (
    <nav className="ec-tabs" aria-label="Sources of evidence">
      {panels.map(([tag, name, Icon]) => (
        <a
          key={tag}
          href={'#/shopper?view=evidence' + (tag === 'video' ? '' : '&study=' + tag)}
          aria-current={selected === tag ? 'page' : undefined}
        >
          <Icon size={16} />
          {name}
        </a>
      ))}
    </nav>
  )
}
export function EvidenceStudy({ study, test }: { study: string; test: string | null }) {
  return study === 'motion' ? (
    <MotionReadings data={triage} test={test} />
  ) : study === 'shelf' ? (
    <ShelfReplay />
  ) : study === 'workcell' ? (
    <TableReplay />
  ) : study === 'gaze' ? (
    <>
      <MeasuredLink />
      <HeadControl />
    </>
  ) : study === 'before' ? (
    <VirtualShelf />
  ) : study === 'after' ? (
    <AfterPickup />
  ) : study === 'timing' ? (
    <TimingStudy />
  ) : (
    <LiftStudy />
  )
}

function Data({ item, filename }: { item: unknown; filename: string }) {
  return (
    <button
      className="btn small-btn"
      onClick={() => downloadJson(item, 'Sightline-' + filename + '.json')}
    >
      <Download />
      Study data
    </button>
  )
}

function StudyLink({ name, url }: { name: string; url: string }) {
  return (
    <a className="text-btn" href={url} target="_blank" rel="noreferrer">
      {name} <ExternalLink size={13} />
    </a>
  )
}

export function HeadControl() {
  const [condition, task] = useState<'steady' | 'changing'>('steady')
  const [idx, pick] = useState(8)
  const entry = head[condition],
    list = entry.seconds
  const now = list[idx]
  const roof = 40
  const x = (i: number) => (600 * i) / (list.length - 1)
  const y = (d: number) => 160 - (160 * d) / roof
  return (
    <section className="se-block ec-head">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">ET3Space · One person at a workbench</div>
          <h2>What if the head turns and the gaze stays put?</h2>
          <p>
            Start with one second of measured eye direction. Keep that direction fixed in the room or
            turn it with the headset. Which shortcut stays closer to the eyes?
          </p>
        </div>
        <Data item={head} filename="head-control" />
      </div>
      <div className="sh-sheet se-article">
        <div className="se-controls">
          <div className="sh-choices">
            {(['steady', 'changing'] as const).map((k) => (
              <button
                key={k}
                aria-pressed={k === condition}
                onClick={() => {
                  task(k)
                  pick(8)
                }}
              >
                {k === 'steady' ? 'Hold centre' : 'Follow nine targets'}
              </button>
            ))}
          </div>
          <p>
            {entry.test.used} of {entry.test.frames} samples after calibration
          </p>
        </div>
        <div className="ec-plot-row">
          <div>
            <div className="ec-legend">
              <span>Turns with head</span>
              <span>Fixed in room</span>
            </div>
            <div className="ec-plot">
              {[0, 10, 20, 30, 40].map((v) => (
                <div key={v} className="ec-tick" style={{ top: (1 - v / roof) * 100 + '%' }}>
                  <span>{v}°</span>
                </div>
              ))}
              <svg
                viewBox="0 0 600 160"
                preserveAspectRatio="none"
                role="img"
                aria-label="Median angular error by second, lower is better."
                onPointerDown={(e) => {
                  const r = e.currentTarget.getBoundingClientRect()
                  pick(
                    Math.max(
                      0,
                      Math.min(
                        list.length - 1,
                        Math.round(((e.clientX - r.left) / r.width) * (list.length - 1)),
                      ),
                    ),
                  )
                }}
              >
                <line x1={x(idx)} x2={x(idx)} y1={0} y2={160} stroke="#7d90ab" strokeDasharray="5 4" />
                {(['head', 'world'] as const).map((key, j) => (
                  <polyline
                    key={key}
                    fill="none"
                    stroke={j ? '#087a66' : '#2353ec'}
                    strokeDasharray={j ? '6 4' : undefined}
                    strokeWidth={2.5}
                    vectorEffect="non-scaling-stroke"
                    points={list.map((r, i) => x(i) + ',' + y(r[key])).join(' ')}
                  />
                ))}
              </svg>
              {(['head', 'world'] as const).map((k) => (
                <i
                  key={k}
                  data-line={k}
                  style={{ left: x(idx) / 6 + '%', top: y(now[k]) / 1.6 + '%' }}
                />
              ))}
            </div>
            <input
              className="ec-seek"
              type="range"
              min={0}
              max={list.length - 1}
              step={1}
              value={idx}
              aria-label="Inspect a second"
              aria-valuetext={now.second + ' seconds'}
              onChange={(e) => pick(+e.target.value)}
            />
            <div className="se-controls ec-reading" aria-live="polite">
              <b>
                From {now.second} s · {now.n}/{now.frames} samples
              </b>
              <span>
                Head {now.head.toFixed(2)}° · Room {now.world.toFixed(2)}°
              </span>
            </div>
          </div>
          <div className="ec-note">
            <div className="sh-kicker">Median error · Full task</div>
            <h3>
              {entry.head.median.toFixed(2)}° / {entry.world.median.toFixed(2)}°
            </h3>
            <p>
              The {entry.head.median < entry.world.median ? 'head-based' : 'room-fixed'} estimate had the
              lower median error here.
            </p>
            <p>
              {condition === 'steady'
                ? 'The person tried to keep looking at the table centre. For head rotations below 10°, the head estimate stayed within 5° of measured gaze 321/438 times. At larger rotations that fell to 67/269.'
                : 'The person followed targets in sequence. Even the head estimate missed by over 10° on ' +
                  (entry.test.used - entry.head.within10) +
                  ' samples. Neighbouring shelf positions can be much closer together.'}
            </p>
          </div>
        </div>
        <p className="ec-credit">
          Each point is a one-second median. The last bin is shorter. A headset recorded these
          measurements. This check used no image model. {head.attribution}{' '}
          <StudyLink name="Dataset" url={head.source} /> ·{' '}
          <StudyLink name="CC BY 4.0" url={head.license} />. {head.changes}
        </p>
      </div>
    </section>
  )
}

type Pad = 'short' | 'long'
const metrics = [
  ['both', 'Both directions'],
  ['reach', 'Reach'],
  ['withdraw', 'Withdrawal'],
  ['prior_both', 'Inspection + both'],
] as const

function PadTime({ name, value, select }: { name: string; value: Pad; select: (k: Pad) => void }) {
  return (
    <div className="ec-pad">
      <b>{name}</b>
      <div className="sh-choices">
        {(['short', 'long'] as const).map((k) => {
          const text = k === 'short' ? '0.5 s' : '2.5 s'
          return (
            <button
              key={k}
              aria-label={name + ' ' + text}
              aria-pressed={k === value}
              onClick={() => select(k)}
            >
              {text}
            </button>
          )
        })}
      </div>
    </div>
  )
}

function ResultBar({
  value,
  total,
  label,
  accent,
}: {
  value: number
  total: number
  label: string
  accent?: boolean
}) {
  return (
    <div className="ec-bar" data-accent={accent}>
      <span>{label}</span>
      <div>
        <i style={{ width: (100 * value) / total + '%' }} />
      </div>
      <strong>
        {value} <small>/ {total}</small>
      </strong>
    </div>
  )
}

function HandTiming({
  edit,
  metric,
}: {
  edit: keyof typeof marks.edits
  metric: (typeof metrics)[number][0]
}) {
  const [start, arrival] = useState(2)
  const [end, departure] = useState(2)
  const set = marks.edits[edit]
  const grid = marks.by_edit_shifts[edit]
  const display = metrics.find(([id]) => id === metric)![1]
  const format = (ms: number) =>
    ms === 0 ? 'On time' : Math.abs(ms) + ' ms ' + (ms < 0 ? 'early' : 'late')
  const shift = (name: string, i: number, change: (k: number) => void) => (
    <label>
      {name}
      <select value={i} onChange={(e) => change(Number(e.target.value))}>
        {marks.errorsMs.map((v, j) => (
          <option key={v} value={j}>
            {format(v)}
          </option>
        ))}
      </select>
    </label>
  )
  return (
    <div className="se-layout ec-marks">
      <article className="sh-sheet se-article">
        <div className="se-controls">
          <div className="sh-kicker">Same edit · Simulated marks</div>
          <button className="text-btn" onClick={() => downloadJson(marks, 'Sightline-hand-timing.json')}>
            <Download size={15} /> Timing data
          </button>
        </div>
        <h3>What if someone marks the reach?</h3>
        <p>
          The simulation gets the hand’s timing from labels. It keeps the first and last photos. One mark
          locates the middle of the hand’s time at the shelf. Two separate marks locate arrival and the
          start of withdrawal.
        </p>
        <div className="ec-bars" aria-live="polite">
          <div className="sh-kicker">{display}</div>
          <ResultBar label="Even spacing" value={set.even[metric]} total={set.n} />
          <ResultBar label="One mark" value={set.one[metric]} total={set.n} />
          <ResultBar label="Two marks" value={set.two[metric]} total={set.n} accent />
        </div>
        <small>
          A person might miss these moments. Among {marks.contexts.pause.n} edits with a pause, one mark
          caught both directions in {marks.contexts.pause.one.both} and two in{' '}
          {marks.contexts.pause.two.both}. The test did not measure operator effort.
        </small>
        <a className="text-btn" href="#/shopper?view=try&clip=A-reachA">
          Try Mark a reach <ArrowRight size={15} />
        </a>
      </article>
      <article className="sh-sheet se-article">
        <div className="sh-kicker">Timing error · Both directions</div>
        <h3>How close do the marks have to be?</h3>
        <p>
          Move either mark early or late for all {set.n} gestures in this edit. The app chooses one
          picture 0.4 s before, one at the shelf and one 0.4 s after, as close as the samples allow.
        </p>
        <div className="ec-errors">
          {shift('Arrival', start, arrival)}
          {shift('Start back', end, departure)}
        </div>
        <div className="se-note" aria-live="polite">
          <b>
            {grid.two[start][end]} of {set.n} show both directions
          </b>
          <p>
            With the original marks, {grid.two[2][2]} caught both. Across all 25 shifts, {grid.all300}{' '}
            caught both every time.
          </p>
        </div>
        <small>
          A return mark earlier than arrival moves to arrival. These are simulated timing errors. A hand
          coming back does not establish what happened to the item.
        </small>
        <button
          className="text-btn"
          disabled={start === 2 && end === 2}
          onClick={() => {
            arrival(2)
            departure(2)
          }}
        >
          Reset mark times
        </button>
      </article>
    </div>
  )
}

function TimingStudy() {
  const [first, lead] = useState<Pad>('short')
  const [last, tail] = useState<Pad>('short')
  const [metric, score] = useState<(typeof metrics)[number][0]>('both')
  const cut = timing.edits[(first + '_' + last) as keyof typeof timing.edits]
  const edit = first === last ? first : 'mixed'
  const left = first === 'long' ? 5 : 1,
    right = last === 'long' ? 5 : 1
  return (
    <section className="se-block ec-time">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">MERL Shopping · 138 staged gestures</div>
          <h2>Which five frames catch the hand going in and out?</h2>
          <p>
            Change the edit around the same actions in 28 recordings. We checked the pictures against the
            labelled reach and withdrawal. A second reach nearby gets no credit.
          </p>
        </div>
        <Data item={timing} filename="visit-windows" />
      </div>
      <div className="se-layout">
        <article className="sh-sheet se-article">
          <div className="se-controls">
            <PadTime name="Before" value={first} select={lead} />
            <PadTime name="After" value={last} select={tail} />
          </div>
          <div className="ec-window" aria-hidden="true">
            <div style={{ flex: left }} />
            <span style={{ flex: 6 }}>Gesture</span>
            <div style={{ flex: right }} />
            {[0, 1, 2, 3, 4].map((i) => (
              <i key={i} style={{ left: i * 25 + '%' }}>
                {i + 1}
              </i>
            ))}
          </div>
          <small>
            Illustration of even spacing around a three-second gesture. Actual durations vary.
          </small>
          <div className="se-note">
            <b>
              Even spacing · {cut.even.both} of {cut.n} caught both
            </b>
            <p>
              {edit === 'short'
                ? 'A close trim allowed all five pictures to cover the gesture and its immediate context.'
                : edit === 'long'
                  ? 'Extra footage pushed the samples farther apart. They often landed before or after the movement.'
                  : 'Extra footage on one side changed the sample times, even though the movement stayed the same.'}
            </p>
          </div>
          <a className="text-btn" href="#/shopper?view=try">
            Trim a visit yourself <ArrowRight size={15} />
          </a>
        </article>
        <article className="sh-sheet se-article">
          <div className="se-controls">
            <h3>Pictures showing</h3>
            <select
              aria-label="Gesture coverage"
              value={metric}
              onChange={(e) => score(e.target.value as typeof metric)}
            >
              {metrics.map(([k, name]) => (
                <option key={k} value={k}>
                  {name}
                </option>
              ))}
            </select>
          </div>
          <div className="ec-bars" aria-live="polite">
            <ResultBar value={cut.even[metric]} total={cut.n} label="Even spacing" accent />
            <ResultBar value={cut.poses[metric]} total={cut.n} label="Key views" />
            <ResultBar value={cut.motion[metric]} total={cut.n} label="Motion picks" />
          </div>
          <p>
            {metric === 'prior_both'
              ? 'Picture 1 must be inside a shelf inspection. That label gives no eye direction. Pictures 2–5 must show both hand movements.'
              : 'The target phase must appear in pictures 2–5, at least two frames inside the label boundaries. Picture 1 is reserved for the earlier look.'}
          </p>
          <small>
            All four edits combined, even spacing caught both in 302/552 windows, key views in 142 and
            motion in 124. Fifteen people contributed repeated actions. We used OpenCV samples at 12 Hz
            with the browser’s selection code.{' '}
            <StudyLink
              name="MERL"
              url="https://www.merl.com/research/highlights/merl-shopping-dataset"
            />
          </small>
        </article>
      </div>
      <HandTiming edit={(first + '_' + last) as keyof typeof marks.edits} metric={metric} />
      <div className="sh-sheet se-article">
        <div className="se-controls">
          <div className="sh-kicker">Separate test · 14 animations</div>
          <button
            className="text-btn"
            onClick={() => downloadJson(packets, 'Sightline-exported-answers.json')}
          >
            <Download size={15} />
            Recorded answers
          </button>
        </div>
        <h3>Spotting a pause is a different problem</h3>
        <div className="ec-bars">
          <ResultBar label="Key views" total={4} value={packets.summary.poses.supported_pull} accent />
          <ResultBar label="Even spacing" total={4} value={packets.summary.even.supported_pull} />
        </div>
        <p>
          These bars require the correct answer and a clear view of the entire can off the shelf. In the
          four returns, both selections led Astra to the correct answer. Only key views showed full
          clearance. The other pictures still showed a partial pull.
        </p>
        <small>
          We developed key views on these animations. The 19 distinct export packets reuse pictures. Two
          opening looks and seven scripted endings cannot measure real store accuracy.
        </small>
        <a className="text-btn" href="#/shopper?view=try&clip=A-reachB">
          <MousePointer2 size={15} />
          Compare selections on the crossed visit
        </a>
      </div>
    </section>
  )
}

function LiftStudy() {
  const [when, set] = useState<'all' | 'early' | 'late'>('all')
  const [rule, choose] = useState<'proximity' | 'hand' | 'object' | 'joint'>('hand')
  const rows = lift.test[when].methods
  const row = rows[rule]
  const rules = [
    ['proximity', 'Overlap'],
    ['hand', 'Hand rise'],
    ['object', 'Object rise'],
    ['joint', 'Both rise'],
  ] as const
  const misses = row.lift.hold + row.lift.unknown
  return (
    <section className="se-block">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">KIT Bimanual Actions · 1,036 approaches</div>
          <h2>Can a grip pass for a lift?</h2>
          <p>
            Compare four rules on tracked hands and objects in kitchen and workshop tasks. Change when
            the check starts. The reference labels identify which hand approached and when.
          </p>
        </div>
        <Data item={lift} filename="kit-lift" />
      </div>
      <div className="sh-sheet se-article">
        <div className="se-controls">
          <div className="sh-choices">
            {rules.map(([k, label]) => (
              <button key={k} onClick={() => choose(k)} aria-pressed={rule === k}>
                {label}
              </button>
            ))}
          </div>
          <select
            aria-label="Time relative to approach end"
            value={when}
            onChange={(e) => set(e.target.value as typeof when)}
          >
            <option value="early">5 frames early</option>
            <option value="all">At approach end</option>
            <option value="late">5 frames late</option>
          </select>
        </div>
        <div className="ec-plot-row">
          <div className="ec-bars ec-lift" aria-live="polite">
            <div className="sh-kicker">Among actual lifts</div>
            <ResultBar label="Found" value={row.lift.lift} total={696} accent />
            <ResultBar label="Called hold" value={row.lift.hold} total={696} />
            <ResultBar label="No answer" value={row.lift.unknown} total={696} />
            <div className="sh-kicker">Among actual holds</div>
            <ResultBar label="False lifts" value={row.hold.lift} total={340} />
            <ResultBar label="Called hold" value={row.hold.hold} total={340} accent />
            <ResultBar label="No answer" value={row.hold.unknown} total={340} />
          </div>
          <div className="ec-note">
            <div className="sh-kicker">
              {rules.find(([k]) => k === rule)![1]} · {when === 'all' ? 'At approach end' : when}
            </div>
            <h3>{row.hold.lift} false lifts</h3>
            <p>
              The same rule missed {misses} lifts. Keep a later picture of the item itself before
              counting a removal.
            </p>
            <p>
              At the annotated time, waiting for hand rise cut false alarms from 293 to 28. It also
              missed 453 of 696 lifts.
            </p>
            <p>
              When a track was missing the rule withheld an answer. We kept these cases in both totals.
            </p>
          </div>
        </div>
        <small>
          We set thresholds on two people and two tasks. These results use four other people on seven
          other tasks. Each rule saw six frames before the chosen time and ten after. This check uses 3D
          tracks and hand labels without Astra. {lift.credit}{' '}
          <StudyLink url={lift.source} name="Source" />
        </small>
      </div>
    </section>
  )
}
