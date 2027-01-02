import { useEffect, useRef, useState, type RefObject, type CSSProperties } from 'react'
import { MountedVideo } from './MountedVideo'
import {
  Aperture,
  ChevronDown,
  Maximize,
  Minimize,
  Pause,
  Play,
  Scan,
  Grid2X2,
  EyeOff,
  StepBack,
  StepForward,
} from 'lucide-react'
import { type Study, type Run, type Point, mediaUrl } from './api'
import { clamp, clock, focusWindow, keyColor, middle, project, seconds, zoneName } from './utils'
import { Menu } from './kit'

export type View = 'Heatmap' | 'Tracking' | 'Zones' | 'Original'
export type Selection = {
  active: string | null
  hover: string | null
  onSelect: (id: string) => void
  onHover: (id: string | null) => void
}
const modes = { Heatmap: Aperture, Tracking: Scan, Zones: Grid2X2, Original: EyeOff }
const points = (list: Point[]) => list.map(([x, y]) => x * 1000 + ',' + y * 1000).join(' ')

export function Overlay({
  study,
  run,
  index,
  view,
  select,
  showTime = true,
}: {
  study: Study
  run?: Run
  index: number
  view: View
  select?: Selection
  showTime?: boolean
}) {
  const layout = study.layout
  const observation = run?.result?.observations[index]
  const durations = run?.metrics?.durations
  const max = Math.max(...Object.keys(study.polygons).map((id) => durations?.[id] || 0), 1)
  const highlight = select?.hover ?? select?.active
  const head = observation?.head ?? (index === 0 ? layout.head : null)
  const isHeat = view === 'Heatmap' && !!durations
  const isTrack = view === 'Tracking'
  const selected = highlight || (isTrack ? observation?.zone : null)
  const targetZone = observation?.zone
  const [cx, cy] = head ? [(head[0] + head[2]) / 2, (head[1] + head[3]) / 2] : [0, 0]
  if (view === 'Original') return null
  return (
    <div className={'overlay ' + view.toLowerCase()}>
      <svg role="presentation" className="gridlines" viewBox="0 0 1000 1000" preserveAspectRatio="none">
        {Object.entries(study.polygons).map(([id, poly], i) => {
          const fraction = (durations?.[id] || 0) / max
          const centroid = project(
            layout.corners,
            ((i % layout.cols) + 0.5) / layout.cols,
            (Math.floor(i / layout.cols) + 0.5) / layout.rows,
          )
          const shape = points(poly)
          const width = Math.max(...poly.map((p) => p[0])) - Math.min(...poly.map((p) => p[0]))
          const height = Math.max(...poly.map((p) => p[1])) - Math.min(...poly.map((p) => p[1]))
          const hot = selected === id
          const hue = 49 - 45 * fraction
          return (
            <g key={id}>
              {isHeat && fraction > 0 && (
                <g opacity={highlight && highlight !== id ? 0.36 : 1}>
                  <defs>
                    <radialGradient id={'heat-' + id}>
                      <stop
                        offset="0%"
                        stopColor={`hsl(${hue},100%,51%)`}
                        stopOpacity={0.62 + 0.3 * fraction}
                      />
                      <stop
                        offset="32%"
                        stopColor={`hsl(${hue + 9},100%,51%)`}
                        stopOpacity={0.43 + 0.4 * fraction}
                      />
                      <stop offset="64%" stopColor="#ffd838" stopOpacity={0.24 + 0.3 * fraction} />
                      <stop offset="100%" stopColor="#ffec5e" stopOpacity="0" />
                    </radialGradient>
                    <clipPath id={'mask-' + id}>
                      <polygon points={shape} />
                    </clipPath>
                  </defs>
                  <ellipse
                    clipPath={'url(#mask-' + id + ')'}
                    fill={'url(#heat-' + id + ')'}
                    cx={centroid[0] * 1000}
                    cy={centroid[1] * 1000}
                    rx={width * (380 + fraction * 230)}
                    ry={height * (380 + fraction * 230)}
                  />
                </g>
              )}
              <polygon
                points={shape}
                fill={hot ? 'rgba(255,255,255,.16)' : 'transparent'}
                stroke="rgba(0,0,0,.28)"
                strokeWidth={hot ? 4 : 2}
                vectorEffect="non-scaling-stroke"
              />
              <polygon
                points={shape}
                fill="none"
                stroke={hot ? '#fff' : 'rgba(255,255,255,.82)'}
                strokeWidth={hot ? 2.6 : 1}
                vectorEffect="non-scaling-stroke"
              />
            </g>
          )
        })}
        {isTrack && observation?.point && targetZone !== 'unknown' && (
          <>
            {head && (
              <line
                x1={cx * 1000}
                y1={cy * 1000}
                x2={observation.point[0] * 1000}
                y2={observation.point[1] * 1000}
                stroke="#fff"
                strokeWidth={2}
                strokeDasharray="5 5"
                vectorEffect="non-scaling-stroke"
              />
            )}
          </>
        )}
      </svg>
      {isTrack && head && (
        <div
          className="head-marker"
          style={{
            left: head[0] * 100 + '%',
            top: head[1] * 100 + '%',
            width: (head[2] - head[0]) * 100 + '%',
            height: (head[3] - head[1]) * 100 + '%',
          }}
        />
      )}
      {isTrack && observation?.point && targetZone !== 'unknown' && (
        <span
          className="aim"
          style={{ left: observation.point[0] * 100 + '%', top: observation.point[1] * 100 + '%' }}
        />
      )}
      {Object.entries(study.polygons).map(([id, poly]) => {
        const x = poly[0][0],
          y = poly[0][1],
          hot = id === selected
        // Keep each target's DOM hit box local to the projected cell. A full-frame
        // invisible hit box makes keyboard focus and assistive clicks misleading.
        const xs = poly.map((p) => p[0]),
          ys = poly.map((p) => p[1])
        const left = Math.min(...xs),
          top = Math.min(...ys)
        const w = Math.max(...xs) - left,
          h = Math.max(...ys) - top
        const local = (v: number, a: number, r: number) => ((v - a) * 100) / r + '%'
        const tag = (
          <span
            className={'zone-tag' + (hot ? ' chosen' : '')}
            style={{
              left: select ? local(x, left, w) : x * 100 + '%',
              top: select ? local(y, top, h) : y * 100 + '%',
            }}
          >
            {id}
            {isHeat && showTime && layout.cols < 4 && <em>{seconds(durations![id])}</em>}
          </span>
        )
        if (!select) return <span key={id}>{tag}</span>
        return (
          <button
            key={id}
            type="button"
            className="zone-hit"
            style={{
              inset: 'auto',
              left: left * 100 + '%',
              top: top * 100 + '%',
              width: w * 100 + '%',
              height: h * 100 + '%',
              clipPath:
                'polygon(' +
                poly.map((p) => local(p[0], left, w) + ' ' + local(p[1], top, h)).join(',') +
                ')',
            }}
            aria-label={'Inspect ' + id + ' ' + zoneName(layout, id)}
            aria-pressed={select.active === id}
            onPointerEnter={() => select.onHover(id)}
            onPointerLeave={() => select.onHover(null)}
            onFocus={(e) => {
              if (e.target.matches(':focus-visible')) select.onHover(id)
            }}
            onBlur={() => select.onHover(null)}
            onClick={() => select.onSelect(id)}
          >
            {tag}
          </button>
        )
      })}
    </div>
  )
}

export type PlayerControls = {
  time: number
  seek: (ms: number) => void
  video: RefObject<HTMLVideoElement | null>
  jump: (index: number) => void
}
export function usePlayer(study: Study, initial = 0): PlayerControls {
  const video = useRef<HTMLVideoElement>(null)
  const [time, setTime] = useState(initial)
  const duration = study.media.duration_ms
  useEffect(() => {
    const v = video.current
    if (!v) return
    let frame = 0
    const update = () => {
      setTime(Math.min(Math.round(v.currentTime * 1000), duration))
    }
    const animate = () => {
      update()
      if (!v.paused) frame = requestAnimationFrame(animate)
    }
    const start = () => {
      cancelAnimationFrame(frame)
      animate()
    }
    v.addEventListener('play', start)
    v.addEventListener('seeked', update)
    v.addEventListener('pause', update)
    v.addEventListener('timeupdate', update)
    return () => {
      cancelAnimationFrame(frame)
      v.removeEventListener('play', start)
      v.removeEventListener('seeked', update)
      v.removeEventListener('pause', update)
      v.removeEventListener('timeupdate', update)
    }
  }, [duration, study.media_id])
  function seek(ms: number) {
    const t = clamp(ms, 0, duration)
    const v = video.current
    if (v) {
      v.pause()
      v.currentTime = t / 1000
    }
    setTime(t)
  }
  return {
    time,
    seek,
    video,
    jump: (i) => seek(middle(study.windows[clamp(i, 0, study.windows.length - 1)])),
  }
}

export function Player({
  study,
  run,
  select,
  controls,
  review = false,
  initialTracking = false,
}: {
  study: Study
  run?: Run
  select?: Selection
  controls: PlayerControls
  review?: boolean
  initialTracking?: boolean
}) {
  const { time, video, seek, jump } = controls
  const root = useRef<HTMLDivElement>(null)
  const [playing, setPlaying] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const [mode, setMode] = useState<View>(review ? 'Zones' : initialTracking ? 'Tracking' : 'Heatmap')
  const [speed, setSpeed] = useState(1)
  const [error, setError] = useState(false)
  const index = focusWindow(study, time)
  const { duration_ms, width, height } = study.media
  const current = run?.result?.observations[index]
  const view = run || mode === 'Original' ? mode : 'Zones'
  // The linked stills use half-second sample midpoints such as 00:07.75.
  const precision = view === 'Tracking' ? 2 : 1
  const Mode = modes[view]
  const toggle = () => {
    const v = video.current
    if (!v) return
    if (!v.paused) v.pause()
    else
      void v.play().catch((e) => {
        if (e.name !== 'AbortError') setError(true)
      })
  }
  useEffect(() => {
    const changed = () => setFullscreen(document.fullscreenElement === root.current)
    document.addEventListener('fullscreenchange', changed)
    return () => document.removeEventListener('fullscreenchange', changed)
  }, [])
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey) return
      if (
        e.target instanceof HTMLElement &&
        e.target.closest('input, textarea, select, .popover, [contenteditable]')
      )
        return
      if (!review && document.querySelector('dialog[open]')) return
      if (e.key === ' ') {
        if (e.target instanceof HTMLElement && e.target.closest('button, a, summary')) return
        e.preventDefault()
        toggle()
      }
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault()
        jump(index + (e.key === 'ArrowRight' ? 1 : -1))
      }
    }
    document.addEventListener('keydown', keys)
    return () => document.removeEventListener('keydown', keys)
  })
  return (
    <div className={'player' + (fullscreen ? ' is-full' : '')} ref={root}>
      <div className="player-frame">
        <div className="footage" style={{ '--aspect': width / height } as CSSProperties}>
          <MountedVideo
            ref={video}
            preload="auto"
            muted
            playsInline
            poster={mediaUrl(study.media_id, 'frame.webp')}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onLoadedMetadata={(e) => {
              if (time > 0) e.currentTarget.currentTime = time / 1000
            }}
            onError={() => setError(true)}
            src={mediaUrl(study.media_id)}
            onClick={toggle}
          />
          {!error && <Overlay study={study} run={run} view={view} index={index} select={select} />}
          {error && (
            <div className="video-error">
              The clip could not play. Check the saved recording and this browser’s H.264 support.
            </div>
          )}
        </div>
        <div className="view-options">
          <Menu
            label={
              <>
                <Mode size={15} />
                {view === 'Heatmap' ? 'Full-clip heatmap' : view}
              </>
            }
            text="Video overlay"
            style="video-mode"
          >
            <small>Overlay</small>
            {(Object.keys(modes) as View[]).map((key) => {
              if (!run && key !== 'Zones' && key !== 'Original') return null
              const M = modes[key]
              return (
                <button
                  key={key}
                  className={key === view ? 'selected' : ''}
                  onClick={() => setMode(key)}
                >
                  <M />
                  {key === 'Heatmap' ? 'Full-clip heatmap' : key}
                </button>
              )
            })}
          </Menu>
        </div>
        {current && view !== 'Original' && (
          <div className="now-playing">
            <span className="current-prefix">Now</span>
            <span className="dot" style={{ background: keyColor(current.zone, study.layout) }} />
            {current.zone.length === 2 && <span className="mono">{current.zone}</span>}
            {zoneName(study.layout, current.zone)}
          </div>
        )}
      </div>
      <div className="player-toolbar">
        <button
          className="icon"
          title="Previous sample"
          aria-label="Previous sample"
          onClick={() => jump(index - 1)}
          disabled={index === 0}
        >
          <StepBack />
        </button>
        <button
          className="icon playback"
          title={playing ? 'Pause' : 'Play'}
          aria-label={playing ? 'Pause' : 'Play'}
          onClick={toggle}
        >
          {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
        </button>
        <button
          className="icon"
          title="Next sample"
          aria-label="Next sample"
          onClick={() => jump(index + 1)}
          disabled={index === study.windows.length - 1}
        >
          <StepForward />
        </button>
        <span className="mono time">
          {clock(time, precision)} <i>/</i> <em>{clock(duration_ms, precision)}</em>
        </span>
        <input
          aria-label="Video time"
          type="range"
          min="0"
          max={duration_ms}
          value={time}
          step="1"
          onChange={(e) => seek(Number(e.target.value))}
          style={{ '--at': percentTime(time, duration_ms) } as CSSProperties}
        />
        <button
          className="speed"
          title="Playback speed"
          onClick={() => {
            const next = speed === 1 ? 1.5 : speed === 1.5 ? 2 : speed === 2 ? 0.5 : 1
            if (video.current) video.current.playbackRate = next
            setSpeed(next)
          }}
        >
          {speed}×<ChevronDown size={11} />
        </button>
        {document.fullscreenEnabled && (
          <button
            className="icon"
            aria-label="Toggle full screen"
            onClick={() => {
              if (fullscreen) void document.exitFullscreen()
              else void root.current?.requestFullscreen()
            }}
          >
            {fullscreen ? <Minimize /> : <Maximize />}
          </button>
        )}
      </div>
    </div>
  )
}

const percentTime = (time: number, total: number) => (100 * time) / total + '%'
