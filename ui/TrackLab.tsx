import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  BoxSelect,
  Film,
  Move,
  RotateCcw,
  ScanLine,
  Trash2,
} from 'lucide-react'
import { asset } from './portable'
import { explain } from './api'
import { Notice, Spinner } from './kit'
import { exampleClip, LocalImage } from './clipMedia'
import {
  identicalPNG,
  inspectTrackVideo,
  trackVideo,
  TRACK_VIDEO_HINT,
  type TrackPreview,
  type TrackSession,
} from './trackVideo'
import {
  boxStyle,
  draw,
  fit,
  nudge,
  preset,
  fieldLabels,
  normalPatch,
  minDetail,
  type Box,
  type Pixel,
} from './trackView'
import { TrackWorkspace } from './TrackWorkspace'
import type { ClipExample } from './clipReplay'
import './track-lab.css'

type Input = { file: File; info: TrackPreview; example: ClipExample | null }
type Source = File | ClipExample
type Progress = { message: string; done?: number; total?: number }
type Adjust = {
  clip: Input
  detail: Box
  change: (next: Box) => void
  start: () => void
  clear: () => void
  busy: boolean
}

function Start({ open, busy }: { open: (input: Source) => void; busy: boolean }) {
  const picker = useRef<HTMLInputElement>(null)
  return (
    <section className="panel track-start">
      <div>
        <div className="act-symbol">
          <BoxSelect />
        </div>
        <h2>Which five pictures show the movement?</h2>
        <p>
          Mark a small printed detail. Sightline follows it in a short clip and picks five pictures.
          Compare them with five at regular intervals.
        </p>
        <div className="act-start-buttons">
          <button className="btn primary" disabled={busy} onClick={() => picker.current?.click()}>
            <Film />
            Open local video
          </button>
          <input
            type="file"
            hidden
            accept="video/mp4,video/webm,.mp4,.webm"
            aria-label="Select product video"
            ref={picker}
            onChange={(ev) => {
              const file = ev.currentTarget.files?.[0]
              ev.currentTarget.value = ''
              if (file) open(file)
            }}
          />
        </div>
        <p className="tiny">{TRACK_VIDEO_HINT}. Use a steady shot at 12 fps or higher.</p>
        <p className="tiny">
          Use footage you have permission to review. Keep faces, checkout screens and keypads out of
          view. Matching happens locally. You decide whether to export any pictures.
        </p>
      </div>
      <div className="track-examples">
        <img
          src={asset('/api/interactions/berry-000.webp')}
          alt="Red berry can in the upper of two shelf slots."
        />
        <div>
          <h3>Try a rendered scene</h3>
          <p>The red can is marked. Keep the default box to compare with recorded Astra replies.</p>
          <button className="btn" disabled={busy} onClick={() => open('AB')}>
            Move A → B <ArrowRight />
          </button>
          <button className="btn" disabled={busy} onClick={() => open('AA')}>
            Out and back <RotateCcw />
          </button>
          <button className="btn" disabled={busy} onClick={() => open('cycle')}>
            Three reaches <Film />
          </button>
        </div>
      </div>
      <div className="track-foot">
        <a className="text-btn" href="#/actions?study=path">
          When five pictures miss a return <ArrowUpRight />
        </a>
        <a className="text-btn" href="#/actions?study=recover">
          What if the tracker loses the can? <ArrowUpRight />
        </a>
      </div>
    </section>
  )
}

function BoxField({
  label,
  value,
  low,
  high,
  apply,
}: {
  label: string
  value: number
  low: number
  high: number
  apply: (n: number) => void
}) {
  const [draft, set] = useState<string | null>(null)
  return (
    <label>
      {label}
      <input
        type="number"
        inputMode="numeric"
        min={low}
        max={high}
        value={draft ?? value}
        onChange={(ev) => {
          const raw = ev.currentTarget.value
          set(raw)
          const n = Number(raw)
          if (raw !== '' && Number.isInteger(n) && n >= low && n <= high) apply(n)
        }}
        onKeyDown={(ev) => {
          if (ev.key === 'Enter') ev.currentTarget.blur()
        }}
        onBlur={(ev) => {
          const n = ev.currentTarget.valueAsNumber
          set(null)
          if (Number.isFinite(n)) apply(Math.max(low, Math.min(high, Math.round(n))))
        }}
      />
    </label>
  )
}

function Detail({ clip, detail, change, start, clear, busy }: Adjust) {
  const { info, example } = clip
  const { width, height, png, durationSeconds } = info
  const drag = useRef<{ id: number; from: Pixel; before: Box } | null>(null)
  const fieldMax = {
    x: width - detail.w,
    y: height - detail.h,
    w: width - detail.x,
    h: height - detail.y,
  }
  const pixel = (e: PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    return {
      x: Math.min(width, Math.max(0, ((e.clientX - rect.left) * width) / rect.width)),
      y: Math.min(height, Math.max(0, ((e.clientY - rect.top) * height) / rect.height)),
    }
  }
  function move(event: PointerEvent<HTMLDivElement>) {
    if (busy || !drag.current || drag.current.id !== event.pointerId) return
    change(draw(info, drag.current.before, drag.current.from, pixel(event)))
  }
  function key(event: KeyboardEvent<HTMLDivElement>) {
    if (busy || !event.key.startsWith('Arrow')) return
    event.preventDefault()
    change(nudge(info, detail, event.key, event.shiftKey))
  }
  return (
    <div className="act-main track-select">
      <figure className="panel act-stage">
        <header className="act-row">
          <h2>Choose a printed detail</h2>
          <span className="tiny">
            {width} × {height} · {durationSeconds.toFixed(2)} s
          </span>
        </header>
        <div className="track-bg">
          <div
            className="track-image track-draw"
            aria-label="Product selection"
            role="group"
            tabIndex={busy ? -1 : 0}
            aria-describedby="track-keys"
            style={{
              aspectRatio: width + '/' + height,
              maxWidth: Math.min(1400, Math.round((540 * width) / height)) + 'px',
            }}
            onKeyDown={key}
            onPointerDown={(e) => {
              if (busy || !e.isPrimary || e.button !== 0 || drag.current) return
              e.currentTarget.focus({ preventScroll: true })
              e.currentTarget.setPointerCapture(e.pointerId)
              drag.current = { id: e.pointerId, from: pixel(e), before: detail }
            }}
            onPointerMove={move}
            onPointerUp={(e) => {
              if (drag.current?.id === e.pointerId) {
                move(e)
                drag.current = null
              }
            }}
            onPointerCancel={(e) => {
              if (drag.current?.id === e.pointerId) {
                change(drag.current.before)
                drag.current = null
              }
            }}
            onLostPointerCapture={(e) => {
              if (drag.current?.id === e.pointerId) drag.current = null
            }}
          >
            <LocalImage png={info.sharp ?? png} alt="First picture from the clip" />
            <span className="track-box" style={boxStyle(info, detail)} />
          </div>
        </div>
        <figcaption id="track-keys">
          <Move />
          Drag a box, or tap to move it. Arrow keys move it by one pixel. Hold Shift to resize.
        </figcaption>
      </figure>
      <aside className="panel track-settings">
        <div className="track-tip">
          <div className="track-magnify">
            <div
              style={{
                aspectRatio: detail.w + '/' + detail.h,
                width: Math.min(100, (100 * detail.w) / detail.h) + '%',
              }}
            >
              <div
                style={{
                  width: (width * 100) / detail.w + '%',
                  height: (height * 100) / detail.h + '%',
                  left: (-detail.x * 100) / detail.w + '%',
                  top: (-detail.y * 100) / detail.h + '%',
                }}
              >
                <LocalImage png={info.sharp ?? png} alt="Enlargement of the selected detail" />
              </div>
            </div>
          </div>
          <div>
            <h2>Label to follow</h2>
            <p>
              Choose a distinctive mark that moves with the product. Avoid plain areas, hands and
              repeated logos.
            </p>
          </div>
        </div>
        <fieldset disabled={busy} className="track-fields">
          <legend>Box in analysis pixels · minimum 8 × 8</legend>
          {(Object.keys(fieldLabels) as (keyof Box)[]).map((k) => (
            <BoxField
              key={k}
              label={fieldLabels[k]}
              value={detail[k]}
              low={k === 'x' || k === 'y' ? 0 : minDetail}
              high={fieldMax[k]}
              apply={(n) => change(fit(info, { ...detail, [k]: n }))}
            />
          ))}
        </fieldset>
        <button className="btn primary" onClick={start} disabled={busy}>
          <ScanLine />
          Track this detail
        </button>
        <div className="act-row">
          <button className="text-btn" disabled={busy} onClick={() => change(preset(info, !!example))}>
            <RotateCcw />
            Reset box
          </button>
          <button className="text-btn" disabled={busy} onClick={clear}>
            <Trash2 />
            Clear video
          </button>
        </div>
      </aside>
    </div>
  )
}

export function TrackLab() {
  const [clip, setClip] = useState<Input | null>(null)
  const [detail, setDetail] = useState<Box | null>(null)
  const [session, setSession] = useState<TrackSession | null>(null)
  const [progress, update] = useState<Progress | null>(null)
  const [error, warn] = useState('')
  const run = useRef<AbortController | null>(null)
  const top = useRef<HTMLDivElement>(null)
  useEffect(() => () => run.current?.abort(), [])
  const phase = progress ? 'work' : session ? 'player' : clip ? 'select' : 'open'
  const previous = useRef(phase)
  useLayoutEffect(() => {
    if (phase === previous.current) return
    previous.current = phase
    const node = top.current
    if (!node) return
    node.focus({ preventScroll: true })
    const y = node.getBoundingClientRect().top
    if (y < 12 || y > window.innerHeight * 0.44) node.scrollIntoView({ block: 'start' })
  }, [phase])
  const stop = () => {
    run.current?.abort()
    update(null)
    warn('')
  }
  const clear = () => {
    stop()
    setClip(null)
    setSession(null)
    setDetail(null)
  }
  const start = async (message: string, work: (signal: AbortSignal) => Promise<void>) => {
    stop()
    const task = new AbortController()
    run.current = task
    update({ message })
    try {
      await work(task.signal)
    } catch (e) {
      if (!task.signal.aborted) warn(explain(e))
    } finally {
      if (!task.signal.aborted) update(null)
    }
  }
  const open = (input: Source) =>
    void start('Reading first picture', async (signal) => {
      const example = typeof input === 'string'
      const file = example ? await exampleClip(input, signal) : input
      const info = await inspectTrackVideo(file, signal, true)
      signal.throwIfAborted()
      setClip({ file, info, example: example ? input : null })
      setDetail(preset(info, example))
    })
  const measure = () =>
    void start('Checking video timing', async (signal) => {
      if (!clip || !detail) return
      const { info, file } = clip
      const data = await trackVideo(
        file,
        normalPatch(info, detail),
        signal,
        (done, total) => {
          if (!signal.aborted)
            update({
              message: done === total ? 'Checking selected pictures' : 'Following the label',
              done,
              total,
            })
        },
        true,
      )
      if (
        info.width !== data.width ||
        info.height !== data.height ||
        info.durationSeconds !== data.durationSeconds ||
        !(await identicalPNG(info.png, data.samples[0].png))
      )
        throw Error('The first picture changed. Reopen the clip before tracking.')
      signal.throwIfAborted()
      const status = data.samples[0].observation.status
      if (status !== 'observed')
        throw Error(
          status === 'ambiguous'
            ? 'Several details look alike in the first picture. Mark a more distinctive print.'
            : 'Too little contrast in that selection. Try a small area with lettering or edges.',
        )
      setSession(data)
    })
  return (
    <div className="act-lab track-root" ref={top} tabIndex={-1}>
      {progress && (
        <div className="panel track-progress" role="status">
          <Spinner label={progress.message} />
          {progress.total && (
            <>
              <progress value={progress.done} max={progress.total} />
              <span>
                {progress.done} / {progress.total}
              </span>
            </>
          )}
          <button className="btn small" onClick={stop}>
            Cancel analysis
          </button>
        </div>
      )}
      {error && (
        <Notice tone="error" bringIntoView>
          {error}
        </Notice>
      )}
      {session && detail ? (
        <TrackWorkspace
          example={clip?.example ?? null}
          session={session}
          detail={detail}
          reset={clear}
          reselect={() => {
            setSession(null)
          }}
        />
      ) : clip && detail ? (
        <Detail
          clip={clip}
          detail={detail}
          start={measure}
          busy={!!progress}
          clear={clear}
          change={(next) => {
            warn('')
            setDetail(next)
          }}
        />
      ) : (
        <Start open={open} busy={!!progress} />
      )}
    </div>
  )
}
