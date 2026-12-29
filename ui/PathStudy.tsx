import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Pause,
  Play,
  Crosshair,
  Download,
  SkipBack,
  SkipForward,
} from 'lucide-react'
import type { ActionRoute } from './Actions'
import { downloadJson } from './portable'
import { slots } from './shelfChange'
import {
  end,
  fps,
  events,
  choices,
  descriptions,
  captions,
  setupFor,
  pathAddress,
  observe,
  sourcePose,
  poseFile,
  curve,
  trace,
  motionData,
  evidence,
  clampFrame,
  second,
  type PathSetup,
  type Approach,
} from './canPath'
import control from '../docs/path-control.json'
import './path-study.css'

type Evidence = ReturnType<typeof evidence>
type Sample = ReturnType<typeof observe>
const GAP = 'Missing interval'
const names = {
  return: 'Out and back',
  stayed: 'Stayed seated',
  unknown: 'Unresolved',
  invalid: 'Invalid reply',
}
const summary = {
  even: 'Astra saw five evenly spaced pictures, including both endpoints.',
  adaptive:
    'A local tracker scanned the whole clip. Astra saw only five pictures chosen using label motion.',
  video: 'Astra received the silent video and could write code, measure pixels and revisit frames.',
  local: 'The local rule checked the printed label on every frame. No model request.',
  difference: 'These five pictures have the endpoints and large overall changes. No model saw this set.',
}
const desc = (method: Approach, info: Evidence) => {
  if (method === 'difference')
    return info.story.support.length
      ? 'The picture changed most two frames before the can cleared the opening.'
      : 'A moving hand can change many pixels around an unmoved product.'
  if (info.answer?.result === 'return')
    return 'The cited frame falls inside the interval when the can was fully outside the opening.'
  if (info.answer?.result === 'stayed')
    return 'The can stayed in place during all three grips. The full recording covers every reach.'
  if (info.story.state === 'unknown')
    return 'A gap hides the only interval in question. A grip and a full return produce the same visible recording.'
  if (info.story.state === 'stayed')
    return 'The can stayed seated in the script. Five sparse images cannot rule out a movement between pictures.'
  return 'None of these five images shows the can fully out. Switch to label tracking to find the missing moment.'
}
function Overlay({ obs, base }: { obs: NonNullable<Sample>; base: NonNullable<Sample> }) {
  const { x, y } = obs.measure
  if (x === null || y === null || base.measure.x == null || base.measure.y == null) return null
  const a = base.measure.x - 512,
    b = base.measure.y - 132,
    c = x - 512,
    d = y - 132
  return (
    <svg className="act-overlay" viewBox="0 0 480 480" aria-hidden="true">
      {Math.abs(a - c) > 10 && (
        <>
          <rect
            x={a - 22}
            y={b - 15}
            width={44}
            height={30}
            rx="4"
            stroke="white"
            strokeDasharray="4 3"
            fill="#1d253d33"
            strokeWidth="2"
          />
          <path d={`M${a} ${b} L${c} ${d}`} stroke="#05181dac" strokeWidth="5" />
          <path d={`M${a} ${b} L${c} ${d}`} stroke="#70fbe0" strokeWidth="2.5" />
        </>
      )}
      <rect
        x={c - 24}
        y={d - 17}
        width={48}
        height={34}
        rx="4"
        stroke="#011d2999"
        strokeWidth="5"
        fill="none"
      />
      <rect
        x={c - 24}
        y={d - 17}
        width={48}
        height={34}
        rx="4"
        stroke="#70fbe0"
        strokeWidth="2.5"
        fill="none"
      />
      <circle cx={c} cy={d} r={3.5} fill="#70fbe0" stroke="#0c2432" />
    </svg>
  )
}

function usePlayback(setup: PathSetup, focus: number) {
  const [frame, show] = useState(focus)
  const [playing, run] = useState(false)
  const [waiting, setWait] = useState(false)
  const [problem, fail] = useState(false)
  const active = useRef(0)
  const cache = useRef<HTMLImageElement[]>([])
  const initial = useRef(true)
  const current = useRef(focus)
  const reset = pathAddress(setup)
  useLayoutEffect(() => {
    active.current++
    initial.current = true
    current.current = focus
    show(focus)
    run(false)
    setWait(false)
    fail(false)
  }, [reset, focus])
  function seek(n: number) {
    active.current++
    initial.current = false
    current.current = clampFrame(n)
    show(current.current)
    run(false)
    setWait(false)
  }
  function play() {
    if (playing || waiting) {
      seek(current.current)
      return
    }
    fail(false)
    run(true)
  }
  useEffect(() => {
    if (!playing) return
    const sequence = ++active.current
    let id = 0
    const pause = () => {
      if (document.hidden) {
        active.current++
        run(false)
        setWait(false)
      }
    }
    document.addEventListener('visibilitychange', pause)
    async function load() {
      const start = initial.current || current.current === end ? 0 : current.current
      setWait(true)
      const requested = new Set<number>()
      for (let i = start; i <= end; i++) {
        const pose = sourcePose(setup, i)
        if (pose !== null) requested.add(pose)
      }
      const todo = Array.from(requested)
      async function fetchChunk() {
        while (todo.length && sequence === active.current) {
          const pose = todo.pop()!
          if (cache.current[pose]?.naturalWidth) continue
          const img = new Image()
          img.src = poseFile(pose)
          await img.decode()
          if (sequence === active.current) cache.current[pose] = img
        }
      }
      try {
        await Promise.all(Array.from({ length: 6 }, fetchChunk))
      } catch {
        if (sequence === active.current) {
          setWait(false)
          run(false)
          fail(true)
        }
        return
      }
      if (sequence !== active.current) return
      initial.current = false
      setWait(false)
      const began = performance.now()
      function step(now: number) {
        if (sequence !== active.current) return
        const n = clampFrame(start + Math.floor((Math.max(0, now - began) / 1000) * fps))
        current.current = n
        show(n)
        if (n >= end) run(false)
        else id = requestAnimationFrame(step)
      }
      id = requestAnimationFrame(step)
    }
    void load()
    return () => {
      active.current++
      cancelAnimationFrame(id)
      document.removeEventListener('visibilitychange', pause)
    }
  }, [playing, setup])
  return { frame, seek, play, playing, waiting, problem, initial: initial.current }
}
function Timeline({
  setup,
  info,
  index,
  seek,
}: {
  setup: PathSetup
  info: Evidence
  index: number
  seek: (i: number) => void
}) {
  const values = useMemo(() => curve(setup), [setup])
  const line = useMemo(() => trace(values), [values])
  const gap = values.indexOf(null)
  return (
    <div className="path-graph">
      <svg viewBox="0 0 396 70" preserveAspectRatio="none" aria-hidden="true">
        <path d="M132 4v60 M264 4v60" stroke="#b9c5d7" strokeDasharray="3 3" />
        <path d="M0 57H396" stroke="#c7d4e5" />
        {gap >= 0 && <rect x={gap} y={3} width={61} height={60} fill="#e0e5ed" />}
        <path
          d={line}
          fill="none"
          stroke="#2354e7"
          strokeWidth="2"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
        {info.picks?.map((x) => (
          <line key={x} x1={x} y1={4} x2={x} y2={63} stroke="#df8b35" strokeWidth={1.7} />
        ))}
        <line x1={index} y1={0} x2={index} y2={66} stroke="#0c213d" strokeWidth={2} />
      </svg>
      <input
        aria-label="Recording frame"
        aria-valuetext={'Frame ' + index + ', ' + second(index)}
        type="range"
        value={index}
        min={0}
        max={end}
        step={1}
        onChange={(e) => seek(Number(e.target.value))}
      />
      <div>
        <span>First reach</span>
        <span>Second</span>
        <span>Third</span>
      </div>
    </div>
  )
}

const budgets = {
  even: 'Astra · 5 pictures',
  adaptive: 'Astra · 5 pictures',
  video: 'Astra · 397 frames available',
  local: 'Tracker · all frames',
  difference: 'Picture selection only',
}
function Strip({
  setup,
  info,
  index,
  seek,
}: {
  setup: PathSetup
  info: Evidence
  index: number
  seek: (n: number) => void
}) {
  if (!info.picks) return null
  return (
    <div className="path-strip">
      {info.picks.map((n, i) => {
        const p = sourcePose(setup, n)
        return (
          <button
            key={n}
            type="button"
            aria-label={'Picture ' + (i + 1) + ' · frame ' + n + (p === null ? ' missing' : '')}
            aria-pressed={index === n}
            onClick={() => seek(n)}
          >
            {p === null ? <span className="path-empty">Gap</span> : <img src={poseFile(p)} alt="" />}
            <span>
              F{n}
              {n === info.answer?.frame && <i aria-label="Evidence" />}
            </span>
          </button>
        )
      })}
    </div>
  )
}
function Movie({
  setup,
  markers,
  toggle,
  info,
  player,
}: {
  setup: PathSetup
  markers: boolean
  toggle: () => void
  info: Evidence
  player: ReturnType<typeof usePlayback>
}) {
  const { frame, seek, play, playing, waiting, problem, initial } = player
  const [failed, fail] = useState<number>()
  const frameData = observe(setup, frame)
  const { answer, picks } = info
  const inView = picks?.includes(frame)
  const available = frameData && failed !== frameData.pose
  return (
    <figure className="panel path-player">
      <header className="act-row">
        <strong>
          Opening {setup.slot} <span>· {second(frame)}</span>
        </strong>
        <button className="btn small" aria-pressed={markers} onClick={toggle}>
          <Crosshair />
          Label
        </button>
      </header>
      <div className="path-display">
        {frameData ? (
          available ? (
            <>
              <img
                alt={
                  'Opening ' +
                  setup.slot +
                  ', frame ' +
                  frame +
                  '. ' +
                  (frameData.reference.clear
                    ? 'The red can is fully out.'
                    : 'The red can has not cleared the shelf.')
                }
                src={poseFile(frameData.pose)}
                onError={() => fail(frameData.pose)}
              />
              {markers && <Overlay base={observe(setup, 0)!} obs={frameData} />}
            </>
          ) : (
            <span>Picture unavailable</span>
          )
        ) : (
          <span>
            {GAP} · frame {frame}
          </span>
        )}
        <span className="path-tag" data-evidence={answer?.frame === frame}>
          {answer?.frame === frame
            ? setup.method === 'local'
              ? 'Tracker peak'
              : 'Cited by Astra'
            : picks
              ? inView
                ? 'Selected picture'
                : 'Outside selection'
              : 'Full sequence'}
        </span>
        <span className="path-state">
          {frameData
            ? frameData.reference.clear
              ? 'Fully out'
              : frameData.reference.seat
                ? 'Seated'
                : 'Partly in'
            : 'Unseen'}
        </span>
      </div>
      <figcaption>
        <div className="act-row path-controls">
          <div className="inline">
            <button
              className="btn small"
              aria-label="Previous frame"
              onClick={() => seek(frame - 1)}
              disabled={!frame}
            >
              <SkipBack />
            </button>
            <button
              className="btn primary small"
              onClick={play}
              aria-label={
                playing
                  ? 'Pause recording'
                  : initial || frame === end
                    ? 'Play from start'
                    : 'Resume recording'
              }
            >
              {playing ? <Pause /> : <Play />}
              {waiting ? 'Stop' : playing ? 'Pause' : 'Play'}
            </button>
            <button
              className="btn small"
              aria-label="Next frame"
              onClick={() => seek(frame + 1)}
              disabled={frame === end}
            >
              <SkipForward />
            </button>
          </div>
          <b className="mono">
            F{frame} / {end}
          </b>
        </div>
        {(problem || waiting) && (
          <p role="status">
            {problem
              ? 'Playback unavailable. Try loading the complete demo.'
              : 'Loading the remaining frames…'}
          </p>
        )}
        <div className="path-near">
          <div className="act-row path-legend">
            <b>Label shift</b>
            {picks && <span>Selected frames</span>}
          </div>
          <Timeline {...{ setup, info, seek }} index={frame} />
        </div>
        <div className="path-sensors">
          <span>
            Label shift <b>{frameData?.out == null ? '—' : frameData.out.toFixed(0) + ' px'}</b>
          </span>
          <span>
            Scripted pull <b>{frameData ? frameData.reference.pull_mm.toFixed(1) + ' mm' : '—'}</b>
          </span>
        </div>
      </figcaption>
    </figure>
  )
}
type Choose = (next: Partial<PathSetup>) => void
function Switches({ setup, choose }: { setup: PathSetup; choose: Choose }) {
  return (
    <div className="path-switch">
      <div className="act-segments" role="group" aria-label="Starting opening">
        {slots.map((slot) => (
          <button key={slot} aria-pressed={slot === setup.slot} onClick={() => choose({ slot })}>
            {slot} · {slot === 'A' ? 'Upper' : 'Lower'}
          </button>
        ))}
      </div>
      <select
        aria-label="Three reaches"
        value={setup.story}
        onChange={(e) => {
          const story = events.find((v) => v === e.target.value)
          if (story) choose({ story })
        }}
      >
        {events.map((story) => (
          <option key={story} value={story}>
            {descriptions[story]}
          </option>
        ))}
      </select>
    </div>
  )
}
function Methods({ setup, choose }: { setup: PathSetup; choose: Choose }) {
  return (
    <div className="path-methods" role="group" aria-label="Compare review methods">
      {choices.map((method) => (
        <button key={method} aria-pressed={method === setup.method} onClick={() => choose({ method })}>
          {captions[method]}
        </button>
      ))}
    </div>
  )
}
function Player({
  setup,
  choose,
  markers,
  toggle,
}: {
  setup: PathSetup
  choose: Choose
  markers: boolean
  toggle: () => void
}) {
  const info = evidence(setup)
  const player = usePlayback(setup, info.focus)
  const { seek, frame } = player
  const { method } = setup
  const { answer, picks, story } = info
  const begin = story.support[0]
  return (
    <div className="path-review">
      <Movie {...{ setup, markers, toggle, info, player }} />
      <section className="panel path-panel">
        <div className="act-row">
          <h2>Did the can leave the shelf?</h2>
          <span className="badge">Rendered · 24 fps</span>
        </div>
        <Switches {...{ setup, choose }} />
        <Methods {...{ setup, choose }} />
        <div className="path-answer" aria-live="polite">
          <div className="act-row">
            <h3>{answer ? names[answer.result] : 'No clear view'}</h3>
            <small>{budgets[method]}</small>
          </div>
          <p>{desc(method, info)}</p>
        </div>
        <div className="path-strip-h">
          <div className="act-row">
            <strong>
              {picks
                ? method === 'difference'
                  ? 'Five selected pictures'
                  : 'Five pictures sent to Astra'
                : 'Full recording'}
            </strong>
            {answer?.frame != null && (
              <button className="text-btn" onClick={() => seek(info.focus)}>
                {method === 'local' ? 'Peak' : 'Citation'} · F{info.focus}
                <ArrowRight />
              </button>
            )}
          </div>
          <Strip {...{ setup, info, seek }} index={frame} />
          <p>{summary[method]}</p>
        </div>
        <div className="path-far">
          <div className="act-row path-legend">
            <b>Label shift</b>
            {picks && <span>Selected frames</span>}
          </div>
          <Timeline {...{ setup, info, seek }} index={frame} />
        </div>
        {begin !== undefined ? (
          <div className="path-jump">
            <button className="text-btn" onClick={() => seek(begin - 2)}>
              Biggest change · F{begin - 2}
            </button>
            <ArrowRight />
            <button className="text-btn" onClick={() => seek(begin)}>
              Fully out · F{begin}
            </button>
            <small>+83 ms</small>
          </div>
        ) : (
          <div className="path-jump">
            <button className="text-btn" onClick={() => seek(setup.story === 'gap3' ? 330 : 198)}>
              Inspect the middle of the {setup.story === 'gap3' ? 'third' : 'second'} reach{' '}
              <ArrowRight />
            </button>
          </div>
        )}
      </section>
    </div>
  )
}

type CheckReply = { result: string; source: number | null }
const checks = control.cases as Record<
  string,
  { ordinal: CheckReply; timed?: CheckReply; masked?: CheckReply }
>
function ControlCheck({ setup }: { setup: PathSetup }) {
  const [time, clock] = useState(false)
  const [swap, flip] = useState(false)
  const sample: PathSetup = {
    slot: setup.slot,
    story: events.indexOf(setup.story) < 3 ? setup.story : 'third',
    method: 'adaptive',
  }
  const row = checks[sample.slot + '-' + sample.story]
  const { answer, picks } = evidence(sample)
  const n = answer!.frame!
  const key = picks!.indexOf(n)
  const changed = sourcePose(swap ? { ...sample, story: 'seated' } : sample, n)!
  const result = swap ? (time ? row.timed! : row.masked!) : time ? answer! : row.ordinal
  const reply =
    result.result === 'return' ? 'Return · ' + (time ? 'F' + n : 'picture ' + (key + 1)) : 'Unknown'
  return (
    <div className="path-control">
      <div>
        <h3>Can the clock give the answer away?</h3>
        <p>
          In the selected images, one irregular timestamp alone predicts every return. Keep the other
          four pictures and change only picture {key + 1}. See the saved answers for opening{' '}
          {sample.slot}, {descriptions[sample.story].toLowerCase()}.
        </p>
        <div className="path-control-picks">
          {picks!.map((i, j) => (
            <div key={i} data-main={j === key}>
              <img
                alt={j === key ? (swap ? 'Stationary grip' : 'Can out of shelf') : ''}
                src={poseFile(j === key ? changed : sourcePose(sample, i)!)}
              />
              <span>{time ? 'F' + i : 'Image ' + (j + 1)}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="path-challenge">
        <div role="group" aria-label="Picture evidence" className="act-segments">
          <button aria-pressed={!swap} onClick={() => flip(false)}>
            Original
          </button>
          <button aria-pressed={swap} onClick={() => flip(true)}>
            Swap in a grip
          </button>
        </div>
        <label>
          <input type="checkbox" checked={time} onChange={(e) => clock(e.target.checked)} />
          Show timestamps to Astra
        </label>
        <div className="act-row" aria-live="polite">
          <span>Astra</span>
          <strong>{reply}</strong>
        </div>
        <p>
          Without timestamps, all four distinct pairs changed from a supported return to unknown. The
          answers switched in all six timed pairs too.
        </p>
      </div>
    </div>
  )
}
function Outcome({ setup, choose }: { setup: PathSetup; choose: Choose }) {
  return (
    <section className="panel act-proof path-results">
      <div className="act-row">
        <div>
          <h2>What the five pictures changed</h2>
          <p>
            Six departures, two grip-only recordings and four gaps. Each starts and ends with a full
            shelf.
          </p>
        </div>
        <button
          className="btn"
          onClick={() => downloadJson({ study: motionData, control }, 'Sightline-can-path.json')}
        >
          <Download />
          Results JSON
        </button>
      </div>
      <div className="path-results-cards">
        {choices.map((method) => (
          <button
            key={method}
            aria-pressed={setup.method === method}
            onClick={() => {
              choose({ method })
              requestAnimationFrame(() => {
                document
                  .querySelector<HTMLElement>('.path-methods [aria-pressed="true"]')
                  ?.focus({ preventScroll: true })
                document.querySelector('.path-review')?.scrollIntoView({ block: 'start' })
              })
            }}
          >
            <span>{captions[method]}</span>
            <strong>
              {method === 'difference'
                ? motionData.difference_ceiling
                : motionData.metrics[method].witnessed}{' '}
              <small>/ 6</small>
            </strong>
            <span>{method === 'difference' ? 'Visible in selection' : 'Returns with proof'}</span>
          </button>
        ))}
      </div>
      <div className="act-summary">
        <p>
          <strong>Where the work went.</strong> The tracker looked through all 397 frames. Sending five
          of those to Astra caught four more returns than fixed spacing. The same tracker could also find
          all six by itself.
        </p>
        <p>
          <strong>What remained unknown.</strong> All methods with a reader withheld on all four gaps.
          Only the full video and the local rule could confirm both stationary cans. Sparse pictures
          cannot settle what happened between them.
        </p>
      </div>
      <ControlCheck setup={setup} />
      <details>
        <summary>What counts as proof?</summary>
        <p>
          The back of the can must clear the shelf’s front edge. The renderer supplies this reference.
          Label shift is an independent measurement of horizontal image motion. The green box marks the
          tracked print, and a dashed box shows its start.
        </p>
        <p>
          We chose the timing to stress regular spacing. Across all 397 rotations of five evenly spaced
          cyclic samples, only 145 include a frame with the whole can out. The “biggest change” test
          compares total pixel changes against the first picture. Even a perfect reader could find zero
          valid frames across its six selections.
        </p>
        <p>
          These clips reuse one rendered scene. We recorded 26 distinct GPT-6.3 Astra responses in Codex
          for the main test and 16 additional responses for the clock check. Identical inputs share a
          reading. The clock check came after the main result. Controls with one picture swapped are
          edits of a five-picture set. The other four pictures stay fixed.
        </p>
        <p>
          Video readers could sample the clip repeatedly and run their own code. Full access does not
          tell us exactly which pixels the model saw. These results do not estimate store accuracy, cost
          or real-time performance.
        </p>
      </details>
    </section>
  )
}
export function PathStudy({ query, replaceView }: ActionRoute) {
  const setup = useMemo(() => setupFor(query), [query])
  const choose: Choose = (next) => replaceView(pathAddress({ ...setup, ...next }))
  const [markers, setMarkers] = useState(true)
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href="#/actions?study=transfer">
          <ArrowLeft />
          Transfers &amp; placement
        </a>
        <span>Follow the can · Three reaches in 16.5 seconds</span>
        <a className="text-btn" href="#/actions?study=recover">
          Find a real can <ArrowRight />
        </a>
      </div>
      <Player {...{ setup, choose, markers }} toggle={() => setMarkers((v) => !v)} />
      <Outcome {...{ setup, choose }} />
      <div className="act-row">
        <a className="text-btn" href="#/actions?study=track">
          Follow a product in your own clip <ArrowRight />
        </a>
      </div>
    </>
  )
}
