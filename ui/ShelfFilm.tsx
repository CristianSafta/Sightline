import { useEffect, useRef, useState } from 'react'
import { Pause, Play, RotateCcw, ScanLine } from 'lucide-react'
import { MountedVideo } from './MountedVideo'
import { asset } from './portable'
import { videoFacts as film, movieFrame, phase, slots, type Route } from './shelfChange'

const { fps, frames } = film
const last = frames - 1
const chapters = [
  [0, 'Start'],
  [32, 'Grip'],
  [66, 'In hand'],
  [100, 'Set down'],
  [132, 'End'],
] as const

function SlotOverlay() {
  return (
    <svg className="act-overlay" viewBox="0 0 1280 720" aria-hidden="true">
      {slots.map((k) => {
        const slot = film.anchors.slots[k],
          box = slot.opening_xy_px
        const [x, y] = box[1]
        return (
          <g key={k}>
            <polygon points={box.join(' ')} fill="none" stroke="#0c1835" strokeWidth="5" opacity=".62" />
            <polygon points={box.join(' ')} fill="none" stroke="#81f7ee" strokeWidth="2.6" />
            <path d={`M${x} ${y} h31`} stroke="#81f7ee" strokeWidth="2.4" />
            <rect x={x + 30} y={y - 20} width="50" height="40" rx="9" fill="#0c2239" />
            <text x={x + 55} y={y + 9} fill="#81f7ee" fontSize={26} fontWeight={700} textAnchor="middle">
              {k}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

export function ShelfFilm({ route }: { route: Route }) {
  const ref = useRef<HTMLVideoElement>(null)
  const [frame, setFrame] = useState(66)
  const [playing, play] = useState(false)
  const [ready, loaded] = useState(false)
  const [initial, poster] = useState(true)
  const [issue, fail] = useState('')
  const [guides, draw] = useState(true)
  useEffect(() => {
    const v = ref.current!
    if (!v.requestVideoFrameCallback) return
    const tick: VideoFrameRequestCallback = (_time, info) => {
      setFrame(movieFrame(info.mediaTime))
      id = v.requestVideoFrameCallback(tick)
    }
    let id = v.requestVideoFrameCallback(tick)
    return () => v.cancelVideoFrameCallback(id)
  }, [])
  function seek(i: number) {
    const v = ref.current
    if (!v || !ready) return
    v.pause()
    poster(false)
    v.currentTime = (i + 0.15) / fps
    setFrame(i)
  }
  function start(restart = false) {
    const v = ref.current
    if (!v || !ready) return
    if (!restart && !v.paused) {
      v.pause()
      return
    }
    if (restart || initial || v.ended || frame === last) v.currentTime = 0
    poster(false)
    fail('')
    void v.play().catch((e) => {
      if (e.name !== 'AbortError')
        fail('Playback unavailable. You can still inspect the study pictures below.')
    })
  }
  const title = phase(route, frame)
  return (
    <section className="panel act-stage change-stage">
      <header className="act-row">
        <div>
          <h2>Where did the can end up?</h2>
          <p>Synthetic aisle · Berry · 24 fps</p>
        </div>
        <button className="btn" aria-pressed={guides} onClick={() => draw((v) => !v)}>
          <ScanLine />
          Slot guides
        </button>
      </header>
      <div className="act-photo change-video">
        <MountedVideo
          muted
          playsInline
          preload="auto"
          aria-label={'Simulated transfer from slot ' + route[0] + ' to slot ' + route[1]}
          ref={ref}
          src={asset('/api/interactions/' + film.movies[route].file)}
          onLoadedMetadata={(e) => {
            e.currentTarget.currentTime = 66 / fps
          }}
          onTimeUpdate={(e) => {
            if (typeof e.currentTarget.requestVideoFrameCallback !== 'function')
              setFrame(movieFrame(e.currentTarget.currentTime))
          }}
          onSeeked={(e) => {
            setFrame(movieFrame(e.currentTarget.currentTime))
            loaded(true)
          }}
          onPlay={() => play(true)}
          onPause={() => play(false)}
          onEnded={() => {
            setFrame(last)
            play(false)
          }}
          onError={() => fail('This player cannot open the clip. Inspect the study pictures below.')}
        />
        {guides && <SlotOverlay />}
        {!ready && !issue && <span>Loading clip…</span>}
        {issue && <span role="alert">{issue}</span>}
        <button
          aria-label={playing ? 'Pause video' : 'Play video'}
          disabled={!ready}
          onClick={() => start()}
          className="change-surface"
          tabIndex={-1}
        />
        {ready && !issue && (
          <div className="change-phase">
            <span>Script</span>
            {title}
          </div>
        )}
      </div>
      <div className="change-controls">
        <div>
          <button className="btn primary" disabled={!ready} onClick={() => start()}>
            {playing ? <Pause /> : <Play />}
            {playing ? 'Pause' : initial ? 'Play from start' : frame === last ? 'Replay' : 'Play'}
          </button>
          <button
            className="icon"
            aria-label="Restart movie"
            disabled={!ready}
            onClick={() => start(true)}
          >
            <RotateCcw />
          </button>
          <input
            type="range"
            aria-label="Video frame"
            aria-valuetext={'Frame ' + frame + ' · ' + title}
            min={0}
            max={last}
            step={1}
            disabled={!ready}
            value={frame}
            onChange={(e) => seek(Number(e.target.value))}
          />
          <span className="mono">{(frame / fps).toFixed(2)} s</span>
        </div>
        <div role="group" aria-label="Scripted moments">
          {chapters.map(([n, name]) => (
            <button key={n} disabled={!ready} onClick={() => seek(n)} aria-pressed={frame === n}>
              <b>{name}</b>
              <span>{(n / fps).toFixed(2)} s</span>
            </button>
          ))}
        </div>
      </div>
    </section>
  )
}
