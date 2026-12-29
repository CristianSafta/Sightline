import { useEffect, useRef, useState } from 'react'
import {
  Aperture,
  ArrowUpRight,
  Eye,
  Focus,
  Hand,
  PackageOpen,
  Pause,
  Play,
  RotateCcw,
  StepBack,
  StepForward,
  ZoomIn,
} from 'lucide-react'
import { Dialog, Notice, Spinner } from './kit'
import { checked } from './verifiedMedia'
import { LocalImage } from './clipMedia'
import {
  cueNames,
  findPictures,
  frameNote,
  fps,
  last,
  movieFor,
  sampleFrames,
  type Episode,
  type Picture,
  type Product,
} from './customer'

function Guide({ picture, clip, step }: { picture: Picture; clip: Episode; step: number }) {
  const gaze = step === 0
  const point = gaze
    ? picture.point
    : picture.hand.slice(0, 2).map((v, i) => (v + picture.hand[i + 2]) / 2)
  const target = gaze ? clip.start : clip.reference[1]
  if (target === 'N') return null
  const [x, y, x2, y2] = picture.boxes[target as Product]
  const c = '#caffcf'
  return (
    <svg className="sh-guide" viewBox="0 0 1280 720" aria-hidden="true">
      <g stroke={c} strokeWidth="4" fill="none">
        {gaze && (
          <>
            <path d={'M' + picture.eye.join(' ') + ' L' + point.join(' ')} strokeDasharray="10 8" />
            <circle
              cx={picture.eye[0]}
              cy={picture.eye[1]}
              r="8"
              fill={c}
              strokeWidth="1.5"
              stroke="#163625"
            />
          </>
        )}
        <rect
          x={x - 11}
          y={y - 10}
          width={x2 - x + 22}
          height={y2 - y + 20}
          rx="13"
          fill={c}
          fillOpacity=".09"
        />
        {gaze ? (
          <circle cx={point[0]} cy={point[1]} r="9" fill={c} strokeWidth="2" stroke="#163625" />
        ) : step !== 4 ? (
          <rect
            x={picture.hand[0] - 6}
            y={picture.hand[1] - 6}
            width={picture.hand[2] - picture.hand[0] + 12}
            height={picture.hand[3] - picture.hand[1] + 12}
            rx="14"
            strokeDasharray="8 8"
            stroke="#fff"
            strokeWidth="3"
          />
        ) : null}
      </g>
    </svg>
  )
}

export function Original({
  picture,
  alt,
  ready,
}: {
  picture: Picture
  alt: string
  ready?: () => void
}) {
  const [state, set] = useState<{ src: string; data?: Blob; error?: string }>()
  const [retry, tryAgain] = useState(0)
  const value = state?.src === picture.file ? state : undefined
  useEffect(() => {
    const control = new AbortController()
    checked(picture, control.signal)
      .then((data) => {
        if (!control.signal.aborted) set({ src: picture.file, data })
      })
      .catch(() => {
        if (!control.signal.aborted) set({ src: picture.file, error: 'Unable to verify this picture.' })
      })
    return () => control.abort()
  }, [picture, retry])
  if (value?.error)
    return (
      <div className="sh-load" role="alert">
        {value.error}
        <button
          className="btn small-btn"
          onClick={() => {
            set(undefined)
            tryAgain((n) => n + 1)
          }}
        >
          Retry
        </button>
      </div>
    )
  return value?.data ? (
    <LocalImage
      key={picture.file}
      png={value.data}
      alt={alt}
      onReady={ready}
      onFailure={() => set({ src: picture.file, error: 'The picture could not be displayed.' })}
    />
  ) : (
    <div className="sh-load">
      <Spinner label="Checking image…" />
    </div>
  )
}

function Mark({ number }: { number: number }) {
  const Icon = [Eye, Hand, Focus, PackageOpen, RotateCcw][number]
  return <Icon aria-hidden="true" />
}

const timeText = (i: number) => (i / fps).toFixed(2) + ' s'
type Props = { clip: Episode; initial?: number; plain?: boolean }

export function CustomerPlayer({ clip, initial = 0, plain = false }: Props) {
  const [step, see] = useState(initial)
  const [at, move] = useState(sampleFrames[initial])
  const [ready, setReady] = useState('')
  const [guide, toggle] = useState(!plain)
  const [zoom, enlarge] = useState(false)
  const [error, report] = useState('')
  const [loading, load] = useState(false)
  const [playing, play] = useState(false)
  const [slow, slowDown] = useState(false)
  const video = useRef<HTMLVideoElement>(null)
  const current = useRef<{ frame: number; playing: boolean }>({ frame: 0, playing: false })
  const inFlight = useRef<AbortController | null>(null)
  const frames = findPictures(clip)
  const still = frames[step]
  const active = step !== -1
  const visible = active && still.file === ready
  const description = frameNote(clip, at)
  const labels = cueNames(clip)
  const finished = at === last
  const showGuide = active && !(step !== 0 && clip.ending === 'idle')
  useEffect(() => {
    const v = video.current!
    const stop = () => {
      if (document.hidden) v.pause()
    }
    document.addEventListener('visibilitychange', stop)
    let frame = 0
    if (v.requestVideoFrameCallback) {
      const inspect: VideoFrameRequestCallback = (_, info) => {
        if (!v.paused) move(Math.min(last, Math.round(info.mediaTime * fps)))
        frame = v.requestVideoFrameCallback(inspect)
      }
      frame = v.requestVideoFrameCallback(inspect)
    }
    return () => {
      document.removeEventListener('visibilitychange', stop)
      if (frame) v.cancelVideoFrameCallback(frame)
      inFlight.current?.abort()
      const url = v.getAttribute('src')
      v.pause()
      v.removeAttribute('src')
      v.load()
      if (url) URL.revokeObjectURL(url)
    }
  }, [])

  function cue(index: number) {
    inFlight.current?.abort()
    inFlight.current = null
    load(false)
    current.current.playing = false
    video.current!.pause()
    see(index)
    move(sampleFrames[index])
    report('')
  }
  function failure() {
    if (!video.current?.getAttribute('src')) return
    cue(0)
    report('Video playback failed. The five original pictures are still available.')
  }
  function seek() {
    const v = video.current!
    const { frame, playing: wanted } = current.current
    load(false)
    see(-1)
    move(frame)
    v.currentTime = (frame + 0.01) / fps
    v.playbackRate = slow ? 0.5 : 1
    if (wanted)
      void v.play().catch((e) => {
        if (e.name !== 'AbortError' && video.current === v) {
          play(false)
          report('Press Play again or use the five original pictures.')
        }
      })
  }
  async function show(frame: number, run = false) {
    const v = video.current!
    report('')
    current.current = { frame, playing: run }
    if (!run) v.pause()
    if (v.readyState >= 1) {
      seek()
      return
    }
    if (inFlight.current) return
    const c = new AbortController()
    inFlight.current = c
    load(true)
    try {
      const movie = await movieFor(clip, c.signal)
      if (c.signal.aborted) return
      const previous = v.getAttribute('src')
      if (previous) URL.revokeObjectURL(previous)
      v.src = URL.createObjectURL(movie)
    } catch {
      if (!c.signal.aborted) {
        inFlight.current = null
        load(false)
        report('Could not verify this video. Retry or use the original pictures.')
      }
    }
  }
  function run() {
    if (playing) {
      video.current!.pause()
      return
    }
    if (loading) {
      cue(step < 0 ? 0 : step)
      return
    }
    void show(finished || (active && step === 0) ? 0 : at, true)
  }
  const action = playing ? 'Pause' : loading ? 'Cancel loading' : finished ? 'Replay' : 'Play'
  const m = sampleFrames.findLastIndex((n) => n <= at)
  return (
    <article className="sh-sheet sh-player" aria-label="Shopper playback">
      <div className="sh-stage">
        <video
          ref={video}
          muted
          playsInline
          preload="metadata"
          className={active ? 'sh-invisible' : ''}
          aria-label="Seven-second silent animated visit"
          onPlay={() => play(true)}
          onPause={() => play(false)}
          onError={failure}
          onLoadedMetadata={() => {
            const control = inFlight.current
            if (!control || control.signal.aborted) return
            inFlight.current = null
            seek()
          }}
          onTimeUpdate={(e) => {
            const v = e.currentTarget
            if (!v.requestVideoFrameCallback && !v.paused)
              move(Math.min(last, Math.floor(v.currentTime * fps)))
          }}
          onEnded={() => {
            play(false)
            move(last)
          }}
        />
        {active && <Original picture={still} alt={description} ready={() => setReady(still.file)} />}
        {visible && guide && showGuide && <Guide picture={still} clip={clip} step={step} />}
        <span className="sh-origin">
          <span />
          Scripted visit <i /> 7 s
        </span>
        {loading ? (
          <div className="sh-load">
            <Spinner label="Checking clip…" />
          </div>
        ) : null}
        {active && (
          <div className="sh-photo-tools">
            {showGuide && (
              <button
                title="The guide uses the animation geometry"
                aria-pressed={guide}
                onClick={() => toggle((v) => !v)}
              >
                <Focus />
                {guide ? 'Hide guide' : 'Show guide'}
              </button>
            )}
            <button aria-label="View original picture" onClick={() => enlarge(true)}>
              <ZoomIn />
            </button>
          </div>
        )}
        <button
          className="sh-cinema"
          disabled={(active && !visible) || loading}
          aria-label={action + ' visit'}
          onClick={run}
        >
          {!playing && !loading && (
            <span>
              {finished ? <RotateCcw /> : <Play fill="currentColor" />}
              {finished ? 'Replay' : at === sampleFrames[0] ? 'Play visit' : 'Play from here'}
            </span>
          )}
        </button>
      </div>
      <div className="sh-transport">
        <button className="icon" onClick={run} aria-label={action + ' clip'}>
          {playing || loading ? (
            <Pause fill="currentColor" />
          ) : finished ? (
            <RotateCcw />
          ) : (
            <Play fill="currentColor" />
          )}
        </button>
        <button
          className="icon sh-stepper"
          onClick={() => void show(at - 1)}
          disabled={at === 0}
          aria-label="Previous frame"
        >
          <StepBack />
        </button>
        <div className="sh-seek">
          <i style={{ width: (at / last) * 100 + '%' }} />
          {sampleFrames.map((n) => (
            <b key={n} style={{ left: (n / last) * 100 + '%' }} />
          ))}
          <input
            type="range"
            aria-label="Visit frame"
            value={at}
            aria-valuetext={timeText(at) + ' of 7 seconds'}
            min={0}
            max={last}
            step={1}
            onChange={(e) => void show(Number(e.target.value))}
          />
        </div>
        <button
          className="icon sh-stepper"
          onClick={() => void show(at + 1)}
          disabled={finished}
          aria-label="Next frame"
        >
          <StepForward />
        </button>
        <span className="mono">{timeText(at)}</span>
        <button
          className="sh-speed"
          aria-label="Half speed"
          aria-pressed={slow}
          onClick={() => {
            video.current!.playbackRate = slow ? 1 : 0.5
            slowDown((s) => !s)
          }}
        >
          {slow ? '½×' : '1×'}
        </button>
      </div>
      {error && (
        <div className="sh-video-error" role="alert">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      <div className="sh-cues" aria-label="Five original pictures">
        {sampleFrames.map((n, i) => (
          <button
            key={i}
            aria-label={'Picture ' + (i + 1) + ' · ' + labels[i] + ', ' + timeText(n)}
            aria-pressed={step === i}
            className={!active && i === Math.max(0, m) ? 'sh-near' : ''}
            onClick={() => cue(i)}
          >
            <span>
              <Mark number={i} />
              {labels[i]}
            </span>
            <small>{timeText(n)}</small>
          </button>
        ))}
      </div>
      <p className="sh-caption">
        {active ? <Aperture /> : <ArrowUpRight />} <span>{description}</span>
      </p>
      {zoom && active && (
        <Dialog
          title={'Original picture ' + (step + 1) + ' · ' + timeText(at)}
          wide
          className="sh-zoom"
          close={() => enlarge(false)}
        >
          <div className="sh-stage">
            <Original picture={still} alt={description} />
          </div>
          <p className="sh-caption">
            The reader saw this picture without any guides. The video is a compressed replay.
          </p>
        </Dialog>
      )}
    </article>
  )
}
