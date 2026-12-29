import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  Film,
  Images,
  Monitor,
  ScanLine,
  Trash2,
} from 'lucide-react'
import { explain } from './api'
import { Confirm, Notice, Spinner } from './kit'
import { downloadJson } from './portable'
import { exampleClip, LocalImage } from './clipMedia'
import { useDraftGuard } from './useDraftGuard'
import { ACTION_OFFSETS, previewClip, sampleActionFrames } from './actionSampler'
import {
  actionArchive,
  actionGuide,
  actionNotes,
  actions,
  frameSets,
  manualWindow,
  orderedCopies,
  parseActionReply,
  shelfSides,
  timedWindow,
  windowNames,
  windows,
  type ActionGuide,
  type ActionWindow,
  type GuideChoice,
  type ReadingMode,
  type ShelfSide,
} from './actionHandoff'
import './action-lab.css'

type Clip = { file: File; example: boolean; at: number }
const time = (seconds: number) => seconds.toFixed(3) + ' s'

export function ActionLab() {
  const [clip, setClip] = useState<Clip | null>(null)
  const [sample, setSample] = useState<ActionWindow | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const picker = useRef<HTMLInputElement>(null)
  const photos = useRef<HTMLInputElement>(null)
  const reading = useRef<AbortController | null>(null)
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => () => reading.current?.abort(), [])
  const reset = () => {
    reading.current?.abort()
    setSample(null)
    setClip(null)
    setBusy(false)
    setError('')
    title.current?.focus({ preventScroll: true })
  }
  const loadPictures = async (files: File[]) => {
    reset()
    const task = new AbortController()
    reading.current = task
    setBusy(true)
    try {
      const data = await manualWindow(files, task.signal)
      if (!task.signal.aborted) setSample(data)
    } catch (e) {
      if (!task.signal.aborted) setError(explain(e))
    } finally {
      if (!task.signal.aborted) setBusy(false)
    }
  }
  const loadExample = async () => {
    reset()
    const task = new AbortController()
    const { signal } = task
    reading.current = task
    setBusy(true)
    try {
      const file = await exampleClip('AB', signal)
      if (!signal.aborted) setClip({ file, at: 1.95, example: true })
    } catch (e) {
      if (!signal.aborted) setError(explain(e))
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }
  return (
    <section className="act-lab">
      <div className="act-row">
        <div>
          <h2 ref={title} tabIndex={-1}>
            Read a moment at the shelf
          </h2>
          <p>Prepare a private set of images, then bring back a reader’s answer.</p>
        </div>
        <span className="inline tiny">
          <Monitor />
          Local processing · No automatic upload
        </span>
      </div>
      {sample ? (
        <ReviewSet
          sample={sample}
          setSample={setSample}
          reset={reset}
          returnToClip={clip ? () => setSample(null) : undefined}
        />
      ) : clip ? (
        <VideoMoment
          clip={clip}
          reset={reset}
          ready={(next, at) => {
            setClip({ ...clip, at })
            setSample(next)
          }}
        />
      ) : (
        <div className="panel act-start">
          <div>
            <div className="act-symbol">
              <Film />
            </div>
            <h2>Choose a short recording</h2>
            <p>
              Use a fixed camera with one shopper and a visible shelf. Pause on a moment you want to
              understand. Sightline will take five pictures over about half a second.
            </p>
            <div className="act-start-buttons">
              <button className="btn primary" disabled={busy} onClick={() => picker.current?.click()}>
                <Film />
                Open video
              </button>
              <button className="btn" disabled={busy} onClick={() => photos.current?.click()}>
                <Images />
                Use five pictures
              </button>
              <button className="text-btn" disabled={busy} onClick={() => void loadExample()}>
                Use transfer example <ArrowRight />
              </button>
            </div>
            <input
              ref={picker}
              aria-label="Select local video"
              hidden
              type="file"
              accept="video/mp4,video/webm,.mp4,.webm"
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) {
                  reset()
                  setClip({ file, example: false, at: 0 })
                }
              }}
            />
            <input
              ref={photos}
              aria-label="Select five pictures"
              hidden
              type="file"
              accept="image/png,image/jpeg"
              multiple
              onChange={(e) => {
                const files = Array.from(e.target.files ?? [])
                e.target.value = ''
                if (files.length) void loadPictures(files)
              }}
            />
            <small>MP4 or WebM · Five same-size JPEGs or PNGs</small>
            {busy && (
              <div className="inline">
                <Spinner label="Preparing pictures…" />
                <button className="text-btn" onClick={reset}>
                  Cancel
                </button>
              </div>
            )}
            {error && <Notice tone="error">{error}</Notice>}
          </div>
          <div className="act-steps">
            <h3>What you can compare</h3>
            <p>
              <strong>1 still</strong> can show a hand at the shelf.
            </p>
            <p>
              <strong>2 endpoints</strong> can reveal the direction of travel.
            </p>
            <p>
              <strong>5 frames</strong> add evidence around the middle.
            </p>
            <hr />
            <p>
              Use only footage you have permission to process. This tool keeps your files and replies in
              this tab. You decide whether to download or share them.
            </p>
          </div>
        </div>
      )}
    </section>
  )
}

function VideoMoment({
  clip,
  reset,
  ready,
}: {
  clip: Clip
  reset: () => void
  ready: (sample: ActionWindow, at: number) => void
}) {
  const player = useRef<HTMLVideoElement>(null)
  const job = useRef<AbortController | null>(null)
  const [problem, setProblem] = useState('')
  const [pending, setPending] = useState(false)
  const [position, setPosition] = useState(0)
  const [duration, setDuration] = useState(0)
  const [seeking, setSeeking] = useState(false)
  const margin = ACTION_OFFSETS[4]
  const cancel = () => {
    job.current?.abort()
    setPending(false)
  }
  useEffect(() => {
    const video = player.current!
    let url = ''
    const start = new AbortController()
    const timer = setTimeout(() => {
      if (!video.readyState) {
        start.abort()
        setProblem('This preview did not load. Try a shorter recording or five pictures.')
      }
    }, 20000)
    void previewClip(clip.file, start.signal)
      .then((file) => {
        if (start.signal.aborted) return
        video.muted = true
        url = URL.createObjectURL(file)
        video.src = url
      })
      .catch((e) => {
        if (!start.signal.aborted) setProblem(explain(e))
      })
    return () => {
      clearTimeout(timer)
      start.abort()
      job.current?.abort()
      video.pause()
      video.removeAttribute('src')
      video.load()
      if (url) URL.revokeObjectURL(url)
    }
  }, [clip.file])
  const canRead = duration > 0 && position >= margin && position + margin < duration && !seeking
  const read = async () => {
    const video = player.current
    if (!video || !canRead || pending) return
    video.pause()
    const at = video.currentTime
    cancel()
    const task = new AbortController()
    job.current = task
    setPending(true)
    setProblem('')
    try {
      const set = await sampleActionFrames(clip.file, at, { signal: task.signal })
      const data = await timedWindow(set, task.signal, clip.example ? 'example' : 'video')
      if (!task.signal.aborted) ready(data, at)
    } catch (e) {
      if (!task.signal.aborted) setProblem(explain(e))
    } finally {
      if (!task.signal.aborted) setPending(false)
    }
  }
  return (
    <div className="panel act-video">
      <video
        ref={player}
        muted
        playsInline
        controls
        disableRemotePlayback
        preload="auto"
        aria-label="Local clip"
        onLoadedMetadata={(e) => {
          const el = e.currentTarget
          if (!Number.isFinite(el.duration) || el.duration <= 2 * margin) {
            setProblem('Choose a recording longer than 0.534 seconds or use five pictures.')
            return
          }
          setDuration(el.duration)
          el.currentTime = clip.at || el.duration / 2
        }}
        onError={(e) => {
          if (e.currentTarget.hasAttribute('src')) {
            cancel()
            setDuration(0)
            setProblem('The browser could not play this file. Try a local MP4, WebM or five pictures.')
          }
        }}
        onPlay={cancel}
        onSeeking={() => {
          cancel()
          setSeeking(true)
        }}
        onSeeked={(e) => {
          setSeeking(false)
          setPosition(e.currentTarget.currentTime)
        }}
        onTimeUpdate={(e) => setPosition(e.currentTarget.currentTime)}
      />
      <div className="act-video-side">
        <div className="act-row">
          <h3>Choose the middle frame</h3>
          <button className="text-btn" onClick={reset}>
            Change file
          </button>
        </div>
        <p>
          Play or scrub the clip. The frame set will include about 0.267 seconds on either side of your
          selection.
        </p>
        {duration > 0 && (
          <>
            <div className="act-row">
              <span className="mono">
                {time(position)} of {time(duration)}
              </span>
              <div className="inline">
                {[-1, 1].map((d) => (
                  <button
                    key={d}
                    className="btn"
                    disabled={pending || seeking}
                    aria-label={d < 0 ? 'Back 0.1 seconds' : 'Forward 0.1 seconds'}
                    onClick={() => {
                      const el = player.current!
                      el.pause()
                      el.currentTime = Math.min(duration, Math.max(0, el.currentTime + 0.1 * d))
                    }}
                  >
                    {d < 0 ? <ChevronLeft /> : <ChevronRight />}
                  </button>
                ))}
              </div>
            </div>
            <button className="btn primary" disabled={!canRead || pending} onClick={() => void read()}>
              <ScanLine />
              Capture five frames
            </button>
            {!canRead && !seeking && <small>Choose a moment farther from the start or end.</small>}
            {pending && (
              <div className="act-row">
                <Spinner label="Checking decoder times…" />
                <button className="text-btn" onClick={cancel}>
                  Cancel
                </button>
              </div>
            )}
          </>
        )}
        {!duration && !problem && <Spinner label="Opening the clip…" />}
        {problem && <Notice tone="error">{problem}</Notice>}
        <small>
          Capturing pauses playback. Seeking again cancels an unfinished capture. No audio is included.
        </small>
      </div>
    </div>
  )
}

type Guides = Record<ReadingMode, ActionGuide>
type Readings = Partial<Record<ReadingMode, GuideChoice>>
type SetProps = {
  sample: ActionWindow
  setSample: (s: ActionWindow) => void
  reset: () => void
  returnToClip?: () => void
}
function ReviewSet({ sample, setSample, reset, returnToClip }: SetProps) {
  const [focus, select] = useState(2)
  const [mode, choose] = useState<ReadingMode>('forward')
  const [side, place] = useState<ShelfSide | ''>(sample.source === 'example' ? 'right' : '')
  const [guides, setGuides] = useState<Guides | null>(null)
  const [readings, setReadings] = useState<Readings>({})
  const [drafts, setDrafts] = useState<Partial<Record<ReadingMode, string>>>({})
  const [single, setSingle] = useState(false)
  const [discard, ask] = useState<null | (() => void)>(null)
  const [error, setError] = useState('')
  const [shared, setShared] = useState(false)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const download = useRef<AbortController | null>(null)
  useEffect(() => () => download.current?.abort(), [])
  const completed = Object.keys(readings).length
  const hasDraft = Object.values(drafts).some((value) => value.trim().length > 0)
  const dirty = completed > 0 || hasDraft
  const confirm = (fn: () => void) => (dirty ? ask(() => fn) : fn())
  useDraftGuard(dirty, (fn) => ask(() => fn))
  const manual = sample.source === 'pictures'
  const repeated = new Set(sample.frames.map((f) => f.digest)).size < 5
  const selected = sample.frames[focus]
  const included: readonly number[] = frameSets[mode]
  const current = guides?.[mode]
  const reading = readings[mode]
  const prepare = async () => {
    if (!side) return
    setBusy(true)
    setError('')
    try {
      const list = await Promise.all(
        windows.map(async (name) => [name, await actionGuide(sample, name, side)] as const),
      )
      setGuides(Object.fromEntries(list) as Guides)
    } catch (e) {
      setError(explain(e))
    } finally {
      setBusy(false)
    }
  }
  const resetGuides = () => {
    download.current?.abort()
    setBusy(false)
    setError('')
    setDrafts({})
    setShared(false)
    setReadings({})
    setGuides(null)
    setSaved(false)
  }
  const exportZip = async () => {
    if (!current || busy || !shared) return
    setBusy(true)
    setError('')
    const task = new AbortController()
    download.current = task
    try {
      const bytes = await actionArchive(current)
      if (task.signal.aborted) return
      const url = URL.createObjectURL(new Blob([new Uint8Array(bytes)], { type: 'application/zip' }))
      const a = document.createElement('a')
      a.href = url
      a.download = 'Sightline-' + current.mode + '-' + current.check + '.zip'
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 5000)
    } catch (e) {
      if (!task.signal.aborted) setError(explain(e))
    } finally {
      if (!task.signal.aborted) setBusy(false)
    }
  }
  const accept = () => {
    if (!current || reading) return
    setError('')
    try {
      const reply = parseActionReply(drafts[mode] ?? '', current)
      setReadings({ ...readings, [mode]: reply })
      setDrafts({ ...drafts, [mode]: '' })
      setSaved(false)
    } catch (e) {
      setError(explain(e))
    }
  }
  const remove = () => {
    const next = { ...readings }
    delete next[mode]
    setReadings(next)
    setSaved(false)
  }
  const save = () => {
    downloadJson(
      {
        schema: 'sightline-visible-action/1',
        origin: 'unverified import',
        source: sample.source,
        side,
        width: sample.width,
        height: sample.height,
        times_seconds: manual
          ? null
          : sample.frames.map(({ actual, requested }) => ({ actual, requested })),
        readings: windows.flatMap((id) =>
          readings[id]
            ? [{ mode: id, positions: frameSets[id].map((i) => i + 1), ...readings[id] }]
            : [],
        ),
      },
      'Sightline-visible-action.json',
    )
    setSaved(true)
  }
  const release = () => {
    download.current?.abort()
    reset()
  }
  return (
    <>
      <div className="act-main">
        <section className="panel lab-frames">
          <div className="act-row">
            <h3>
              Frame {focus + 1} of 5 {focus === 2 ? '· Middle' : ''}
            </h3>
            <span className="mono">
              {selected.actual === null ? 'Time unverified' : time(selected.actual)} · {sample.width} ×{' '}
              {sample.height}
            </span>
          </div>
          <div className="lab-current">
            <LocalImage png={selected.png} alt={'Selected frame ' + (focus + 1) + ' of five'} />
          </div>
          <div className="lab-strip" role="group" aria-label="Inspect one frame">
            {sample.frames.map((f, i) => (
              <button
                key={i}
                aria-label={'Inspect frame ' + (i + 1)}
                aria-pressed={focus === i}
                data-dim={!!guides && !included.includes(i)}
                onClick={() => select(i)}
              >
                <LocalImage png={f.png} />
                <span>{f.actual === null ? i + 1 : time(f.actual)}</span>
              </button>
            ))}
          </div>

          {manual && !guides && (
            <div className="act-row lab-reorder">
              <span className="tiny">Move the selected picture</span>
              <div className="inline">
                {([-1, 1] as const).map((d) => (
                  <button
                    key={d}
                    className="btn"
                    disabled={busy || focus + d < 0 || focus + d > 4}
                    onClick={() => {
                      setSample(orderedCopies(sample, focus, d))
                      select(focus + d)
                    }}
                  >
                    {d < 0 ? (
                      <>
                        <ArrowLeft />
                        Earlier
                      </>
                    ) : (
                      <>
                        Later
                        <ArrowRight />
                      </>
                    )}
                  </button>
                ))}
              </div>
            </div>
          )}
          {!manual && (
            <details className="lab-clock">
              <summary>Requested and decoded times</summary>
              {sample.frames.map((f, i) => (
                <div className="act-row mono" key={i}>
                  <span>Frame {i + 1}</span>
                  <span>
                    {time(f.requested!)} → {time(f.actual!)}
                  </span>
                </div>
              ))}
              <p>
                Some decoders return a nearby frame. The sampler checks order, time offsets and repeated
                pixels. Variable frame rates can change the spacing.
              </p>
            </details>
          )}
          <div className="act-row lab-exit">
            {returnToClip ? (
              <button className="text-btn" disabled={busy} onClick={() => confirm(returnToClip)}>
                <ArrowLeft />
                Pick another moment
              </button>
            ) : (
              <small>Picture order is set manually.</small>
            )}
            <button className="text-btn" onClick={() => confirm(release)}>
              <Trash2 />
              Clear files
            </button>
          </div>
        </section>
        <section className="panel lab-packet">
          {!guides ? (
            <>
              <h2>Check your sequence</h2>
              <p>
                {manual
                  ? 'Place five pictures from the same camera in time order, earliest first. The middle picture defines the moment.'
                  : 'Make sure one shopper and the shelf are visible and the same camera covers the whole window.'}
              </p>
              {repeated && (
                <Notice tone="warn">
                  Two or more pictures are identical. They may show a hold or a duplicate. Check the
                  order before use. Some actions may be impossible to distinguish.
                </Notice>
              )}
              <label>
                Shelf position in the image
                <select
                  value={side}
                  disabled={busy}
                  onChange={(e) => place(e.target.value as ShelfSide)}
                >
                  <option value="" disabled>
                    Choose the shelf position
                  </option>
                  {shelfSides.map((s) => (
                    <option key={s} value={s}>
                      {s[0].toUpperCase() + s.slice(1)}
                    </option>
                  ))}
                </select>
              </label>
              <p>
                Check the shelf position relative to the shopper. Our research used an overhead view with
                the shelf at the top. Other angles are exploratory.
              </p>
              <button className="btn primary" onClick={() => void prepare()} disabled={busy || !side}>
                Confirm order and position <ArrowRight />
              </button>
            </>
          ) : (
            current && (
              <>
                <div className="act-row">
                  <h2>Review the action</h2>
                  <button className="text-btn" disabled={busy} onClick={() => confirm(resetGuides)}>
                    Edit setup
                  </button>
                </div>
                <div className="act-segments" role="group" aria-label="Number of images to review">
                  {windows.map((id) => (
                    <button
                      key={id}
                      disabled={busy}
                      aria-pressed={mode === id}
                      onClick={() => {
                        choose(id)
                        setError('')
                        select(id === 'ends' ? 0 : 2)
                      }}
                    >
                      {windowNames[id]}
                    </button>
                  ))}
                </div>
                <p>
                  Includes{' '}
                  {mode === 'still' ? 'frame 3' : mode === 'ends' ? 'frames 1 and 5' : 'all five frames'}{' '}
                  · Shelf on the {side}.{' '}
                  {mode === 'ends' ? 'The reader must infer the middle from the endpoints.' : ''}
                </p>
                <details>
                  <summary>
                    View prompt · <span className="mono">{current.check}</span>
                  </summary>
                  <pre>{current.prompt}</pre>
                </details>
                <label className="check">
                  <input
                    type="checkbox"
                    disabled={busy}
                    checked={shared}
                    onChange={(e) => setShared(e.target.checked)}
                  />
                  I have permission to export these images. People may be recognizable.
                </label>
                <button
                  className="btn primary"
                  disabled={!shared || busy}
                  onClick={() => void exportZip()}
                >
                  <Download />
                  Download review ZIP
                </button>
                <small>
                  Extract the ZIP. Give an approved reader such as Astra the numbered images in order and
                  the instructions in read.txt. Use a fresh chat for each comparison.
                </small>
                {!reading ? (
                  <>
                    <label>
                      Reader reply
                      <textarea
                        rows={3}
                        value={drafts[mode] ?? ''}
                        placeholder="Paste the full JSON reply here"
                        onChange={(e) => {
                          setError('')
                          setDrafts({ ...drafts, [mode]: e.target.value })
                        }}
                      />
                    </label>
                    <button className="btn" disabled={!drafts[mode]?.trim() || busy} onClick={accept}>
                      Check and import reply
                    </button>
                  </>
                ) : (
                  <div className="lab-result">
                    <div className="act-row">
                      <strong>{actions[reading.choice]}</strong>
                      <button
                        className="text-btn"
                        onClick={() => {
                          setSingle(true)
                          ask(() => remove)
                        }}
                      >
                        Remove reply
                      </button>
                    </div>
                    <p>{actionNotes[reading.choice]}</p>
                  </div>
                )}
              </>
            )
          )}
          {error && <Notice tone="error">{error}</Notice>}
        </section>
      </div>

      {guides && (
        <section className="panel lab-record">
          <div className="act-row">
            <h2>Same moment · {completed} of 3 replies</h2>
            <button disabled={!completed} className="btn" onClick={save}>
              <Download />
              Save results JSON
            </button>
          </div>
          <div className="lab-reads">
            {windows.map((id) => (
              <button
                key={id}
                aria-pressed={mode === id}
                disabled={busy}
                onClick={() => {
                  choose(id)
                  setError('')
                  select(id === 'ends' ? 0 : 2)
                }}
              >
                <span>{windowNames[id]}</span>
                <b>
                  {readings[id] ? (
                    <>
                      <Check />
                      {actions[readings[id].choice]}
                    </>
                  ) : (
                    'No reply'
                  )}
                </b>
              </button>
            ))}
          </div>
          <p>
            Imported answers are unverified. The check links a reply to the selected images and prompt.
            It cannot verify who answered or whether the action is correct. Saved results omit pictures,
            audio and original filenames.
          </p>
        </section>
      )}
      {discard && (
        <Confirm
          title={
            single
              ? 'Remove this reply?'
              : saved && !hasDraft
                ? 'Discard local replies?'
                : 'Discard unsaved replies?'
          }
          explain={
            single
              ? 'This removes the selected reply from the tab. Files already downloaded remain on your device.'
              : hasDraft
                ? 'Unfinished text is missing from the results file. Discarding will remove it and the replies from this tab.'
                : saved
                  ? 'Check that the results file was saved. Discarding removes the local replies from this tab.'
                  : 'Replies you remove cannot be recovered in this tab. Files you already downloaded remain on your device.'
          }
          action="Discard"
          onClose={() => {
            setSingle(false)
            ask(null)
          }}
          onAccept={async () => {
            setSingle(false)
            ask(null)
            discard()
          }}
        />
      )}
    </>
  )
}
