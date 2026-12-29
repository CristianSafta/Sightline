import { useMemo, useState, useRef } from 'react'
import { ArrowLeft, ArrowRight, Check, Download, MapPin, ScanLine, ZoomIn } from 'lucide-react'
import { downloadJson } from './portable'
import type { ActionRoute } from './Actions'
import {
  chosen,
  data,
  filterName,
  filters,
  focusBounds,
  fullReport,
  owlReport,
  detectors,
  maskBytes,
  methods,
  methodHints,
  methodsTitle,
  normal,
  photoOf,
  recoveryUrl,
  setupFor,
  shape,
  stricter,
  single,
  routes,
  type Focus,
  type Reader,
  type Trial,
  type Grade,
} from './recover'
import './recovery.css'

const status: Record<Grade, string> = {
  hit: 'On the can',
  off: 'Outside mask',
  false: 'Wrong product',
  withheld: 'No point',
  invalid: 'Invalid reply',
}
const groupTitle = {
  target: 'Can visible',
  excluded: 'Visibility uncertain',
  distractor: 'Can absent from scene',
}
type Move = (next: Partial<Focus>) => void
const colour = (t: Trial, method: Reader) => {
  const v = t.answers[method].grade
  if (t.kind === 'excluded') return 'skip'
  if (v === 'hit' || (v === 'withheld' && t.kind === 'distractor')) return 'right'
  if (v === 'withheld') return 'miss'
  return 'wrong'
}
const altFor = (t: Trial) => 'Tabletop task, source frame ' + t.frame + '. ' + groupTitle[t.kind] + '.'
function Query({ focus, trial }: { focus: Focus; trial: Trial }) {
  const [points, mark] = useState(true)
  const [showMask, mask] = useState(false)
  const [detail, zoom] = useState(false)
  const { method } = focus
  const ref = useMemo(() => maskBytes(trial), [trial])
  const path = useMemo(() => shape(ref), [ref])
  const bounds = useMemo(() => focusBounds(trial, method, ref), [trial, method, ref])
  const point = trial.answers[method].point
  const shown = Array.isArray(point) && point[1] >= 96
  const [left, top, w] = bounds
  const style = detail
    ? {
        transform: 'scale(' + 640 / w + ')',
        transformOrigin: '0 0',
        left: (-left / w) * 100 + '%',
        top: (-(top - 96) / bounds[3]) * 100 + '%',
      }
    : undefined

  return (
    <figure className="panel recover-stage">
      <header className="act-row">
        <h2 tabIndex={-1}>
          Picture {focus.n} <small>· F{trial.frame}</small>
        </h2>
        <div className="inline act-tools">
          <button className="btn small" aria-pressed={points} onClick={() => mark(!points)}>
            <MapPin />
            Point
          </button>
          <button className="btn small" aria-pressed={showMask} onClick={() => mask(!showMask)}>
            <ScanLine />
            Mask
          </button>
          <button className="btn small" aria-pressed={detail} onClick={() => zoom(!detail)}>
            <ZoomIn />
            Zoom
          </button>
        </div>
      </header>
      <div className="recover-window">
        <div style={style}>
          <img src={photoOf(focus)} alt={altFor(trial)} />
          <svg viewBox="0 96 640 384" className="act-overlay" aria-hidden="true">
            {showMask && path && (
              <path d={path} fill="#3cffe6" fillOpacity={0.55} shapeRendering="crispEdges" />
            )}
            {points && shown && (
              <g
                transform={
                  'translate(' +
                  (point[0] + 0.5) +
                  ' ' +
                  (point[1] + 0.5) +
                  ') scale(' +
                  (detail ? 0.45 : 1) +
                  ')'
                }
              >
                <circle r="10" fill="none" stroke="#071223" strokeWidth="6" />
                <circle r="10" fill="none" stroke="#fff" strokeWidth="3.5" />
                <circle r="3.1" fill="#ffe05f" stroke="#081e37" strokeWidth="1.5" />
              </g>
            )}
          </svg>
        </div>
      </div>
      <figcaption className="act-row">
        <b>
          {methodsTitle[method]} ·{' '}
          {Array.isArray(point) ? '(' + point.join(', ') + ')' : status[trial.answers[method].grade]}
        </b>
        <span>
          {showMask ? (path ? 'Cyan · target mask' : 'No target mask here') : groupTitle[trial.kind]}
        </span>
      </figcaption>
    </figure>
  )
}

function ReaderList({ focus, choose, trial }: { focus: Focus; choose: Move; trial: Trial }) {
  const { method } = focus
  const cascade = routes.some((v) => v === method)
  const detector = detectors.some((v) => v === method)
  const { count, metrics } = data[focus.subset].totals
  const active = metrics[method]
  return (
    <aside className="panel recover-readers">
      <div className="recover-ref">
        <div>
          <img src={photoOf(null)} alt="Reference can in the first frame of the solo clip." />
        </div>
        <div>
          <h2>Find the soup can</h2>
          <p>Choose a method to see what it used and where its point landed.</p>
        </div>
      </div>
      <div className="act-segments" role="group" aria-label="Review strategy">
        <button aria-pressed={!cascade && !detector} onClick={() => choose({ method: 'astra' })}>
          Single reader
        </button>
        <button aria-pressed={detector} onClick={() => choose({ method: 'text' })}>
          OWLv2
        </button>
        <button aria-pressed={cascade} onClick={() => choose({ method: 'fallback' })}>
          Two readers
        </button>
      </div>
      <div className="recover-methods" role="group" aria-label="Which reader">
        {(cascade ? routes : detector ? detectors : single).map((m) => (
          <button
            key={m}
            aria-label={methodsTitle[m]}
            onClick={() => choose({ method: m })}
            aria-pressed={method === m}
          >
            <strong>{methodsTitle[m]}</strong>
            <span data-grade={colour(trial, m)}>
              {colour(trial, m) === 'right' && <Check />}
              {status[trial.answers[m].grade]}
            </span>
          </button>
        ))}
      </div>
      <p>{methodHints[method]}</p>
      {detector && (
        <p>
          Follow-up test on the same photos. Astra received both a reference image and a description.
        </p>
      )}
      <div className="recover-key-results" aria-live="polite">
        <span>
          Located on visible cans
          <strong>
            {active.hit} / {count.target}
          </strong>
        </span>
        {count.distractor > 0 && (
          <span>
            False claims on other scenes
            <strong>
              {active.false} / {count.distractor}
            </strong>
          </span>
        )}
      </div>
      {trial.kind === 'excluded' && (
        <p className="recover-uncertain">
          The recording includes the can. At least one visibility flag is off, so this picture is
          excluded from the score.
        </p>
      )}
    </aside>
  )
}

function Browse({ focus, choose }: { focus: Focus; choose: Move }) {
  const { subset, method, filter, n } = focus
  const list = chosen(focus)
  const i = list.indexOf(n)
  const title = 'View'
  return (
    <section className="panel recover-browse" aria-label="Choose a real picture">
      <div className="act-segments" role="group" aria-label="Photo set">
        <button
          aria-pressed={subset === 'held'}
          onClick={() => choose({ subset: 'held', n: 1, filter: 'all' })}
        >
          Test · 96
        </button>
        <button
          aria-pressed={subset === 'solo'}
          onClick={() => choose({ subset: 'solo', n: 1, filter: 'all' })}
        >
          Development · 16
        </button>
      </div>
      <select
        aria-label="Photo filter"
        value={filter}
        onChange={(ev) => choose({ filter: filters.find((f) => f === ev.target.value), n: 0 })}
      >
        {filters.map((f) => {
          const count = chosen({ subset, filter: f, method }).length
          return (
            <option key={f} value={f} disabled={!count}>
              {filterName[f]} · {count}
            </option>
          )
        })}
      </select>
      <div className="inline recover-browse-controls">
        <button
          className="btn small"
          disabled={i <= 0}
          aria-label="Previous picture"
          onClick={() => choose({ n: list[i - 1] })}
        >
          <ArrowLeft />
        </button>
        <select
          aria-label="Choose picture"
          value={n}
          onChange={(e) => choose({ n: Number(e.target.value) })}
        >
          {list.map((sample, index) => (
            <option key={sample} value={sample}>
              {title} · {index + 1} / {list.length}
            </option>
          ))}
        </select>
        <button
          className="btn small"
          disabled={i === list.length - 1}
          aria-label="Next picture"
          onClick={() => choose({ n: list[i + 1] })}
        >
          <ArrowRight />
        </button>
      </div>
    </section>
  )
}

function Thresholds() {
  const [value, set] = useState(75)
  const local = stricter(value / 100, false),
    fallback = stricter(value / 100, true)
  return (
    <details className="recover-cutoff">
      <summary>Explore a stricter DINOv2 cutoff</summary>
      <p>
        We tried these cutoffs after seeing the answers. Moving the slider only replays saved predictions
        here. The table above keeps the original 0.40 cutoff.
      </p>
      <div className="recover-tune">
        <label>
          Minimum similarity <b>{(value / 100).toFixed(2)}</b>
          <input
            type="range"
            min="40"
            max="100"
            step="1"
            aria-label="Minimum DINOv2 similarity"
            aria-valuetext={(value / 100).toFixed(2)}
            value={value}
            onChange={(e) => set(e.currentTarget.valueAsNumber)}
          />
        </label>
        <div className="inline">
          <button className="btn small" onClick={() => set(40)}>
            Original · 0.40
          </button>
          <button className="btn small" onClick={() => set(75)}>
            Try 0.75
          </button>
        </div>
      </div>
      <div className="recover-pair" aria-live="polite">
        {[local, fallback].map((s, i) => (
          <div key={i}>
            <b>{i ? 'Ask Astra on every abstention' : 'DINOv2 alone'}</b>
            <strong>{s.hit} / 47 located</strong>
            <span>
              {s.wrong} off target · {s.miss} withheld
            </span>
            <span>{s.false} / 48 false claims</span>
            <span>{s.calls} / 96 sent to Astra</span>
          </div>
        ))}
      </div>
      <p>
        At 0.75 the local reader avoids every wrong claim but finds only 24 visible cans. A new camera
        and new packages would need a fresh test. The similarity score measures how closely two sets of
        image features match.
      </p>
    </details>
  )
}

function Scores({ focus, choose }: { focus: Focus; choose: Move }) {
  const { subset } = focus
  const { metrics, count } = data[subset].totals
  const pick = (method: Reader) => {
    choose({ method })
    requestAnimationFrame(() => {
      document
        .querySelector<HTMLElement>('.recover-methods [aria-pressed="true"]')
        ?.focus({ preventScroll: true })
      document.querySelector('.recover-browse')?.scrollIntoView({ block: 'start' })
    })
  }
  return (
    <section className="panel act-proof recover-summary">
      <header className="act-row">
        <div>
          <h2>
            {subset === 'held' ? 'Test across ten separate recordings' : 'Development on a single can'}
          </h2>
          <p>
            All pictures in this set. {count.target} visible targets · {count.distractor} distractors ·{' '}
            {count.excluded} uncertain {count.excluded === 1 ? 'view' : 'views'} excluded.
          </p>
        </div>
        <button className="btn" onClick={() => downloadJson(fullReport, 'Sightline-can-location.json')}>
          <Download />
          Results JSON
        </button>
      </header>
      <div className="recover-totals">
        <div>
          <span>Reader</span>
          <span>Located</span>
          <span>Off target</span>
          <span>Withheld</span>
          <span>False claims</span>
          <span>Extra calls</span>
        </div>
        {methods.map((method) => {
          const r = metrics[method]
          return (
            <button key={method} onClick={() => pick(method)} aria-pressed={method === focus.method}>
              <strong>{methodsTitle[method]}</strong>
              <span data-label="Located">
                {r.hit}/{count.target}
              </span>
              <span data-label="Off target">{r.wrong}</span>
              <span data-label="Withheld">{r.miss}</span>
              <span data-label="False claims">
                {count.distractor ? r.false + '/' + count.distractor : '—'}
              </span>
              <span data-label="Extra calls">{r.second_calls ?? '—'}</span>
            </button>
          )
        })}
      </div>

      {subset === 'held' && (
        <div className="act-summary">
          <p>
            <strong>Which can?</strong> Astra located all 47 visible targets and withheld on all 48
            photos from other scenes. Our DINOv2 print matcher missed ten targets and made 41 claims in
            the other scenes. Eight of its nine misplaced points came from one recording with a second
            kind of can.
          </p>
          <p>
            <strong>What changes with a second reader?</strong> Asking Astra on nine DINOv2 abstentions
            recovered one target. All 41 false claims remained. Requiring agreement removed all 41 and
            reduced the correct locations from 37 to 34. Running Astra on every photo did best here.
          </p>
        </div>
      )}
      <div className="act-summary">
        <p>
          <strong>One state per visible target.</strong> A point on the can’s mask counts as located. A
          point outside is off target. No point means withheld. In recordings without this can, any
          location is a false claim.
        </p>
        <p>
          <strong>One table and one target product.</strong> Some frames look very similar. These trials
          cannot tell us whether the same physical item came back, crossed a shelf boundary or sold.
        </p>
      </div>
      {subset === 'held' && <Thresholds />}
      <details>
        <summary>Does the product name help?</summary>
        <p>
          In a separate comparison on these same recordings, OWLv2 located 40 of 47 visible cans from the
          name, with 16 false claims. A photo of the whole can gave 39 and 33 respectively. All 16 false
          claims from the name came from recordings that also used a rectangular tin.
        </p>
        <p>
          We set the detector cutoffs before running it, after seeing the original study. The two
          detector modes share a camera view but receive different clues. Evaluating both took a median
          of 10.09 seconds per test image on three CPU threads.
        </p>
        <button
          className="btn small"
          onClick={() => downloadJson(owlReport, 'Sightline-detectors.json')}
        >
          <Download />
          Detector JSON
        </button>
      </details>
      <details>
        <summary>How this check works</summary>
        <p>
          A first-frame label tracker stopped before the can moved on the development recording. To test
          whether a separate picture could find the can again we took one query at a time. Each GPT-6.3
          Astra context in Codex saw the same reference can and one new picture. We kept only its first
          reply. The instructions named tomato soup, which gave Astra a clue beyond the pictures.
        </p>
        <p>
          The colour and DINOv2 methods used a small detail from the first frame. Their thresholds came
          from the development recording. The two-reader policies replay existing calls. A right arrow
          means try the second reader when the first withholds. Agreement keeps DINOv2’s point only if
          Astra also returns a position within 32 pixels.
        </p>
        <p>
          Four test recordings contain the can and other packages. Six contain other products only. We
          drew a picture from each of several equal time intervals. Both visibility flags must be true to
          score a target. The publisher’s mask can still contain a visible sliver when one flag is off.
        </p>
      </details>
    </section>
  )
}

export function RecoveryStudy({ query, replaceView }: ActionRoute) {
  const focus = setupFor(query)
  const stage = useRef<HTMLDivElement>(null)
  const choose: Move = (next) => {
    const changed = { ...focus, ...next }
    if (next.method && !chosen(changed).includes(changed.n)) changed.filter = 'all'
    replaceView(recoveryUrl(normal(changed)))
  }
  const trial = data[focus.subset].cases[focus.n - 1]
  function showExample(n: number) {
    choose({ n, filter: 'all' })
    requestAnimationFrame(() => {
      const headline = stage.current?.querySelector('h2')
      if (!headline) return
      headline.focus({ preventScroll: true })
      stage.current?.scrollIntoView({ block: 'start' })
    })
  }
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href="#/actions?study=path">
          <ArrowLeft />
          Follow the can
        </a>
        <span>Real tabletop photos · Recorded answers</span>
        <a className="text-btn" href="#/actions?study=products">
          Compare products <ArrowRight />
        </a>
        <a className="text-btn" href="#/actions?study=track">
          Try your own clip <ArrowRight />
        </a>
      </div>
      <Browse {...{ focus, choose }} />
      <div className="recover-main" ref={stage}>
        <Query {...{ focus, trial }} />
        <ReaderList {...{ focus, trial, choose }} />
      </div>

      <div className="recover-example">
        {focus.subset === 'held' ? (
          <>
            <span>Explore cases</span>
            {(
              [
                ['39', 'Next to a different can'],
                ['22', 'Label turned away'],
                ['27', 'Soup can absent'],
                ['6', 'Uncertain visibility'],
              ] as const
            ).map(([n, label]) => (
              <button
                key={n}
                className="text-btn"
                aria-current={focus.n === Number(n) ? 'true' : undefined}
                onClick={() => showExample(Number(n))}
              >
                {label}
                <ArrowRight />
              </button>
            ))}
          </>
        ) : (
          <span>This is the recording used to develop the local readers. Its scores are separate.</span>
        )}
      </div>
      <Scores {...{ focus, choose }} />
      <div className="recover-credit">
        <p>
          Lin, Lee, Doherty, Lee &amp; Kim ·{' '}
          <a
            target="_blank"
            rel="noreferrer"
            href="https://huggingface.co/datasets/tzuyuanlin/YCBMultiTrack"
          >
            YCBMultiTrack
          </a>{' '}
          ·{' '}
          <a target="_blank" rel="noreferrer" href="https://creativecommons.org/licenses/by/4.0/">
            CC BY 4.0
          </a>
          . WebP previews omit the top 96 pixels. Points and masks use the original 640 × 480 images.
          Current sequence{' '}
          <span className="mono">
            {trial.scene} · {trial.frame}
          </span>
          .
        </p>
      </div>
    </>
  )
}
