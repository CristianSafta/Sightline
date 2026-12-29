import { useState } from 'react'
import { ArrowRight, Download, ArrowUpRight } from 'lucide-react'
import pilot from '../docs/action-pilot.json'
import held from '../docs/action-test.json'
import { percent } from './utils'
import { downloadJson } from './portable'
import type { ActionRoute } from './Actions'
import './movement.css'

const { arms, contrasts, workload, n } = held.results
const methods = ['still', 'ends', 'forward', 'replay'] as const
type Method = (typeof methods)[number]
const names = {
  still: 'One still',
  ends: 'Two endpoints',
  forward: 'Five frames',
  replay: 'Still first',
}
const brief = {
  still: 'Classify the centre image by itself.',
  ends: 'Infer the middle from two images taken 0.53 seconds apart. The reader never sees the centre.',
  forward: 'Use the centre and four surrounding images, spaced 0.13 seconds apart.',
  replay:
    'Start with the still. For the 42 hand calls, replace the answer with the endpoints result, including unknowns. This was a replay of saved replies.',
}
const tasks = ['All actions', 'Direction', 'Hand activity'] as const
type Metric = (typeof tasks)[number]
const labels = [
  'Between labels',
  'Reaching in',
  'Withdrawing',
  'Hand inside',
  'Inspecting item',
  'Inspecting shelf',
  'Unknown',
]
const short = ['Other', 'In', 'Out', 'Inside', 'Item', 'Shelf', '?']
const findings = {
  'All actions':
    'Five frames and the still-first rule tied at 65 correct. Each got seven moments right that the other missed.',
  Direction:
    'Two frames identified all 30 reaches and withdrawals. Of the 33 times Astra called a direction, 30 matched. Two hands were already inside the shelf and one person was inspecting it.',
  'Hand activity':
    'A still flagged 42 of 45 hand interactions and raised no false hand calls among the other 42 moments.',
}
const groups = {
  'All actions': 'Six actions · 87 moments',
  Direction: 'Exact direction · 30 moments',
  'Hand activity': 'Any hand phase · 45 moments',
}
const descriptions = {
  'All actions': 'Match the original label exactly. Unknown is counted as a miss.',
  Direction:
    'Include only actual reaches and withdrawals. Check the other 57 moments for false direction calls.',
  'Hand activity':
    'Count reaching, withdrawing or keeping a hand inside as a hit for any of those three labels. Check the other 42 moments for false hand calls.',
}
function measure(k: Method, metric: Metric) {
  const r = arms[k],
    m = r.matrix
  const ix = metric === 'Direction' ? [1, 2] : [1, 2, 3]
  if (metric === 'All actions') return { hit: r.correct, total: n, unknown: r.unknown, extra: null }
  const { hit, total } =
    metric === 'Direction'
      ? { hit: r.direction.correct, total: r.direction.n }
      : { hit: r.hand.hit, total: r.hand.n }
  return {
    hit,
    total,
    unknown: ix.reduce((s, i) => s + m[i][6], 0),
    extra: m.reduce((s, row, i) => (ix.includes(i) ? s : s + ix.reduce((t, j) => t + row[j], 0)), 0),
  }
}
const pct = (x: number) => x.toFixed(1).replace('-', '−')
const delta = (x: number) => (x > 0 ? '+' : '') + pct(x)

export function MovementStudy({ query, replaceView }: ActionRoute) {
  const selected = methods.find((m) => m === query.get('method')) ?? 'ends'
  const metric = tasks.find((m) => m === query.get('metric')) ?? 'All actions'
  const change = (k: Method, t: Metric) =>
    replaceView(new URLSearchParams({ study: 'motion', method: k, metric: t }).toString())
  const selectedScore = measure(selected, metric)
  return (
    <>
      <div className="move-grid">
        <section className="panel move-comparison">
          <header className="act-row">
            <div>
              <h2>How many frames does Astra need?</h2>
              <p>MERL Shopping · 15 new participants · 87 selected moments</p>
            </div>
            <span className="badge">Staged video</span>
          </header>
          <div className="act-segments" role="group" aria-label="Scoring question">
            {tasks.map((t) => (
              <button key={t} aria-pressed={metric === t} onClick={() => change(selected, t)}>
                {t}
              </button>
            ))}
          </div>
          <div className="act-row">
            <h3>{groups[metric]}</h3>
            <div className="move-legend">
              <span>Correct</span>
              <span>Wrong</span>
              <span>Unknown</span>
            </div>
          </div>
          <div className="move-bars" role="group" aria-label="Evidence per moment">
            {methods.map((k) => {
              const { hit, total, unknown } = measure(k, metric)
              const wrong = total - hit - unknown
              return (
                <button
                  key={k}
                  aria-pressed={k === selected}
                  aria-label={
                    names[k] +
                    ', ' +
                    hit +
                    ' correct out of ' +
                    total +
                    ', ' +
                    wrong +
                    ' wrong, ' +
                    unknown +
                    ' unknown'
                  }
                  onClick={() => change(k, metric)}
                >
                  <b>{names[k]}</b>
                  <span className="move-track" aria-hidden="true">
                    <i style={{ width: percent(hit / total, 4) }} />
                    <i style={{ width: percent(wrong / total, 4) }} />
                    <i style={{ width: percent(unknown / total, 4) }} />
                  </span>
                  <span className="mono">
                    {hit} / {total}
                  </span>
                  <strong>{percent(hit / total, 1)}</strong>
                </button>
              )
            })}
          </div>
          <p>{descriptions[metric]}</p>
          <p className="move-fact" aria-live="polite">
            {findings[metric]}
          </p>
        </section>

        <aside className="panel move-method" aria-live="polite">
          <h2>{names[selected]}</h2>
          <p>{brief[selected]}</p>
          <div className="move-window" aria-label="Sampling diagram">
            {[-267, -133, 0, 133, 267].map((ms, i) => {
              const inner = i === 0 || i === 4
              const show = selected === 'forward' || (selected === 'ends' ? inner : i === 2)
              return (
                <div key={ms}>
                  <i className={show ? 'used' : selected === 'replay' && inner ? 'extra' : ''}>
                    {show ? '✓' : selected === 'replay' && inner ? '2' : ''}
                  </i>
                  <span>{ms === 0 ? 'Now' : (ms > 0 ? '+' : '') + ms}</span>
                </div>
              )
            })}
          </div>
          <small>
            Milliseconds from the centre{selected === 'replay' ? ' · 2 marks the second read' : ''}
          </small>
          <div className="move-values">
            <div>
              <b>{selectedScore.hit}</b>
              <small>Correct</small>
            </div>
            <div>
              <b>{selectedScore.total - selectedScore.hit - selectedScore.unknown}</b>
              <small>Wrong</small>
            </div>
            <div>
              <b>{selectedScore.unknown}</b>
              <small>Unknown</small>
            </div>
          </div>
          {selectedScore.extra !== null ? (
            <p>
              <strong>
                {selectedScore.extra} false {metric === 'Direction' ? 'direction' : 'hand'} calls
              </strong>{' '}
              in {n - selectedScore.total} other moments.
            </p>
          ) : (
            <p>
              Of {n - arms[selected].unknown} answered moments, {percent(arms[selected].conditional, 1)}{' '}
              matched the label.
            </p>
          )}
          <div className="act-row move-cost">
            <strong>{workload[selected][0]} images</strong> <span>{workload[selected][1]} requests</span>
          </div>
          <small>Full 87-moment workload. Actual billing and speed may differ.</small>
          <a href="#/actions?study=alerts" className="text-btn">
            Test continuous video <ArrowRight />
          </a>
          <a href="#/actions?study=clip" className="text-btn">
            Try a sequence <ArrowRight />
          </a>
        </aside>
      </div>
      <Outcomes method={selected} choose={(k) => change(k, metric)} />
      <PairedChange />
      <Methods />
    </>
  )
}

function Outcomes({ method, choose }: { method: Method; choose: (method: Method) => void }) {
  const [label, select] = useState(1)
  const row = arms[method].matrix[label]
  const total = row.reduce((a, b) => a + b, 0)
  return (
    <section className="panel move-outcomes">
      <header className="act-row">
        <div>
          <h2>Where the answers go wrong</h2>
          <p>Choose a reference action to inspect all seven possible answers.</p>
        </div>
        <label>
          Reader setup
          <select value={method} onChange={(e) => choose(e.target.value as Method)}>
            {methods.map((k) => (
              <option key={k} value={k}>
                {names[k]}
              </option>
            ))}
          </select>
        </label>
      </header>
      <div className="move-table">
        <div className="move-matrix">
          <table>
            <caption>Reader answers · {names[method]}</caption>
            <thead>
              <tr>
                <th scope="col">Reference</th>
                {labels.map((t, i) => (
                  <th key={t} scope="col" title={t} aria-label={t}>
                    <span>{short[i]}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {arms[method].matrix.map((counts, i) => (
                <tr key={i} data-current={label === i}>
                  <th scope="row">
                    <button aria-pressed={label === i} onClick={() => select(i)}>
                      {labels[i]}
                    </button>
                  </th>
                  {counts.map((v, j) => (
                    <td
                      key={j}
                      className={v ? (i === j ? 'good' : j === 6 ? 'abstain' : 'miss') : ''}
                      title={labels[i] + ' → ' + labels[j] + ' · ' + v}
                    >
                      {v || '·'}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="move-row" aria-live="polite">
          <small>{names[method]} · All actions</small>
          <h3>{labels[label]}</h3>
          <strong>
            {row[label]} / {total} correct
          </strong>
          <p>
            {row[label] === total
              ? 'Every example of this reference action was identified. This says nothing about false calls on other actions.'
              : 'The remaining answers appear below.'}
          </p>
          {row.map((v, j) =>
            j !== label && v ? (
              <div key={j} className="act-row">
                <span>{labels[j]}</span>
                <b>{v}</b>
              </div>
            ) : null,
          )}
        </div>
      </div>
      <p>
        Counts include all 87 moments. Dots mean zero. The original labels describe actions, with “Other”
        for internal gaps between labelled actions and “?” for an unknown reply.
      </p>
    </section>
  )
}

const compareKeys = [
  ['ends_to_forward', 'Two endpoints → Five frames'],
  ['still_to_forward', 'One still → Five frames'],
  ['still_to_ends', 'One still → Two endpoints'],
  ['replay_to_forward', 'Still first → Five frames'],
] as const
function PairedChange() {
  const [idx, select] = useState(0)
  const [key] = compareKeys[idx]
  const r = contrasts[key]
  const put = (v: number) => percent((v + 10) / 35, 4)
  return (
    <section className="panel move-change">
      <div className="act-row">
        <div>
          <h2>When a second method changes the answer</h2>
          <p>All six labels · Same moments · Unknowns count as misses</p>
        </div>
        <label>
          Paired comparison
          <select value={idx} onChange={(e) => select(Number(e.target.value))}>
            {compareKeys.map(([k, title], i) => (
              <option key={k} value={i}>
                {title}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="move-paired" aria-live="polite">
        <div>
          <h3>{delta(r.delta_pp)} percentage points</h3>
          <p>
            95% interval from {pct(r.low_pp)} to {pct(r.high_pp)} points.
          </p>
          <div className="move-interval" aria-hidden="true">
            <em style={{ left: put(0) }} />
            <span style={{ left: put(r.low_pp), width: percent((r.high_pp - r.low_pp) / 35, 4) }} />
            <i style={{ left: put(r.delta_pp) }} />
            {[-10, 0, 10, 20, 25].map((mark) => (
              <b key={mark} style={{ left: put(mark) }}>
                {mark > 0 ? '+' : ''}
                {mark}
              </b>
            ))}
          </div>
        </div>
        <div className="move-counts">
          <div>
            <b>{r.gained}</b>Gained
          </div>
          <div>
            <b>{r.lost}</b>Lost
          </div>
          <div>
            <b>{r.both}</b>Both right
          </div>
          <div>
            <b>{r.neither}</b>Both missed
          </div>
        </div>
      </div>
      <p>
        Across 15 participants, the second method improved the count for {r.participants.up}, tied for{' '}
        {r.participants.same} and dropped for {r.participants.down}. The interval resamples people 20,000
        times. It cannot account for a different store, camera or model.
      </p>
      {idx === 0 && (
        <p className="move-fact">
          Five frames recovered three gaps and two shelf inspections, but missed one reach and one
          withdrawal that two frames got right. We set a five-point margin in advance. The upper limit
          exceeds it, so the study cannot establish that two frames are close enough to five.
        </p>
      )}
    </section>
  )
}

function Methods() {
  const { reference, motion } = held
  const earlier = pilot.results.across.all
  const stable = reference.stable
  const range = Object.values(reference.phases).map((p) => p.correct)
  return (
    <section className="panel move-notes">
      <h2>What the comparison covers</h2>
      <div className="act-summary">
        <p>
          <strong>Specialist model.</strong> The publisher’s trained model matched{' '}
          {stable.reference.correct}/{reference.n}. Five-frame Astra matched {stable.forward.correct}/
          {reference.n} on the same moments. These cases agree on timing and pass a recording length
          check. Across all {reference.same_chunk.reference.n} windows where eight timing interpretations
          agreed, the specialist matched {reference.same_chunk.reference.correct} and five-frame Astra
          matched {reference.same_chunk.forward.correct}. With each interpretation applied separately to
          all 87 moments, the specialist matched {Math.min(...range)}–{Math.max(...range)}. It sees more
          time and uses labelled training data.
        </p>
        <p>
          <strong>Local motion.</strong> A Lucas–Kanade tracker on the 30 known reaches and withdrawals
          got {motion.motion_ends.correct} right from two frames and {motion.motion_forward.correct}{' '}
          right from five. It withheld {motion.motion_ends.unknown} and {motion.motion_forward.unknown}{' '}
          respectively. It had a two-direction task. The tracker often lacked enough consistent moving
          points.
        </p>
      </div>
      <details>
        <summary>Participant selection, earlier pilot and limitations</summary>
        <p>
          The earlier six-person pilot found {earlier.still.correct}/36 correct from a still and{' '}
          {earlier.forward.correct}/36 using five frames. The follow-up fixed its rules before testing 15
          different people on the same camera. Three people had no qualifying product inspection. The two
          sets stay separate.
        </p>
        <p>
          We used the first recording for each participant and at most one clean, labelled interval per
          action, including eligible gaps. We took the midpoint of runs at least 21 frames long. This
          favours clear, sustained examples. Other activity is underrepresented. The 261 separate GPT-6.3
          Astra contexts saw one assignment each. The replay reuses those answers.
        </p>
        <p>
          One recording extends well beyond the last listed thumbnail. This raises a timing concern for{' '}
          {reference.length_warnings} moments. Two already fell outside the set of matching windows. The
          extra check removes the remaining four. A long recording does not by itself prove misalignment.
        </p>
        <p>
          The test uses future frames and known action times. It does not measure event detection,
          real-time service performance or a live store’s false alert rate. Training overlap is unknown.
          The demo includes counts only.
        </p>
        <a
          href="https://www.merl.com/research/highlights/merl-shopping-dataset"
          target="_blank"
          rel="noreferrer"
          className="text-btn"
        >
          MERL Shopping · Singh et al. <ArrowUpRight />
        </a>
      </details>
      <div className="inline wrap">
        <button className="btn" onClick={() => downloadJson(held, 'Sightline-actions-test.json')}>
          <Download />
          Follow-up counts
        </button>
        <button className="btn" onClick={() => downloadJson(pilot, 'Sightline-actions-pilot.json')}>
          <Download />
          Pilot counts
        </button>
      </div>
    </section>
  )
}
