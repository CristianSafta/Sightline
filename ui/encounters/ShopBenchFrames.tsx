import { ChevronLeft, ChevronRight, ArrowUpRight } from 'lucide-react'
import { MountedVideo } from '../MountedVideo'
import { useEffect, useRef, useState } from 'react'
import selections from '../../docs/shopbench-frames.json'
import windows from '../../docs/shopbench-windows.json'
import tracking from '../../docs/shopbench-track.json'

const clips = [...windows.clips].sort(
  (a, b) => a.scenario.localeCompare(b.scenario) || a.shopper.localeCompare(b.shopper),
)
const methods = [
  ['even5', 'Five even'],
  ['motion', 'Motion picks'],
  ['key', 'Key views'],
  ['selected5', 'Product tracking'],
  ['even12', 'Twelve even'],
] as const
const lanes = [
  ['touch', 'Grip'],
  ['lift', 'Lift'],
  ['attempt', 'Short attempt'],
  ['clearance', 'Clear of shelf'],
] as const
type Method = (typeof methods)[number][0]
type Clip = (typeof clips)[number]
const title = (clip: Clip) =>
  clip.scenario.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase()) + ' · ' + clip.shopper
const picks = new Map(selections.cases.map((p) => [p.id, p]))
const tracks: Record<string, { selected5: number[] }> = tracking.cases
const seconds = (frame: number) => (frame / selections.fps).toFixed(2) + ' s'
const contains = (ranges: number[][], i: number) => ranges.some(([a, b]) => a <= i && i <= b)

function Still({ id, frame }: { id: string; frame: number }) {
  const ref = useRef<HTMLVideoElement>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const video = ref.current
    if (!video) return
    // Seek inside the frame to avoid rounding onto the preceding timestamp.
    const seek = () => {
      video.currentTime = (frame + 0.5) / selections.fps
    }
    if (video.readyState >= 1) seek()
    else video.addEventListener('loadedmetadata', seek)
    return () => video.removeEventListener('loadedmetadata', seek)
  }, [frame])
  if (failed)
    return (
      <p role="alert">
        This clip could not be decoded. The selected frames and timing are still available.
      </p>
    )
  return (
    <MountedVideo
      ref={ref}
      muted
      playsInline
      preload="auto"
      src={'/api/shopbench/videos/' + id + '.mp4'}
      aria-label={'Selected frame ' + frame}
      onError={() => setFailed(true)}
    />
  )
}

export function ShopBenchFrames({ tracker }: { tracker: boolean }) {
  const first = tracker ? 'eb1d9ae0c3eb' : '0c83643175da'
  const [id, setId] = useState(first)
  const [method, setMethod] = useState<Method>(tracker ? 'selected5' : 'key')
  const [frame, setFrame] = useState(tracker ? 45 : 37)
  const clip = clips.find((c) => c.id === id)!
  const choices = picks.get(id)!
  const selected = method === 'selected5' ? tracks[id].selected5 : choices[method]
  const last = choices.verified_frames - 1
  const active = lanes.filter(([kind]) => contains(clip.windows[kind], frame)).map(([, name]) => name)
  const pct = (i: number) => (100 * i) / (last + 1) + '%'
  return (
    <section className="sl-clip-check" aria-label="Inspect frame selections">
      <div className="sl-bench-line">
        <h3>Inspect the selected pictures</h3>
        <a
          className="text-btn"
          target="_blank"
          rel="noopener"
          href={'/api/shopbench/index.html?split=dev#' + id}
        >
          Play this visit <ArrowUpRight />
        </a>
      </div>
      <div className="sl-video-study-grid">
        <div>
          <Still key={id} id={id} frame={frame} />
          <div className="sl-bench-line sl-clip-caption" aria-live="polite">
            <b>
              Frame {frame} · {seconds(frame)}
            </b>
            <span>{active.length ? active.join(' · ') : 'Outside marked intervals'}</span>
          </div>
        </div>
        <div className="sl-pick-controls">
          <div className="sl-clip-select">
            <label>
              Visit
              <select
                value={id}
                onChange={(e) => {
                  setId(e.target.value)
                  setFrame(0)
                }}
              >
                {clips.map((c) => (
                  <option key={c.id} value={c.id}>
                    {title(c)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Selection
              <select value={method} onChange={(e) => setMethod(e.target.value as Method)}>
                {methods.map(([value, name]) => (
                  <option key={value} value={value}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div
            className="sl-clip-lanes"
            role="img"
            aria-label={lanes
              .map(
                ([kind, label]) =>
                  label +
                  ' frames ' +
                  (clip.windows[kind].map(([a, b]) => a + ' to ' + b).join(', ') || 'none'),
              )
              .join('. ')}
          >
            <div>
              <span>Selected</span>
              <div>
                {selected.map((i) => (
                  <i key={i} style={{ left: pct(i + 0.5) }} />
                ))}
                <b style={{ left: pct(frame + 0.5) }} />
              </div>
            </div>
            {lanes.map(([kind, label]) => (
              <div key={kind}>
                <span>{label}</span>
                <div>
                  {clip.windows[kind].map(([a, b]) => (
                    <i
                      key={a}
                      data-seen={selected.some((i) => a <= i && i <= b)}
                      style={{ left: pct(a), width: pct(b - a + 1) }}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
          <div className="sl-clip-scrub">
            <button
              aria-label="Previous picture"
              onClick={() => setFrame(frame - 1)}
              disabled={frame === 0}
            >
              <ChevronLeft />
            </button>
            <input
              type="range"
              min={0}
              max={last}
              value={frame}
              onChange={(e) => setFrame(Number(e.target.value))}
              aria-label="Inspect frame"
              aria-valuetext={seconds(frame)}
            />
            <button
              aria-label="Next picture"
              onClick={() => setFrame(frame + 1)}
              disabled={frame === last}
            >
              <ChevronRight />
            </button>
          </div>
          <div className="sl-clip-picks" role="group" aria-label="Selected frames">
            {selected.map((i) => (
              <button key={i} aria-pressed={i === frame} onClick={() => setFrame(i)}>
                {seconds(i)}
              </button>
            ))}
          </div>
          <p className="sl-limit">
            Choose a sample or scrub between them. Green intervals contain a selected frame. Amber
            intervals were missed. Clearance counts only temporary removals.
          </p>
        </div>
      </div>
    </section>
  )
}
