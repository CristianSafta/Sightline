import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Download, ExternalLink, Pause, Play, StepBack, StepForward } from 'lucide-react'
import result from '../docs/workcell.json'
import { checked } from './verifiedMedia'
import { downloadJson } from './portable'
import {
  clip,
  constrain,
  firstLook,
  fps,
  frameAt,
  head,
  interval,
  last,
  marker,
  observe,
  seekTo,
  surface,
  transfer,
  type Method,
} from './workcell'
import './tableReplay.css'

const [left, , width, height] = clip.crop
const title = 'Overhead recording of two metal parts carried from tray to plate and back'
const credit =
  'https://huggingface.co/datasets/argus-science/et3space-workcell/tree/f789cad755533aeaab236350e94fa9bcd5308b27'

export function TableReplay() {
  const ref = useRef<HTMLVideoElement>(null)
  const [frame, setFrame] = useState(firstLook)
  const requested = useRef(firstLook)
  const [method, setMethod] = useState<Method>('video')
  const [gate, setGate] = useState(0)
  const [speed, setSpeed] = useState(0.5)
  const [playing, setPlaying] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  const view = observe(frame, method, gate)

  useEffect(() => {
    const control = new AbortController()
    let src = ''
    const video = ref.current!
    checked({ file: 'table.mp4', sha256: clip.sha256 }, control.signal)
      .then((blob) => {
        if (control.signal.aborted) return
        src = URL.createObjectURL(blob)
        video.src = src
      })
      .catch(() => {
        if (!control.signal.aborted)
          setError('The recording could not be verified. Check that the complete demo is available.')
      })
    let handle = 0
    if (video.requestVideoFrameCallback) {
      const inspect: VideoFrameRequestCallback = (_, meta) => {
        if (!video.paused && !video.seeking) setFrame(constrain(meta.mediaTime * fps))
        handle = video.requestVideoFrameCallback(inspect)
      }
      handle = video.requestVideoFrameCallback(inspect)
    }
    function pause() {
      if (document.hidden) video.pause()
    }
    document.addEventListener('visibilitychange', pause)
    return () => {
      control.abort()
      document.removeEventListener('visibilitychange', pause)
      if (handle) video.cancelVideoFrameCallback(handle)
      video.pause()
      video.removeAttribute('src')
      video.load()
      if (src) URL.revokeObjectURL(src)
    }
  }, [attempt])

  function jump(target: number) {
    const video = ref.current!
    video.pause()
    requested.current = constrain(target)
    setFrame(requested.current)
    if (video.readyState >= 1) video.currentTime = seekTo(requested.current)
  }
  function toggle() {
    const video = ref.current!
    if (!video.paused) {
      jump(frame)
      return
    }
    if (frame === last) jump(0)
    video.playbackRate = speed
    void video.play().catch((reason) => {
      if (reason.name !== 'AbortError' && ref.current === video)
        setError('Playback failed on this device.')
    })
  }
  const move = view.move
  const timing = move?.hands[method][gate]
  const points = timing?.bracket
  const delta = timing && 'difference' in timing ? timing.difference : null
  const sensitive = timing && 'sensitivity' in timing ? timing.sensitivity : null
  const resultText = !move
    ? 'Review the finish'
    : method === 'image' && delta
      ? 'False crossing'
      : delta
        ? interval(delta)
        : 'Unresolved'
  const desc = !move
    ? 'Both parts are back in the tray. The hand leaves the work area.'
    : method === 'image' && delta
      ? 'The first estimate is above this crop. The hand is already by the tray. The apparent crossing comes too late.'
      : delta
        ? 'Gaze reached the destination first. The two times bracket the gap before the hand crossed the line.'
        : 'The hand disappeared for too long to time this move. Check both sides of the gap.'
  const check = transfer.hands[method]
  return (
    <section className="se-block wc-replay" aria-label="Gaze and hand replay">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">Argus Science · One person · Four moves</div>
          <h2>Where are the eyes when the hand is still moving?</h2>
          <p>Watch the green eye tracker cursor move away from the blue hand estimate.</p>
        </div>
        <button
          className="btn small-btn"
          onClick={() => downloadJson(result, 'Sightline-workcell.json')}
        >
          <Download /> Timing data
        </button>
      </div>
      <div className="wc-pair">
        <div className="sh-sheet wc-player">
          <div className="wc-head">
            <span>Fixed camera</span>
            <b>
              {(frame / fps).toFixed(2)} s &nbsp; · &nbsp; Frame {frame}
            </b>
          </div>
          <div className="wc-picture" data-ready={loaded && !error ? 'ready' : 'waiting'}>
            <video
              ref={ref}
              playsInline
              muted
              preload="auto"
              aria-label={title}
              onLoadedMetadata={(e) => {
                if (Math.abs(e.currentTarget.duration - transfer.checks.frames / fps) > 0.01) {
                  setError('The video length does not match the measurements.')
                  return
                }
                e.currentTarget.currentTime = seekTo(requested.current)
              }}
              onSeeked={() => setLoaded(true)}
              onTimeUpdate={(e) => {
                const video = e.currentTarget
                if (!video.requestVideoFrameCallback && !video.paused)
                  setFrame(frameAt(video.currentTime))
              }}
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
              onEnded={() => setFrame(last)}
              onError={(e) => {
                if (e.currentTarget.hasAttribute('src'))
                  setError('The browser could not decode this H.264 recording.')
              }}
            />
            {error || !loaded ? (
              <div className="wc-fallback" role="status">
                {error || 'Checking recording…'}
                {error && (
                  <button
                    className="btn small-btn"
                    onClick={() => {
                      setLoaded(false)
                      setError('')
                      requested.current = frame
                      retry((i) => i + 1)
                    }}
                  >
                    Retry
                  </button>
                )}
              </div>
            ) : (
              <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
                <path
                  d={`M${view.gate - left} 0 v${height}`}
                  stroke="#fff"
                  opacity=".9"
                  strokeWidth=".85"
                  strokeDasharray="3 2"
                />
                {view.point && (
                  <g transform={`translate(${view.point.join(' ')})`}>
                    <circle r="5" fill="#0f64f6" stroke="white" strokeWidth="1.2" />
                    <circle r="1.1" fill="#fff" />
                  </g>
                )}
              </svg>
            )}
            {loaded && !error && (
              <button
                className="wc-on-film"
                aria-label={playing ? 'Pause on this frame' : 'Play from this frame'}
                onClick={toggle}
              >
                <span>{playing ? <Pause /> : <Play />}</span>
              </button>
            )}
          </div>
          <div className="wc-current">
            <span>
              Gaze <b>{view.gaze}</b>
            </span>
            <span>
              Hand <b>{view.hand}</b>
            </span>
          </div>
          <div className="wc-clock">
            <div className="wc-line" aria-hidden="true">
              {transfer.runs.map(([start, stop, key]) => (
                <i key={start} className={'wc-zone-' + key} style={{ flexGrow: stop - start }} />
              ))}
            </div>
            <input
              type="range"
              aria-label="Workbench frame"
              min={0}
              max={last}
              step={1}
              value={frame}
              onChange={(e) => jump(Number(e.target.value))}
              aria-valuetext={`Frame ${frame} of ${last}, gaze ${view.gaze}, hand ${view.hand}`}
            />
          </div>
          <div className="wc-controls">
            <div>
              <button
                aria-label="Previous frame"
                title="Previous frame"
                disabled={frame === 0}
                onClick={() => jump(frame - 1)}
              >
                <StepBack />
              </button>
              <button
                aria-label={playing ? 'Pause recording' : 'Play recording'}
                className="wc-play"
                disabled={!loaded || !!error}
                onClick={toggle}
              >
                {playing ? <Pause /> : <Play />}
              </button>
              <button
                aria-label="Next frame"
                title="Next frame"
                disabled={frame === last}
                onClick={() => jump(frame + 1)}
              >
                <StepForward />
              </button>
            </div>
            <span className="wc-scale">
              <span>Tray</span>
              <span>Plate</span>
              <span>Table</span>
            </span>
            <select
              aria-label="Playback speed"
              value={speed}
              onChange={(e) => {
                setSpeed(Number(e.target.value))
                ref.current!.playbackRate = Number(e.target.value)
              }}
            >
              {[0.25, 0.5, 1].map((rate) => (
                <option key={rate} value={rate}>
                  {rate}×
                </option>
              ))}
            </select>
          </div>
          <p className="wc-sync" data-warning={!!view.note}>
            {view.note || 'The timeline follows the recorded gaze samples.'}
          </p>
        </div>
        <article className="sh-sheet wc-detail">
          <div className="wc-head">
            <span>Choose a move</span>
            <button className="text-btn" onClick={() => jump(423)}>
              See finish <ArrowRight size={14} />
            </button>
          </div>
          <div className="wc-steps" role="group" aria-label="Part movements">
            {transfer.moves.map((m, i) => (
              <button key={m.start} aria-pressed={i === view.index} onClick={() => jump(m.gaze + 4)}>
                <b>{i + 1}</b>
                <span>To {surface(m.dest).toLowerCase()}</span>
              </button>
            ))}
          </div>
          <div className="wc-method sh-choices" role="group" aria-label="Hand method">
            <button aria-pressed={method === 'image'} onClick={() => setMethod('image')}>
              Single frames
            </button>
            <button aria-pressed={method === 'video'} onClick={() => setMethod('video')}>
              Video tracker
            </button>
          </div>
          <div className="wc-reading" data-alert={method === 'image' && !!move}>
            <div className="sh-kicker">
              {move
                ? surface(move.source) +
                  ' to ' +
                  surface(move.dest).toLowerCase() +
                  ' · Move ' +
                  (view.index + 1)
                : 'Final 97 frames'}
            </div>
            <h3>{resultText}</h3>
            <p>{desc}</p>
          </div>
          {move ? (
            <div className="wc-stamps">
              <button onClick={() => jump(move.gaze)}>
                Gaze on {surface(move.dest).toLowerCase()} <b>Frame {move.gaze}</b>
              </button>
              {points && (
                <div>
                  <span>{timing.status === 'gap' ? 'Tracking gap' : 'Hand crossing'}</span>
                  <span>
                    {points.map((p, i) => (
                      <button
                        key={p}
                        aria-label={`${i ? 'After' : 'Before'} crossing, frame ${p}`}
                        onClick={() => jump(p)}
                      >
                        {p}
                      </button>
                    ))}
                  </span>
                </div>
              )}
            </div>
          ) : (
            <div className="wc-stamps">
              <button onClick={() => jump(0)}>
                Compare with start <b>Frame 0</b>
              </button>
            </div>
          )}
          <label className="wc-setting">
            Line position
            <select
              aria-label="Line position"
              value={gate}
              onChange={(e) => setGate(Number(e.target.value))}
            >
              {[1, 0, 2].map((n, i) => (
                <option key={n} value={n}>
                  {['10 px left', 'Centre', '10 px right'][i]}
                </option>
              ))}
            </select>
          </label>
          <p>
            {sensitive && method === 'video' && (
              <>
                Allow a three-frame clock shift and the lead ranges from <b>{interval(sensitive)}</b>
                .{' '}
              </>
            )}
            The hand point passed the position check in{' '}
            <b>
              {check.accepted} of {transfer.checks.frames}
            </b>{' '}
            frames.
          </p>
        </article>
      </div>
      <div className="wc-reality">
        <div>
          <h3>Why check the hand twice?</h3>
          <p>
            We first ran MediaPipe independently on each frame. It left three gaps and gave one
            misleading time. The second pass used earlier video frames to keep track of the same hand.
            The blue point sits between the estimated thumb and index finger. It can miss the hand and
            cannot establish contact.
          </p>
        </div>
        <div>
          <h3>Can we trust the green circle?</h3>
          <p>
            The camera already shows a green cursor. The tracker file and the cursor can disagree during
            a fast change. The timeline uses the file, with{' '}
            {transfer.checks.frames - transfer.checks.usable} frames withheld. We flagged{' '}
            {marker.over12.length} frames with a cursor over 12 pixels from the sample. This recording
            cannot test Astra’s ability to read gaze.
          </p>
        </div>
        <div>
          <h3>Can the head turn on its own?</h3>
          <p>
            In a separate task, this person tried to keep looking at one spot. On {head.turns[1].frames}{' '}
            usable table frames the head rotated at least 30°. Gaze stayed within 5 cm of its starting
            point on {head.turns[1].within50}, and within 2.5 cm on {head.turns[1].within25}.
          </p>
          <a className="text-btn" href="#/shopper?view=evidence&study=gaze">
            Check six other people and the head test <ArrowRight size={14} />
          </a>
        </div>
      </div>
      <p className="wc-credit">
        <a href={credit} className="text-btn" target="_blank" rel="noreferrer">
          Argus Science (2026) <ExternalLink size={12} />
        </a>{' '}
        ET3Space workcell: gaze during targets, head movement and pick and place. Hugging Face dataset
        argus-science/et3space-workcell. © 2026 Argus Science LLC.{' '}
        <a
          href="https://creativecommons.org/licenses/by/4.0/"
          className="text-btn"
          target="_blank"
          rel="noreferrer"
        >
          CC BY 4.0
        </a>
        . Sightline cropped and transcoded the silent transfer sequence and added timing annotations.
      </p>
    </section>
  )
}
