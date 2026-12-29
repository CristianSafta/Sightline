import { type KeyboardEvent, type RefObject, useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Download,
  ExternalLink,
  Pause,
  Play,
} from 'lucide-react'
import { api, type Method, type Run, type Study, mediaUrl, explain } from './api'
import { Notice, Spinner } from './kit'
import { clock, focusWindow, middle, percent, seconds, studyPermutation, zoneName } from './utils'
import { Overlay, usePlayer } from './Player'
import { asset } from './portable'

type State = 'transition' | 'same' | 'changed' | 'withheld'
type Variant = 'video' | 'frames' | 'flow' | 'detector' | 'astra'
type Pair = {
  first: string
  second: string
  method: Method
  variant: Variant
  eligible: number
  both: number
  unchanged: number
  changed: number
  both_right: number
  states: State[]
}
type Data = { first: Study; second: Study; pairs: Pair[] }
const status: Record<State, string> = {
  transition: 'Transition',
  same: 'Estimates agree',
  changed: 'Estimates differ',
  withheld: 'Withheld',
}
const name: Record<Variant, string> = {
  flow: 'Gaze-LLE · flow',
  detector: 'Gaze-LLE · detector',
  video: 'Astra · video',
  frames: 'Astra · frames',
  astra: 'Astra · API',
}
function Preview({
  study,
  run,
  player,
  ix,
  title,
}: {
  study: Study
  run: Run
  player: RefObject<HTMLVideoElement | null>
  ix: number
  title: string
}) {
  const id = run.result!.observations[ix].zone
  return (
    <div className="paired-preview">
      <div className="surface">
        <video
          muted
          playsInline
          preload="auto"
          ref={player}
          src={mediaUrl(study.media_id)}
          poster={mediaUrl(study.media_id, 'frame.webp')}
        />
        <Overlay study={study} run={run} index={ix} view="Tracking" />
      </div>
      <div className="comparison-caption">
        <div>
          <a href={'#/study/' + study.id}>
            {title} <ExternalLink />
          </a>
          <span>
            {id.length === 2 ? id + ' · ' : ''}
            {zoneName(study.layout, id)}
          </span>
        </div>
        <b>{id === 'unknown' ? '?' : id === 'off' ? 'Off' : id}</b>
      </div>
    </div>
  )
}
function CompareTotals({ first, second, a, b }: { first: Study; second: Study; a: Run; b: Run }) {
  const [byProduct, group] = useState(false)
  const moves = studyPermutation(first.layout, second.layout)
  const left = a.metrics!.durations,
    right = b.metrics!.durations
  const products = moves
    ?.map(({ name, before, after }) => ({ name, before, after, delta: right[after] - left[before] }))
    .sort((x, y) => Math.abs(y.delta) - Math.abs(x.delta))
  const showMoves = byProduct && products
  return (
    <section className="panel swap-totals">
      <div className="section-top">
        <h2>Looking time</h2>
        {moves && (
          <div className="switcher" role="group" aria-label="Group looking time">
            <button aria-pressed={!byProduct} onClick={() => group(false)}>
              By zone
            </button>
            <button aria-pressed={byProduct} onClick={() => group(true)}>
              By product
            </button>
          </div>
        )}
      </div>
      {showMoves ? (
        <>
          <p>
            Each product changed position. Time can shift even when the shopper looks at exactly the same
            zones.
          </p>
          <div className="table-wrap" role="region" aria-label="Looking time by product" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Original</th>
                  <th>Rotated</th>
                  <th>Change</th>
                </tr>
              </thead>
              <tbody>
                {products.map(({ name, before, after, delta }) => (
                  <tr key={before}>
                    <td>{name}</td>
                    <td>
                      <span>{before}</span> {seconds(left[before])}
                    </td>
                    <td>
                      <span>{after}</span> {seconds(right[after])}
                    </td>
                    <td className={'time-delta' + (delta ? ' different' : '')}>
                      {delta > 0 ? '+' : delta < 0 ? '−' : ''}
                      {seconds(Math.abs(delta))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <>
          <p>
            Positions stay fixed while the products move. Totals include estimates during transitions.
          </p>
          <div className="table-wrap" role="region" aria-label="Looking time by zone" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>Zone</th>
                  <th>Original</th>
                  <th>Time</th>
                  <th>Rotated</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {Object.keys(first.polygons).map((id) => (
                  <tr key={id}>
                    <td>
                      <b>{id}</b>
                    </td>
                    <td>{zoneName(first.layout, id)}</td>
                    <td>{seconds(left[id])}</td>
                    <td>{zoneName(second.layout, id)}</td>
                    <td>{seconds(right[id])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}
function SideBySide({ data }: { data: Data }) {
  const { first, second, pairs } = data
  const [method, choose] = useState(pairs[0].variant)
  const current = pairs.find((p) => p.variant === method)!
  const diff = current.states.indexOf('changed')
  const [playing, setPlaying] = useState(false)
  const [focusedPair, focusPair] = useState<number>()
  const controls = usePlayer(first)
  const { video, time } = controls
  const right = useRef<HTMLVideoElement>(null)
  const ix = focusWindow(first, time)
  const target = first.reference[ix]
  const duration = first.media.duration_ms
  const a = first.runs.find((r) => r.id === current.first)!
  const b = second.runs.find((r) => r.id === current.second)!
  useEffect(() => {
    const lead = video.current!,
      follower = right.current!
    const sync = () => {
      if (follower.readyState > 0) follower.currentTime = lead.currentTime
    }
    const stop = () => {
      follower.pause()
      sync()
      setPlaying(false)
    }
    const start = () => {
      sync()
      setPlaying(true)
      void follower.play().catch(() => lead.pause())
    }
    const correct = () => {
      if (Math.abs(follower.currentTime - lead.currentTime) > 0.075) sync()
    }
    lead.addEventListener('seeked', sync)
    lead.addEventListener('play', start)
    lead.addEventListener('pause', stop)
    lead.addEventListener('timeupdate', correct)
    follower.addEventListener('loadedmetadata', sync)
    return () => {
      lead.removeEventListener('seeked', sync)
      lead.removeEventListener('play', start)
      lead.removeEventListener('pause', stop)
      lead.removeEventListener('timeupdate', correct)
      follower.removeEventListener('loadedmetadata', sync)
    }
  }, [video])
  function toggle() {
    if (video.current?.paused) void video.current.play().catch(() => setPlaying(false))
    else video.current?.pause()
  }
  function change(next: Variant) {
    const nextDiff = pairs.find((p) => p.variant === next)!.states.indexOf('changed')
    controls.jump(Math.max(0, nextDiff))
    choose(next)
  }
  function jumpNext() {
    const next = current.states.findIndex((v, i) => v === 'changed' && i > ix)
    controls.jump(next === -1 ? diff : next)
  }
  function movePair(e: KeyboardEvent<HTMLDivElement>) {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    const from = focusedPair ?? ix
    const last = current.states.length - 1
    let next: number
    if (e.key === 'ArrowLeft') next = Math.max(0, from - 1)
    else if (e.key === 'ArrowRight') next = Math.min(last, from + 1)
    else if (e.key === 'Home') next = 0
    else if (e.key === 'End') next = last
    else return
    e.preventDefault()
    controls.jump(next)
    e.currentTarget.querySelectorAll('button')[next].focus({ preventScroll: true })
  }
  return (
    <>
      <header className="workspace-top">
        <div>
          <div className="title-line">
            <h1>Shelf swap</h1>
            <span className="badge">Controlled experiment</span>
          </div>
          <p>
            Same shopper, same movement, different product positions. Does the estimate stay in the same
            place?
          </p>
        </div>
        <div className="switcher variant-switcher" role="group" aria-label="Comparison method">
          {pairs.map((p) => (
            <button
              key={p.variant}
              aria-pressed={method === p.variant}
              onClick={() => change(p.variant)}
            >
              {name[p.variant]}
            </button>
          ))}
        </div>
      </header>
      <div className="panel pair-player">
        <div className="pair-videos">
          <Preview study={first} run={a} player={video} ix={ix} title="Original shelf" />
          <Preview study={second} run={b} player={right} ix={ix} title="Rotated stock" />
        </div>
        <div className="swap-controls">
          <div className="inline">
            <button
              className="icon"
              disabled={ix === 0}
              aria-label="Previous pair"
              onClick={() => controls.jump(ix - 1)}
            >
              <ChevronLeft />
            </button>
            <button
              className="icon toggle-pair"
              aria-label={playing ? 'Pause both' : 'Play both'}
              onClick={toggle}
            >
              {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
            </button>
            <button
              className="icon"
              disabled={ix === first.windows.length - 1}
              aria-label="Next pair"
              onClick={() => controls.jump(ix + 1)}
            >
              <ChevronRight />
            </button>
            <span className="mono">
              {clock(time, 2)} / {clock(duration, 2)}
            </span>
          </div>
          <span className={'pair-state ' + current.states[ix]}>{status[current.states[ix]]}</span>
          <span>
            Scripted target{' '}
            <b>{target === 'off' ? 'Off shelf' : target === 'unknown' ? 'Transition' : target}</b>
          </span>
          <button className="text-btn" disabled={diff === -1} onClick={jumpNext}>
            Next change <ArrowRight />
          </button>
        </div>
        <div className="pair-track" role="toolbar" aria-label="Paired samples" onKeyDown={movePair}>
          {current.states.map((state, i) => (
            <button
              key={i}
              className={state}
              tabIndex={(focusedPair ?? ix) === i ? 0 : -1}
              aria-current={ix === i ? 'time' : undefined}
              onFocus={() => focusPair(i)}
              onBlur={() => focusPair(undefined)}
              onClick={() => controls.jump(i)}
              aria-label={'Show ' + clock(middle(first.windows[i]), 2) + ' ' + status[state]}
              title={clock(middle(first.windows[i]), 2) + ' · ' + status[state]}
            />
          ))}
          <div className="playhead" style={{ left: percent(time / duration, 4) }} />
        </div>
        <div className="pair-legend">
          {(Object.keys(status) as State[]).map((state) => (
            <span key={state}>
              <i className={state} />
              {status[state]} <b>{current.states.filter((s) => s === state).length}</b>
            </span>
          ))}
        </div>
      </div>
      <div className="swap-grid">
        <section className="panel">
          <div className="section-top">
            <h2>Target consistency</h2>
            <span className="badge">{name[method]}</span>
          </div>
          <div className="big-figure">
            <b>{percent(current.both ? current.unchanged / current.both : null, 1)}</b>
            <span>
              {current.unchanged} of {current.both} paired answers stayed in the same zone or both looked
              away.
            </span>
          </div>
          <p>
            {current.both_right} matched the script on both clips. A repeated mistake counts as
            consistent. Both clips had answers in {current.both} of {current.eligible} clear scripted
            windows.
          </p>
          <div className="swap-note">
            <CircleHelp />
            <p>
              {method === 'video'
                ? 'Separate Codex readers inspected each video with the same guide format and task. They could revisit frames. Variation between runs can affect the result.'
                : method === 'frames'
                  ? 'Independent Codex readings used sampled images and the same prompt. Variation between model runs can also change an answer.'
                  : current.method === 'gaze'
                    ? 'The tracker also sees the changed background. A difference can arise in tracking or in the target estimator.'
                    : 'The latest API runs with a matching model version are paired. Model sampling and frame selection may differ.'}
            </p>
          </div>
        </section>
        <CompareTotals {...{ first, second, a, b }} />
      </div>
      <footer className="study-footer">
        <span>
          Each product moved one column left, with wraparound. These clips reuse one animation. They
          cannot show whether a packaging change influenced real shoppers.
        </span>
        <div className="inline wrap">
          <a className="text-btn" href="#/photos/compare?example=move">
            Compare the photos <ArrowRight />
          </a>
          <a className="text-btn" download="shelf-swap.json" href={asset('/api/sensitivity')}>
            <Download />
            Export experiment
          </a>
        </div>
      </footer>
    </>
  )
}
export function Swap() {
  const [data, set] = useState<Data>()
  const [error, failed] = useState('')
  useEffect(() => {
    api<Data>('/api/sensitivity')
      .then(set)
      .catch((e) => failed(explain(e)))
  }, [])
  return (
    <main className="page swap">
      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : data ? (
        data.pairs.length ? (
          <SideBySide data={data} />
        ) : (
          <Notice>There are no matched runs in this build.</Notice>
        )
      ) : (
        <Spinner label="Opening paired clips…" />
      )}
    </main>
  )
}
