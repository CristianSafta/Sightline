import { useState } from 'react'
import { ArrowRight, Check, Download, RotateCcw, X } from 'lucide-react'
import type { ActionRoute } from './Actions'
import { downloadJson } from './portable'
import {
  labels,
  localComparison,
  routes,
  stream,
  results,
  picked,
  presentation,
  delta,
  paired,
  pct,
  fpDelta,
  reachChange,
  type Base,
  type Method,
} from './stream'
import './stream.css'

const { methods, minutes, proposals, grid, frontier, total, outcome } = results
const title = {
  miss: 'Fewer false alerts, six more missed reaches',
  inconclusive: 'The two-frame result is inconclusive',
  larger_test: 'The two-frame check warrants a larger trial',
} as const
const notes = {
  gate: 'Send all local motion candidates to a reviewer.',
  strict:
    'Keep only the candidates above the local vote threshold selected on eight development recordings.',
  two: 'Ask Astra about the latest image using another from 0.53 seconds earlier. Keep only a reach.',
  five: 'Ask Astra the same question with three intermediate images added.',
  confirm_two: 'Ask Astra only about candidates that pass the local cutoff. Both must agree.',
  confirm_five: 'Ask Astra only about candidates that pass the local cutoff. Both must agree.',
  rescue_two:
    'Keep the strict local alerts and ask Astra about the remainder. Either can retain an alert.',
  rescue_five:
    'Keep the strict local alerts and ask Astra about the remainder. Either can retain an alert.',
}
const digits = (n: number) => n.toFixed(1).replace('-', '−')
type CI = { low: number | null; high: number | null; undefined: number }
function interval(ci: CI, suffix: string) {
  return ci.low == null || ci.high == null
    ? 'Insufficient data'
    : '95% interval ' +
        digits(ci.low) +
        ' to ' +
        digits(ci.high) +
        suffix +
        (ci.undefined ? ' · ' + ci.undefined + ' draws undefined' : '')
}

function Target({
  value,
  cut,
  measure,
  suffix,
  band,
}: {
  value: number | null
  cut: number
  measure: string
  suffix: string
  band: CI
}) {
  const ok = value !== null && value >= cut
  return (
    <div className="stream-goal" data-met={ok}>
      <div className="act-row">
        <h3>{measure}</h3>
        {ok ? <Check aria-label="Point target met" /> : <X aria-label="Point target missed" />}
      </div>
      <strong>{value == null ? '—' : delta(value) + suffix}</strong>
      <p>{interval(band, suffix)}</p>
    </div>
  )
}

function MainResult() {
  const read = methods.two
  return (
    <section className="panel stream-intro">
      <div>
        <span className="badge">Primary test · First second</span>
        <h2>{title[outcome as keyof typeof title]}</h2>
        <p>
          In {minutes} minutes of staged shopping, Astra kept {read.alerts} of {proposals} local alerts.
          False alerts fell from {methods.gate.fp} to {read.fp}. Timely detections also fell, from{' '}
          {methods.gate.tp}
          to {read.tp} of {total} reaches.
        </p>
        <p>
          The two-frame check missed the recall target. It still caught seven more reaches than the
          strict local filter with 24 fewer false alerts.
        </p>
      </div>
      <div className="stream-targets">
        <Target
          value={fpDelta(read, methods.strict)}
          band={paired.strict_to_two.false_reduction_pct}
          measure="False alerts cut vs strict filter"
          cut={25}
          suffix="%"
        />
        <Target
          value={reachChange(read, methods.gate)}
          band={paired.gate_to_two.recall_pp}
          measure="Recall vs all triggers"
          cut={-5}
          suffix=" pp"
        />
        <p>
          We required at least 25% fewer false alerts than the strict filter and at most 5 percentage
          points of recall loss versus all triggers. Both 95% intervals must also meet their targets.
        </p>
      </div>
    </section>
  )
}

function LoadStudy({ method, choose }: { method: Method; choose: (m: Method) => void }) {
  const [whole, toggle] = useState(false)
  const current = presentation(method, whole)
  return (
    <section className="panel stream-review">
      <header className="act-row">
        <div>
          <h2>What reaches a reviewer?</h2>
          <p>Choose a rule. Each bar shows the number of alerts across the same twelve recordings.</p>
        </div>
        <div className="act-segments" role="group" aria-label="Scoring window">
          {['First second', 'Whole reach'].map((s, i) => (
            <button key={s} aria-pressed={whole === !!i} onClick={() => toggle(!!i)}>
              {s}
            </button>
          ))}
        </div>
      </header>
      <div className="stream-body">
        <div className="stream-list">
          <div className="stream-key">
            <span>Rule</span>
            <span>Hit</span>
            <span>False</span>
            <span>Total</span>
          </div>
          {routes.map((m) => {
            const v = presentation(m, whole)
            return (
              <button
                key={m}
                onClick={() => choose(m)}
                aria-pressed={method === m}
                aria-label={labels[m] + ', ' + v.tp + ' hits, ' + v.fp + ' false alerts'}
              >
                <span>{labels[m]}</span>
                <span className="stream-track" aria-hidden="true">
                  <i style={{ width: pct(v.tp / proposals) }}></i>
                  <i style={{ width: pct(v.fp / proposals) }}></i>
                </span>
                <b>{v.alerts}</b>
              </button>
            )
          })}
          <p>
            {whole
              ? 'The longer scoring window credits a trigger at any point within the reach. This sensitivity check leaves the alerts and workload unchanged.'
              : 'A hit needs an active reach that started less than one second earlier. Each reach earns at most one hit. Duplicate and late alerts count as false.'}
          </p>
        </div>
        <section className="stream-focus" aria-live="polite">
          <h3>{labels[method]}</h3>
          <p>{notes[method]}</p>
          <dl>
            <div>
              <dt>Hits</dt>
              <dd>
                {current.tp}/{total}
              </dd>
            </div>
            <div>
              <dt>Misses</dt>
              <dd>{current.fn}</dd>
            </div>
            <div>
              <dt>False alerts</dt>
              <dd>{current.fp}</dd>
            </div>
            <div>
              <dt>Recall</dt>
              <dd>{pct(current.recall)}</dd>
            </div>
            <div>
              <dt>Precision</dt>
              <dd>{pct(current.precision)}</dd>
            </div>
            <div>
              <dt>False / min</dt>
              <dd>{current.perMinute.toFixed(2)}</dd>
            </div>
          </dl>
          <p className="stream-cost">
            <b>{current.calls}</b> Astra requests · <b>{current.images}</b> images
          </p>
          <p>
            {current.calls > 0
              ? 'Workload if only this rule ran. The detector always runs locally.'
              : 'This rule uses the local detector alone.'}
          </p>
          {!whole && current.tp > 0 && (
            <p>
              Median delay to the trigger <b>{Number(current.median_delay_s).toFixed(2)} s</b>.
              Processing and service latency are excluded.
            </p>
          )}
        </section>
      </div>
    </section>
  )
}

function Sweep({ method }: { method: Method }) {
  const [v, cut] = useState(38)
  const pick = frontier[v]
  const other = methods[method]
  const { minFalse, maxHit } = localComparison(other)
  const top = Math.max(5, Math.ceil(total / 10) * 10)
  const right = Math.max(5, Math.ceil(methods.gate.fp / 10) * 10)
  const x = (n: number) => 47 + (418 * n) / right
  const y = (n: number) => 242 - (206 * n) / top
  const mark = (p: Base) => x(p.fp) + ',' + y(p.tp)
  const ticks = [0, 1, 2, 3, 4, 5]
  return (
    <section className="panel stream-sweep">
      <h2>Could a local threshold do the job?</h2>
      <p>
        The line shows every cutoff from 0 to 96 on these same triggers. Higher and further left is
        better.
      </p>
      <div className="stream-body">
        <figure>
          <svg
            role="img"
            aria-label={
              'Local cutoff ' +
              v +
              ' retained ' +
              pick.tp +
              ' reaches with ' +
              pick.fp +
              ' false alerts. ' +
              labels[method] +
              ' retained ' +
              other.tp +
              ' with ' +
              other.fp +
              ' false alerts.'
            }
            viewBox="0 0 490 297"
          >
            <g fontSize="14" fill="#596880">
              <text x="47" y="16">
                Reaches caught within 1 s
              </text>
              {ticks.map((i) => (
                <g key={i}>
                  <line
                    x1="47"
                    x2={x(right)}
                    y1={y((i * top) / 5)}
                    y2={y((i * top) / 5)}
                    stroke="#dce3ed"
                  />
                  <text x="35" y={y((i * top) / 5) + 5} textAnchor="end">
                    {(i * top) / 5}
                  </text>
                  <text x={x((i * right) / 5)} y="263" textAnchor="middle">
                    {(i * right) / 5}
                  </text>
                </g>
              ))}
              <text x="255" y="290" textAnchor="middle">
                False alerts in {minutes} minutes
              </text>
            </g>
            <polyline
              points={frontier.map(mark).join(' ')}
              stroke="#2454db"
              fill="none"
              strokeWidth="2.5"
              strokeLinejoin="round"
            />
            {frontier.map((p, i) => (
              <circle key={i} cx={x(p.fp)} cy={y(p.tp)} r="2.5" fill="#2454db" />
            ))}
            <circle
              cx={x(pick.fp)}
              cy={y(pick.tp)}
              r="9"
              fill="#fff"
              stroke="#2454db"
              strokeWidth="3.5"
            />
            <rect
              x="-5"
              y="-5"
              width="10"
              height="10"
              fill="#aa4d16"
              transform={'translate(' + mark(other) + ') rotate(45)'}
            />
          </svg>
        </figure>
        <div>
          <div className="act-row">
            <h3>Local cutoff · {v} / 96</h3>
            <button className="text-btn" disabled={v === 38} onClick={() => cut(38)}>
              <RotateCcw />
              Reset to 38
            </button>
          </div>
          <input
            aria-label="Local vote cutoff"
            type="range"
            step="1"
            min="0"
            max="96"
            value={v}
            onChange={(e) => cut(Number(e.target.value))}
          />
          <div className="stream-points">
            <div>
              <span>Local at {v}</span>
              <b>
                {pick.tp} hits · {pick.fp} false
              </b>
            </div>
            <div>
              <span>{labels[method]}</span>
              <b>
                {other.tp} hits · {other.fp} false
              </b>
            </div>
          </div>
          <p>
            Each trigger carries two votes from each of 48 decision trees. A trigger survives when the
            positive vote count is at least the cutoff. Only <strong>38</strong> was chosen on the
            development set.
          </p>
          <p>
            With at most <b>{other.fp}</b> false alerts, the local filter caught at most <b>{maxHit}</b>{' '}
            reaches. Catching at least <b>{other.tp}</b> required <b>{minFalse}</b> or more false alerts.
            This chart always uses the first second.
          </p>
        </div>
      </div>
    </section>
  )
}

function ReadingNotes() {
  return (
    <section className="panel stream-notes">
      <div className="act-row">
        <h2>What the camera had a chance to see</h2>
        <button className="btn" onClick={() => downloadJson(stream, 'Sightline-alerts.json')}>
          <Download />
          Alert data
        </button>
      </div>
      <div className="stream-facts">
        <div>
          <strong>
            {methods.gate.tp}/{total}
          </strong>
          <h3>Within reach of the detector</h3>
          <p>
            Even a perfect filter misses {total - methods.gate.tp} labelled reaches because the local
            detector never offered a timely opportunity.
          </p>
        </div>
        <div>
          <strong>
            {grid.minimum}–{grid.maximum}
          </strong>
          <h3>Every three seconds</h3>
          <p>
            Perfect recognition at 20 checks per minute would catch {digits(grid.mean)} reaches on
            average. We tried all 90 starting offsets on the 30 fps clock.
          </p>
        </div>
        <div>
          <strong>
            {results.short}/{total}
          </strong>
          <h3>Shorter than 0.7 seconds</h3>
          <p>
            We counted even brief movements. Two frames caught {methods.two.short_tp} of these. Five
            caught {methods.five.short_tp}.
          </p>
        </div>
      </div>
      <details>
        <summary>Clock, source and limits</summary>
        <p>
          MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. Twelve unseen
          participants in this internal test each contribute one minute from the publisher’s training
          split. Eight other people supplied the local training examples. The camera and scene stay the
          same. Astra’s prior exposure is unknown.
        </p>
        <p>
          The detector looks at the stream ten times a second. It needs three consecutive positive ticks
          and has a one-second cooldown. It offers at most 20 triggers per minute. {results.over_cap}{' '}
          further candidates exceeded that cap. No future frames are used. Every trigger has two
          independent GPT-6.3 Astra readings in Codex, one each from two and five images ending at the
          trigger. Only “reach” retains an alert.
        </p>
        <p>
          Each trigger can match one labelled event. Ties go to the earliest deadline. We pooled counts
          and resampled the twelve participants together across methods 20,000 times. The intervals
          describe this small sample. They cannot forecast activity at another shop. The two-frame
          decision also requires at least 20 strict false alerts to support a larger trial.
        </p>
        <p>
          A reach alone cannot demonstrate contact, item removal, a purchase or intent. Alerts here are a
          research queue. Service delay and real review costs remain unmeasured.
        </p>
        <a
          className="text-btn"
          rel="noreferrer"
          target="_blank"
          href="https://www.merl.com/research/highlights/merl-shopping-dataset"
        >
          Publisher’s dataset <ArrowRight />
        </a>
      </details>
    </section>
  )
}

export function StreamStudy({ query, replaceView }: ActionRoute) {
  const method = picked(query.get('rule'))
  return (
    <>
      <MainResult />
      <LoadStudy method={method} choose={(m) => replaceView('study=alerts&rule=' + m)} />
      <Sweep method={method} />
      <ReadingNotes />
    </>
  )
}
