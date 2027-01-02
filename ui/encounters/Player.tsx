import { useEffect, useImperativeHandle, useMemo, useRef, useState, type Ref } from 'react'
import { MountedVideo } from '../MountedVideo'
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  Focus,
  Maximize2,
  Minimize2,
  Pause,
  Play,
  Video,
} from 'lucide-react'
import script from '../../demo/encounters/script.json'
import secondScript from '../../demo/encounters/script-secondary.json'
import { clock, seconds } from '../utils'
import {
  counts,
  labels,
  modelName,
  nearest,
  playbackTime,
  readablePosition,
  replayGaze,
  videoPath,
  type Visit,
  type Reading,
  type Finding,
} from './data'
import { heatPixels } from './heat'
import { EvidenceFrames } from './EvidenceFrames'

export type Control = { show: (event: Finding, ms: number) => void; restoreMap: () => void }
type View = 'heat' | 'moment' | 'film'
type Props = {
  visit: Visit
  reading: Reading | undefined
  ref: Ref<Control>
  initialSample: number
  combined?: boolean
  moving: boolean
  clear: () => void
  jump: (event: Finding, at: number) => void
  selected?: Finding
}

export function Player({
  visit,
  reading,
  ref,
  moving,
  clear,
  selected,
  initialSample,
  jump,
  combined,
}: Props) {
  const media = useRef<HTMLVideoElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLElement>(null)
  const duration = visit.duration_ms
  const [playing, play] = useState(false)
  const [full, maximize] = useState(false)
  const [failed, setFailed] = useState(false)
  const gaze = useMemo(() => replayGaze(reading), [reading])
  const [includeInferred, setIncludeInferred] = useState(true)
  const inferred = gaze.filter((s) => s.basis === 'inferred').length
  const eyes = gaze.filter((s) => s.basis === 'eyes').length
  const initialTime = gaze[initialSample - 1]?.ms
  const pendingSeek = useRef<number | undefined>(initialTime)
  const pinned = useRef(reading?.gaze[initialSample - 1]?.ms ?? -1)
  const everyFrame = visit.local_every_frame && reading === visit.lanes.local?.result && gaze.length > 0
  const [view, mode] = useState<View>(moving || initialTime !== undefined ? 'moment' : 'heat')
  const [ms, setTime] = useState(initialTime ?? 0)
  const [presented, setPresented] = useState<number>()
  const [settledAt, setSettledAt] = useState<number>()
  const [anchor, setAnchor] = useState(0)
  const sample = nearest(gaze, playing && everyFrame ? (presented ?? ms) : ms)
  const scheduled = sample && reading?.gaze[gaze.indexOf(sample)]?.ms
  const mapped = counts(gaze)
  const frame = sample ? gaze.indexOf(sample) : 0
  const pos = everyFrame ? frame / (gaze.length - 1) : ms / duration
  // A nearby scrub position can show a different frame. Only draw points
  // after the decoder has reached the requested instant and playback is paused.
  const settled =
    !playing && settledAt !== undefined && Math.abs(settledAt - playbackTime(ms, duration)) < 0.002
  const atSample = settled && sample?.ms === ms
  const evidence = selected && view === 'film' && settled && ms === anchor ? selected : undefined
  const pin = evidence?.ms === anchor ? evidence : undefined
  const activeView = view === 'heat' && moving ? 'moment' : view
  const hidden = activeView === 'heat' && !includeInferred ? inferred : 0
  const onMap = activeView === 'heat' && mapped.target > hidden
  useEffect(() => {
    if (!reading || !canvas.current) return
    const surface = canvas.current
    const scale = 560 / Math.max(visit.width, visit.height)
    surface.width = Math.round(visit.width * scale)
    surface.height = Math.round(visit.height * scale)
    const context = surface.getContext('2d')
    if (!context) return
    const image = context.createImageData(surface.width, surface.height)
    image.data.set(heatPixels(surface.width, surface.height, reading.gaze, includeInferred))
    context.putImageData(image, 0, 0)
  }, [reading, visit.width, visit.height, includeInferred])
  useEffect(() => {
    const update = () => maximize(document.fullscreenElement === stage.current)
    document.addEventListener('fullscreenchange', update)
    return () => document.removeEventListener('fullscreenchange', update)
  }, [])
  function seek(time: number) {
    const player = media.current
    if (!player) return
    player.pause()
    setSettledAt(undefined)
    setTime(time)
    if (!player.readyState) {
      pendingSeek.current = time
      return
    }
    pendingSeek.current = undefined
    player.currentTime = playbackTime(time, duration)
  }
  // Pin by requested time, not ordinal. A local frame that falls between the
  // shared 12 samples should return to that exact frame after toggling back.
  useEffect(() => {
    if (!reading || pinned.current < 0) return
    const requested = nearest(reading.gaze, pinned.current)
    const held = requested && gaze[reading.gaze.indexOf(requested)]
    if (held) seek(held.ms)
  }, [gaze, reading])
  useImperativeHandle(ref, () => ({
    restoreMap() {
      mode(moving ? 'moment' : 'heat')
      if (moving && sample) {
        pinned.current = scheduled ?? sample.ms
        seek(sample.ms)
      }
    },
    show(_event, at) {
      mode('film')
      pinned.current = -1
      setAnchor(at)
      seek(at)
      // The evidence strip replaces the sample buttons after React commits.
      // Keep it beside the selected action, including on short laptop screens.
      window.requestAnimationFrame(() => {
        const player = panel.current
        if (!player) return
        const bounds = player.getBoundingClientRect()
        if (bounds.top >= 0 && bounds.bottom <= window.innerHeight) return
        const target =
          bounds.height <= window.innerHeight - 16
            ? player
            : (player.querySelector('.sl-frames') ?? player)
        target.scrollIntoView({ block: 'nearest', behavior: 'instant' })
      })
    },
  }))
  function toggle() {
    const v = media.current
    if (!v) return
    if (!v.paused) {
      v.pause()
      return
    }
    clear()
    pinned.current = -1
    if (v.ended || v.currentTime >= v.duration - 0.034) v.currentTime = 0
    void v.play().catch(() => {})
  }
  function focus(index: number) {
    clear()
    mode('moment')
    pinned.current = reading?.gaze[index]?.ms ?? -1
    seek(gaze[index].ms)
  }
  // Only every-frame mode has a prediction for each presented video frame.
  // Timeupdate alone is too coarse to show a moving gaze point safely.
  useEffect(() => {
    const player = media.current
    if (
      !player ||
      !everyFrame ||
      !playing ||
      activeView !== 'moment' ||
      !player.requestVideoFrameCallback
    )
      return
    const update: VideoFrameRequestCallback = (_, { mediaTime }) => {
      setPresented(Math.round(mediaTime * 1000))
      id = player.requestVideoFrameCallback(update)
    }
    let id = player.requestVideoFrameCallback(update)
    return () => {
      player.cancelVideoFrameCallback(id)
      setPresented(undefined)
    }
  }, [playing, everyFrame, activeView])
  const live =
    playing && everyFrame && presented !== undefined
      ? gaze[Math.round((presented * 12) / 1000)]
      : undefined
  const visible =
    activeView === 'moment' ? (atSample ? sample : live?.ms === presented ? live : undefined) : undefined
  const current = visible?.state === 'target' ? visible : undefined
  // Script markers belong exclusively to the fixed, recorded demo. The live
  // report is deliberately blind to expected targets, even for the same video.
  const reference =
    visit.id !== 'example'
      ? undefined
      : visit.media_id === 'example'
        ? script.gaze
        : visit.media_id === 'example-b'
          ? secondScript.gaze
          : undefined
  const target =
    activeView === 'moment' && atSample && sample?.ms === scheduled
      ? reference?.find((point) => point.ms === scheduled && point.state === 'target')
      : undefined
  const aim = target && target.x !== null && target.y !== null ? { x: target.x, y: target.y } : undefined
  const distance =
    aim && current
      ? Math.round(Math.hypot((current.x! - aim.x) * visit.width, (current.y! - aim.y) * visit.height))
      : null
  function onTime() {
    if (pendingSeek.current !== undefined) return
    const time = Math.round((media.current?.currentTime ?? 0) * 1000)
    setTime((v) => (Math.abs(v - time) < 16 ? v : Math.min(time, duration)))
  }
  const ratio = visit.width / visit.height
  return (
    <section ref={panel} className="sl-card sl-player" aria-label="Attention and video">
      <div className="sl-line sl-player-head">
        <h2>
          <Eye />
          {combined ? modelName(visit, 'local') : 'Attention'}
        </h2>
        <div className="sl-modes" role="group" aria-label="Video overlay">
          {(
            [
              ['heat', 'Heatmap'],
              ['moment', 'Moment'],
              ['film', 'Video'],
            ] as const
          ).map(([key, name]) => (
            <button
              key={key}
              aria-pressed={activeView === key}
              disabled={key === 'heat' && moving}
              title={
                key === 'heat' && moving
                  ? 'Camera moved. Inspect individual samples instead.'
                  : undefined
              }
              onClick={() => {
                if (key === 'moment' && sample) return focus(gaze.indexOf(sample))
                clear()
                pinned.current = -1
                mode(key)
              }}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
      <div className="sl-stage" ref={stage}>
        <div
          className="sl-image"
          style={{
            aspectRatio: visit.width + '/' + visit.height,
            width:
              'min(100%, calc(' +
              (full ? '(100dvh - 62px)' : 'var(--sl-frame-limit, 535px)') +
              ' * ' +
              ratio +
              '))',
          }}
        >
          <MountedVideo
            ref={media}
            src={videoPath(visit.media_id)}
            poster={videoPath(visit.media_id, 'frame.webp')}
            muted
            playsInline
            preload="auto"
            aria-label="Shopper video"
            onLoadedMetadata={(e) => {
              // A delayed response may arrive after a new sample or Play. Apply
              // only the latest position without pausing playback a second time.
              const requested = pendingSeek.current
              pendingSeek.current = undefined
              if (requested !== undefined)
                e.currentTarget.currentTime = playbackTime(requested, duration)
            }}
            onPlay={() => {
              setSettledAt(undefined)
              play(true)
            }}
            onPause={(e) => {
              play(false)
              const v = e.currentTarget
              if (everyFrame && activeView === 'moment' && !v.seeking && !v.ended && pinned.current < 0)
                focus(Math.min(gaze.length - 1, Math.floor(v.currentTime * 12)))
            }}
            onTimeUpdate={onTime}
            onSeeked={(e) => {
              onTime()
              if (e.currentTarget.paused) setSettledAt(e.currentTarget.currentTime)
            }}
            onEnded={() => {
              play(false)
              if (everyFrame && activeView === 'moment') focus(gaze.length - 1)
            }}
            onError={() => setFailed(true)}
          />
          <canvas ref={canvas} className="sl-density" hidden={!onMap} aria-hidden />
          {current && (
            <span
              className="sl-point"
              data-basis={current.basis}
              style={{ left: current.x! * 100 + '%', top: current.y! * 100 + '%' }}
            />
          )}
          {aim && (
            <span
              className="sl-aim"
              aria-hidden
              style={{ left: aim.x * 100 + '%', top: aim.y * 100 + '%' }}
            />
          )}
          {pin && pin.x !== null && pin.y !== null && (
            <span
              className="sl-point sl-action-pin"
              style={{ left: pin.x * 100 + '%', top: pin.y * 100 + '%' }}
            />
          )}
          {activeView === 'heat' && !onMap && (
            <span className="sl-film-note">
              {hidden
                ? 'No eye-supported points. Inferred points are hidden.'
                : gaze.length
                  ? 'No samples could be placed on the image'
                  : 'No gaze results available'}
            </span>
          )}
          {visible && (
            <span className="sl-film-note">
              {labels[visible.state]} · {seconds(visible.ms, 2)}
            </span>
          )}
          {activeView === 'moment' && !visible && !everyFrame && (
            <span className="sl-film-note">Between samples</span>
          )}
          {evidence && (
            <span className="sl-film-note">
              <Focus />
              {pin ? 'Action evidence' : anchor < evidence.ms ? 'Before' : 'After'} ·{' '}
              {seconds(anchor, 2)}
            </span>
          )}
          {failed ? (
            <p className="sl-film-note">
              Video unavailable. Check the saved recording and H.264 support.
            </p>
          ) : (
            <button
              className="sl-target"
              aria-label={playing ? 'Pause on picture' : 'Play on picture'}
              tabIndex={-1}
              onClick={toggle}
            />
          )}
        </div>
        <div className="sl-playbar">
          <button
            className="icon"
            disabled={failed}
            onClick={toggle}
            aria-label={playing ? 'Pause video' : 'Play video'}
          >
            {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
          </button>
          <span>{clock(ms, 1)}</span>
          <input
            type="range"
            min="0"
            max={everyFrame ? gaze.length - 1 : duration}
            value={everyFrame ? frame : ms}
            onChange={(e) => {
              if (everyFrame && activeView === 'moment') return focus(+e.target.value)
              clear()
              pinned.current = -1
              seek(everyFrame ? gaze[+e.target.value].ms : +e.target.value)
            }}
            style={{
              background:
                'linear-gradient(to right,#b5baff ' + 100 * pos + '%,#505766 ' + 100 * pos + '%)',
            }}
            aria-label="Video time"
            aria-valuetext={seconds(ms, 2)}
          />
          <span>{clock(duration, 1)}</span>
          {document.fullscreenEnabled && (
            <button
              className="icon"
              aria-label={full ? 'Exit fullscreen' : 'Fullscreen'}
              onClick={() =>
                void (full ? document.exitFullscreen() : stage.current?.requestFullscreen())?.catch(
                  () => {},
                )
              }
            >
              {full ? <Minimize2 /> : <Maximize2 />}
            </button>
          )}
        </div>
      </div>
      {selected && activeView === 'film' ? (
        <EvidenceFrames
          key={visit.id + '-' + visit.lanes.astra?.result?.events?.indexOf(selected)}
          visit={visit}
          item={selected}
          current={anchor}
          jump={jump}
        />
      ) : (
        <div className="sl-samples">
          <div className="sl-line">
            <div>
              <strong>
                {hidden
                  ? mapped.target - hidden + ' shown · ' + hidden + ' hidden'
                  : gaze.length
                    ? mapped.target + ' of ' + gaze.length + ' mapped'
                    : 'No gaze estimates'}
              </strong>
              {gaze.length > 0 && (
                <small>
                  {' '}
                  · {mapped.away} outside · {mapped.unclear} unclear
                </small>
              )}
            </div>
            {activeView === 'heat' && onMap && (
              <small className="sl-legend" title="Overlapping gaze samples, same scale for both models">
                {everyFrame ? 'Low' : '1'}
                <i />
                {everyFrame ? 'High overlap' : '3+ samples'}
              </small>
            )}
          </div>
          {(eyes > 0 || inferred > 0) && (
            <div className="sl-line sl-gaze-basis">
              <span>
                <b>{eyes} eye-supported</b> · <b>{inferred} inferred</b>
              </span>
              {inferred > 0 && activeView === 'heat' && (
                <label>
                  <input
                    type="checkbox"
                    checked={includeInferred}
                    onChange={(e) => setIncludeInferred(e.target.checked)}
                  />
                  Include inferred points on heatmap
                </label>
              )}
            </div>
          )}
          {everyFrame ? (
            <div className="sl-frame-step" role="group" aria-label="Inspect gaze frames">
              <button
                className="icon"
                aria-label="Previous frame"
                disabled={failed || frame === 0}
                onClick={() => focus(frame - 1)}
              >
                <ChevronLeft />
              </button>
              <button className="text-btn" disabled={failed} onClick={() => focus(frame)}>
                Frame {frame + 1} of {gaze.length} · {seconds(sample!.ms, 2)}
              </button>
              <button
                className="icon"
                aria-label="Next frame"
                disabled={failed || frame === gaze.length - 1}
                onClick={() => focus(frame + 1)}
              >
                <ChevronRight />
              </button>
            </div>
          ) : (
            <div className="sl-ticks" role="group" aria-label="Inspect gaze samples">
              {gaze.map((s, i) => (
                <button
                  key={s.ms}
                  aria-label={
                    'Sample ' +
                    (i + 1) +
                    ' at ' +
                    seconds(s.ms, 2) +
                    ' · ' +
                    readablePosition(s) +
                    (s.basis === 'inferred'
                      ? ' · Inferred'
                      : s.basis === 'eyes'
                        ? ' · Eye-supported'
                        : '')
                  }
                  aria-pressed={activeView === 'moment' && atSample && sample === s}
                  title={seconds(s.ms, 2) + ' · ' + (s.reason ?? labels[s.state])}
                  onClick={() => focus(i)}
                  data-state={s.state}
                  data-basis={s.basis}
                >
                  {i + 1}
                </button>
              ))}
            </div>
          )}
          {aim ? (
            <p className="sl-caption sl-aim-legend">
              <span>Scripted target</span>
              {distance === null ? (
                'No model point on this frame'
              ) : (
                <>
                  <span>Model estimate</span>
                  {distance} px apart
                </>
              )}
            </p>
          ) : activeView === 'moment' && sample && atSample ? (
            <p className="sl-caption">
              <Focus />
              {scheduled !== undefined &&
                scheduled !== sample.ms &&
                'Nearest video frame for ' + seconds(scheduled, 2) + '. '}
              {sample.reason ?? readablePosition(sample)}
            </p>
          ) : everyFrame ? (
            <p className="sl-caption">
              <Focus />{' '}
              {activeView === 'moment'
                ? modelName(visit, 'local') + ' · Every frame at 12 fps'
                : 'Use the arrows or choose Moment to follow gaze at 12 fps.'}
            </p>
          ) : activeView === 'film' ? (
            <p className="sl-caption">
              <Video />
              Silent replay. Select a sample to inspect gaze.
            </p>
          ) : (
            <p className="sl-caption">
              <Focus />
              {gaze.length
                ? reference
                  ? 'Select a sample to compare with the scripted target when the times match.'
                  : moving
                    ? 'Select a sample to see its location on the matching frame.'
                    : 'Select a sample to inspect it. Heat shows overlap across the whole clip.'
                : 'Actions can still be reviewed when gaze is unavailable.'}
            </p>
          )}
        </div>
      )}
    </section>
  )
}
