import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  Check,
  Clapperboard,
  Cpu,
  Eye,
  FileVideo2,
  FolderOpen,
  Images,
  LockKeyhole,
  QrCode,
  ScanEye,
  Upload,
  Video,
  X,
} from 'lucide-react'
import { api, ApiError, explain, type Catalog, type Media } from '../api'
import { Notice, Spinner } from '../kit'
import { OpenAIButton } from '../OpenAISettings'
import { useAstraApproval } from '../useAstraApproval'
import { portable } from '../portable'
import { seconds } from '../utils'
import {
  base,
  densities,
  filmFrom,
  isExample,
  localModels,
  report,
  route,
  sampleReport,
  videoPath,
  type AstraMode,
  type Density,
  type LocalModel,
} from './data'
import { History } from './History'
import { ShelfSetup } from './ShelfSetup'
import { demos, demoFor, qrTag, tagged, type Shelf } from './shelf'

type Preview = Pick<Media, 'id' | 'duration_ms' | 'width' | 'height'> & {
  title: string
  local_model?: LocalModel
  local_every_frame?: boolean
  shelf?: Shelf | null
  qrDemo?: boolean
  scan?: boolean
}
function localReady(catalog: Catalog) {
  return catalog.detector && (catalog.gaze || !!catalog.page)
}
function Example() {
  return (
    <a className="sl-example" href={route('example')}>
      <img alt="" src={videoPath('example', 'frame.webp')} />
      <span className="sl-film-badge">
        <Clapperboard />
        3D example · 12 s
      </span>
      <span className="sl-example-caption">
        <strong>Two drinks, one visit</strong>
        <span>
          Explore the sample report <ArrowRight />
        </span>
      </span>
    </a>
  )
}
function Models({ catalog }: { catalog: Catalog }) {
  const local = localReady(catalog)
  return (
    <section className="sl-model-info">
      <div>
        <span className="sl-tile">
          <ScanEye size={21} />
        </span>
        <div>
          <h3>
            Astra{' '}
            {catalog.astra && (
              <span className="sl-ok">
                <Check />
                Connected
              </span>
            )}
          </h3>
          <p>Gaze, product handling, signs of friction and changes to the shelf.</p>
          {!catalog.astra && <OpenAIButton />}
        </div>
      </div>
      <div>
        <span className="sl-tile green">
          <Cpu size={21} />
        </span>
        <div>
          <h3>
            Local gaze{' '}
            {local && (
              <span className="sl-ok">
                <Check />
                Ready
              </span>
            )}
          </h3>
          <p>
            {catalog.page && catalog.gaze
              ? 'Choose Gaze-LLE or PaGE after selecting a video.'
              : `${catalog.page ? 'PaGE' : 'Gaze-LLE'} estimates attention on this device.`}
          </p>
          {(!local || catalog.page === false || !catalog.gaze) && <LocalSetup catalog={catalog} />}
        </div>
      </div>
    </section>
  )
}

function LocalSetup({ catalog }: { catalog: Catalog }) {
  return (
    <details className="sl-setup">
      <summary>
        {localReady(catalog) ? `Set up ${catalog.page ? 'Gaze-LLE' : 'PaGE'}` : 'Set up local gaze'}
      </summary>
      <p>Use the Sightline folder and your terminal. Restart the app after setup.</p>
      {(!catalog.gaze || !catalog.detector) && (
        <>
          {catalog.gaze_error && <p>{catalog.gaze_error}</p>}
          <pre>uv run --inexact --extra local scripts/setup_gaze.py --detector --self-test</pre>
        </>
      )}
      {catalog.page === false && (
        <pre>uv run --inexact --extra page -m sightline.gaze.page --install</pre>
      )}
    </details>
  )
}

function release(id: string) {
  void api('/api/uploads/' + id, 'DELETE').catch(() => {})
}

function Configure({
  preview,
  catalog,
  clear,
  started,
}: {
  preview: Preview
  catalog: Catalog
  clear: () => void
  started: () => void
}) {
  const [title, setTitle] = useState(preview.title)
  const [shelf, setShelf] = useState<Shelf | null | undefined>(
    preview.scan ? undefined : (preview.shelf ?? null),
  )
  const mapped = shelf !== null
  const prefix = mapped && !catalog.encounter_shelf ? qrTag : ''
  const savedTitle = prefix + title.trim()
  const ready = localReady(catalog)
  const [includeLocal, setIncludeLocal] = useState(ready)
  const local = ready && includeLocal
  const [preference, setPreference] = useState<LocalModel>(preview.local_model ?? 'gazelle')
  const model = catalog.page && (!catalog.gaze || preference === 'page') ? 'page' : 'gazelle'
  const [everyFrame, setEveryFrame] = useState(!!preview.local_every_frame)
  const frameCount = Math.round((preview.duration_ms * 12) / 1000)
  const fullLocal = local && catalog.local_every_frame && everyFrame
  const [astra, useAstra] = useState(catalog.astra)
  const supportsVideo = catalog.encounter_video === true
  const [selection, setSelection] = useState<AstraMode>('video')
  const mode = supportsVideo ? selection : 'stills'
  const [allFrames, setAllFrames] = useState(false)
  const [density, setDensity] = useState<Density>('standard')
  const supportsSampling = mode === 'video' && catalog.astra_every_frame === true
  const fullVideo = supportsSampling && allFrames
  const plan = supportsSampling ? catalog.astra_gaze : undefined
  const rate = plan?.rates[fullVideo ? 'every' : density]
  const checks = rate ? Math.max(12, Math.ceil((frameCount * rate) / 12)) : 12
  const requests = plan && checks > plan.single_limit ? 2 : 1
  const [busy, waiting] = useState(false)
  const [error, setError] = useState('')
  const { revision, checking, consent, reset } = useAstraApproval(astra && catalog.astra, setError)
  const request = useRef(crypto.randomUUID().replaceAll('-', ''))
  const leaving = useRef(false)
  useEffect(() => {
    useAstra(catalog.astra)
    reset()
    setAllFrames(false)
    setDensity('standard')
  }, [catalog.astra, supportsVideo, catalog.astra_every_frame, catalog.astra_gaze?.single_limit, reset])
  useEffect(
    () => () => {
      leaving.current = true
    },
    [],
  )
  const canStart =
    title.trim() &&
    savedTitle.length <= 80 &&
    shelf !== undefined &&
    (local || astra) &&
    (!astra || (catalog.astra && revision !== null)) &&
    !checking &&
    !busy
  async function start() {
    if (!canStart) return
    waiting(true)
    setError('')
    try {
      const response = await api<{ id: string }>(base, 'POST', {
        request_key: request.current,
        media_id: preview.id,
        title: savedTitle,
        ...(catalog.encounter_shelf && shelf ? { shelf } : {}),
        local,
        ...(local && model === 'page' ? { local_model: model } : {}),
        ...(fullLocal ? { local_every_frame: true } : {}),
        astra,
        consent: astra && revision !== null,
        revision: astra ? revision : null,
        ...(astra && supportsVideo ? { astra_mode: mode } : {}),
        ...(astra && fullVideo ? { astra_every_frame: true } : {}),
        ...(astra && plan ? { astra_requests: requests } : {}),
        ...(astra && plan && !fullVideo ? { astra_density: density } : {}),
        ...(astra && mode === 'video' && revision !== null ? { video_consent: true } : {}),
      })
      started()
      if (!leaving.current) window.location.hash = route(response.id)
    } catch (e) {
      setError(
        e instanceof ApiError
          ? explain(e)
          : 'The server did not confirm the start. Check History before trying again.',
      )
      reset()
      waiting(false)
    }
  }
  return (
    <>
      <div className="sl-line sl-title">
        <div>
          <h1>Review your video</h1>
          <p>Check the view and choose which models to run.</p>
        </div>
        <button className="btn" disabled={busy} onClick={clear}>
          <X /> Change video
        </button>
      </div>
      <div className="sl-preview-layout">
        <div>
          <div className="sl-preview">
            <video
              src={videoPath(preview.id)}
              poster={videoPath(preview.id, 'frame.webp')}
              muted
              controls
              playsInline
              preload="metadata"
              aria-label="Selected shopper video"
            />
          </div>
          <div className="sl-line sl-preview-meta">
            <span>
              <FileVideo2 />
              {seconds(preview.duration_ms, 2)} · {preview.width} × {preview.height}
            </span>
            <span>Silent copy · 12 fps</span>
          </div>
          <p className="sl-footnote">
            <LockKeyhole />
            Your local history keeps this silent copy and the results until you delete them. Only Astra
            sends footage to OpenAI, with your approval.
          </p>
          <section className="sl-card sl-qr">
            <label>
              <input
                type="checkbox"
                checked={mapped}
                disabled={busy}
                onChange={(e) => setShelf(e.target.checked ? (preview.shelf ?? undefined) : null)}
              />
              <QrCode size={17} /> Map the shelf with Auki QR <small>Optional</small>
            </label>
            {mapped && (
              <ShelfSetup
                frame={preview}
                initial={preview.shelf}
                demo={!!preview.qrDemo}
                supported={!!catalog.encounter_shelf}
                disabled={busy}
                onChange={setShelf}
              />
            )}
          </section>
          {astra && (
            <p className="sl-footnote">
              <Eye />
              When eyes are hard to see, Astra can infer attention from pose and scene layout. You can
              hide these estimates on the heatmap.
            </p>
          )}
        </div>
        <div className="sl-card sl-options">
          <label>
            Report name
            <input
              type="text"
              value={title}
              disabled={busy}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={80 - prefix.length}
            />
            {savedTitle.length > 80 && <small>Shorten the name to leave room for the QR prefix.</small>}
          </label>
          <fieldset disabled={busy || checking}>
            <legend>Analysis</legend>
            <div className="sl-provider" data-active={astra}>
              <div className="sl-local-choice">
                <label>
                  <input
                    type="checkbox"
                    checked={astra}
                    disabled={!catalog.astra}
                    onChange={(e) => {
                      useAstra(e.target.checked)
                      setAllFrames(false)
                      setDensity('standard')
                      reset()
                    }}
                  />
                  Astra
                </label>
                <small>OpenAI API</small>
              </div>
              {astra &&
                catalog.astra &&
                (supportsVideo ? (
                  <div className="sl-input-mode" role="group" aria-label="Astra input">
                    {(['video', 'stills'] as const).map((value) => (
                      <button
                        type="button"
                        key={value}
                        aria-pressed={mode === value}
                        onClick={() => {
                          if (mode === value) return
                          setSelection(value)
                          setAllFrames(false)
                          setDensity('standard')
                          reset()
                          setError('')
                        }}
                      >
                        {value === 'video' ? (
                          <>
                            <Video />
                            Native video
                          </>
                        ) : (
                          <>
                            <Images />
                            Selected stills
                          </>
                        )}
                      </button>
                    ))}
                  </div>
                ) : (
                  <p>To enable native video, restart Sightline with the latest version.</p>
                ))}
              {astra && catalog.astra && supportsSampling ? (
                <>
                  <div className="sl-input-mode" role="group" aria-label="Astra video sampling">
                    {([false, true] as const).map((all) => (
                      <button
                        key={String(all)}
                        type="button"
                        aria-pressed={fullVideo === all}
                        onClick={() => {
                          if (all === fullVideo) return
                          setAllFrames(all)
                          reset()
                          setError('')
                        }}
                      >
                        {all ? 'Every frame · 12 fps' : 'Adaptive'}
                      </button>
                    ))}
                  </div>
                  {plan && !fullVideo && (
                    <div className="sl-input-mode" role="group" aria-label="Astra gaze density">
                      {(Object.keys(densities) as Density[]).map((key) => (
                        <button
                          key={key}
                          type="button"
                          aria-pressed={density === key}
                          onClick={() => {
                            if (density === key) return
                            setDensity(key)
                            reset()
                            setError('')
                          }}
                        >
                          {densities[key]}
                        </button>
                      ))}
                    </div>
                  )}
                  <p aria-live="polite">
                    {fullVideo
                      ? `Requests all ${frameCount} frames · ${checks} gaze checks`
                      : plan
                        ? `${checks} gaze checks · About ${rate} per second, minimum 12`
                        : '12 gaze checks. Restart Sightline for more sampling options.'}
                  </p>
                </>
              ) : astra && mode === 'video' ? (
                <p>Adaptive sampling. Restart Sightline to enable the 12 fps option.</p>
              ) : (
                <p>Attention, product actions and shelf changes.</p>
              )}
              {!catalog.astra && <OpenAIButton />}
            </div>
            <div className="sl-provider" data-active={local}>
              <div className="sl-local-choice">
                <label>
                  <input
                    type="checkbox"
                    checked={local}
                    disabled={!ready}
                    onChange={(e) => setIncludeLocal(e.target.checked)}
                  />
                  Local gaze
                </label>
                {catalog.page !== undefined ? (
                  <div className="sl-input-mode" role="group" aria-label="Local gaze model">
                    {(['gazelle', 'page'] as const).map((value) => {
                      const enabled =
                        catalog.detector && (value === 'page' ? catalog.page : catalog.gaze)
                      return (
                        <button
                          key={value}
                          type="button"
                          aria-pressed={local && model === value}
                          disabled={!enabled}
                          title={enabled ? undefined : 'Set up this model on the Analyze page'}
                          onClick={() => {
                            setPreference(value)
                            setIncludeLocal(true)
                          }}
                        >
                          {localModels[value]}
                        </button>
                      )
                    })}
                  </div>
                ) : (
                  <small>Gaze-LLE</small>
                )}
              </div>
              {local && ready && catalog.local_every_frame ? (
                <>
                  <p>
                    {frameCount === 12
                      ? 'Both options check all 12 frames of this clip.'
                      : everyFrame
                        ? `All ${frameCount} frames at 12 fps. Takes longer.`
                        : '12 evenly spaced moments.'}
                    {model === 'page' && ' PaGE Small+ runs locally.'}
                  </p>
                  <div
                    className="sl-input-mode"
                    role="group"
                    aria-label={localModels[model] + ' sampling'}
                  >
                    <button
                      type="button"
                      aria-pressed={!everyFrame}
                      onClick={() => setEveryFrame(false)}
                    >
                      12 samples
                    </button>
                    <button type="button" aria-pressed={everyFrame} onClick={() => setEveryFrame(true)}>
                      Every frame
                    </button>
                  </div>
                </>
              ) : (
                <p>Estimate where the shopper looks, entirely on this device.</p>
              )}
              {!ready && <LocalSetup catalog={catalog} />}
            </div>
          </fieldset>
          {astra && catalog.astra && (
            <div className="sl-consent">
              {mode === 'video' ? (
                <p>
                  <b>{requests === 2 ? '2 paid requests' : '1 paid request'}</b> · Up to {requests * 8}{' '}
                  video reads.{' '}
                  {requests === 2 && 'Gaze checks split across two requests to fit the output limit. '}
                  Cost varies with usage. One silent MP4 upload may show faces. Sightline requests a
                  one-hour expiry and tries to delete it after analysis.
                </p>
              ) : (
                <p>
                  <b>Up to 3 paid requests</b> · Up to 60 stills, including repeats. Pictures may show
                  faces. Your video file and audio stay on this device.
                </p>
              )}
              <label className="check">
                <input
                  type="checkbox"
                  checked={checking || revision !== null}
                  disabled={checking || busy}
                  onChange={(e) => void consent(e.target.checked)}
                />
                {mode === 'video'
                  ? 'I have permission to send the full silent video to OpenAI and approve API usage.'
                  : 'I have permission to share these pictures with OpenAI and approve API usage.'}
              </label>
            </div>
          )}
          {error && (
            <Notice tone="error">
              {error}{' '}
              <a className="text-btn" href="#/history">
                History
              </a>
            </Notice>
          )}
          <button className="btn primary sl-start" disabled={!canStart} onClick={() => void start()}>
            {busy ? (
              <Spinner label="Starting…" />
            ) : (
              <>
                {astra && local
                  ? 'Run both models'
                  : astra
                    ? 'Analyze with Astra'
                    : local
                      ? 'Run ' + localModels[model]
                      : 'Choose a model'}
                <ArrowRight />
              </>
            )}
          </button>
        </div>
      </div>
    </>
  )
}

export function Analyze({ catalog, from }: { catalog: Catalog; from: string | null }) {
  const chooser = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(!!from)
  const [drag, over] = useState(false)
  const [error, setError] = useState('')
  const [preview, show] = useState<Preview>()
  const owned = useRef<string | undefined>(undefined)
  const alive = useRef(false)
  const preparing = useRef(false)
  function clear() {
    if (owned.current) release(owned.current)
    owned.current = undefined
    show(undefined)
    setError('')
    if (from) window.location.hash = '#/analyze'
  }
  async function prepare(file: File, title?: string, qrDemo = false) {
    if (preparing.current) return
    if (file.size > 80 * 1024 * 1024 || !file.size) {
      setBusy(false)
      setError(file.size ? 'Choose a video up to 80 MiB.' : 'This file is empty. Choose a video.')
      return
    }
    preparing.current = true
    setBusy(true)
    setError('')
    try {
      const body = new FormData()
      body.append('file', file, 'visit.mp4')
      const movie = await api<Media>('/api/uploads', 'POST', body)
      if (!alive.current) {
        release(movie.id)
        return
      }
      owned.current = movie.id
      const stamp = new Date().toLocaleString('en-GB', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
      show({ ...movie, title: title ?? 'Shopper visit · ' + stamp, qrDemo, scan: qrDemo })
    } catch (e) {
      if (alive.current) setError(explain(e))
    } finally {
      preparing.current = false
      if (alive.current) setBusy(false)
    }
  }
  async function openDemo(demo: (typeof demos)[number]) {
    setBusy(true)
    setError('')
    try {
      const response = await fetch('/qr/' + demo.file + '.mp4', {
        mode: 'same-origin',
        redirect: 'error',
      })
      if (!response.ok) throw Error('The QR clip is unavailable in this build.')
      const file = new File([await response.blob()], demo.file + '.mp4', { type: 'video/mp4' })
      if (alive.current) await prepare(file, demo.title, true)
    } catch (e) {
      if (alive.current) {
        setError(explain(e))
        setBusy(false)
      }
    }
  }
  useEffect(() => {
    alive.current = true
    if (from && !portable) {
      const init = async () => {
        if (isExample(from)) {
          const film = from === 'example' ? 'A' : filmFrom(from.slice(-1).toUpperCase())
          const saved = await sampleReport(film, 'video')
          const response = await fetch(videoPath(from), { mode: 'same-origin', redirect: 'error' })
          if (!response.ok) throw Error('The sample video is unavailable in this build.')
          const blob = await response.blob()
          if (alive.current)
            await prepare(new File([blob], 'example.mp4', { type: 'video/mp4' }), saved.title)
        } else {
          const r = await report(from)
          if (alive.current) {
            const scan = tagged(r)
            const title = scan ? r.title.slice(qrTag.length) : r.title
            show({
              id: r.media_id,
              title,
              scan,
              shelf: r.shelf,
              qrDemo: scan && !!demoFor(r),
              width: r.width,
              height: r.height,
              local_model: r.local_model,
              local_every_frame: r.local_every_frame,
              duration_ms: r.duration_ms,
            })
            setBusy(false)
          }
        }
      }
      void init().catch((e) => {
        if (alive.current) {
          setError(explain(e))
          setBusy(false)
        }
      })
    }
    return () => {
      alive.current = false
      if (owned.current) release(owned.current)
    }
  }, [from])
  if (portable)
    return (
      <section className="sl-home">
        <div className="sl-line sl-title">
          <div>
            <h1>Analyze your own video</h1>
            <p>This preview includes recorded reports and the experiments.</p>
          </div>
        </div>
        <div className="sl-hero">
          <div className="sl-card sl-install">
            <FolderOpen size={30} />
            <h2>Run the local app</h2>
            <p>
              Open <b>Start Sightline.cmd</b> in the Sightline folder. Choose a video to run Gaze-LLE or
              PaGE on this device or connect OpenAI for Astra. The installed app also saves your reports.
            </p>
            <a className="text-btn" href="#/experiments">
              Explore experiments <ArrowRight />
            </a>
          </div>
          <Example />
        </div>
      </section>
    )
  if (preview)
    return (
      <Configure
        preview={preview}
        catalog={catalog}
        clear={clear}
        started={() => {
          owned.current = undefined
        }}
      />
    )
  return (
    <div className="sl-home">
      <div className="sl-line sl-title">
        <div>
          <h1>Analyze a shopper video</h1>
          <p>See where attention lands and what happens next at the shelf.</p>
        </div>
      </div>
      <div className="sl-hero">
        <div className="sl-card sl-uploader">
          <div
            className="sl-drop"
            data-drag={drag}
            onDragOver={(e) => {
              e.preventDefault()
              over(true)
            }}
            onDragLeave={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget as Node | null)) over(false)
            }}
            onDrop={(e) => {
              e.preventDefault()
              over(false)
              if (busy) return
              if (e.dataTransfer.files.length !== 1) {
                setError('Choose one video at a time.')
                return
              }
              void prepare(e.dataTransfer.files[0])
            }}
          >
            {busy ? (
              <>
                <Spinner label="Preparing the video…" />
                <p>Creating a silent copy on this device.</p>
              </>
            ) : (
              <>
                <span className="sl-upload-icon">
                  <Upload size={26} />
                </span>
                <h2>{drag ? 'Drop to preview' : 'Drop a video here'}</h2>
                <p>MP4, MOV or WebM · 1–45 seconds · Up to 80 MiB</p>
                <input
                  ref={chooser}
                  type="file"
                  hidden
                  aria-label="Shopper video"
                  accept="video/mp4,video/quicktime,video/webm,.mov,.mp4,.webm"
                  onChange={(e) => {
                    const file = e.target.files?.[0]
                    e.target.value = ''
                    if (file) void prepare(file)
                  }}
                />
                <button className="btn primary" onClick={() => chooser.current?.click()}>
                  <FolderOpen />
                  Choose video
                </button>
              </>
            )}
          </div>
          <p className="sl-advice">
            <Eye />
            Use a fixed camera with one shopper. Keep the face, hands and shelf in view.
          </p>
        </div>
        <Example />
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <details className="sl-qr-examples">
        <summary>Try a synthetic video with Auki QR cards</summary>
        <div className="sl-qr-tools">
          {demos.map((demo) => (
            <button
              type="button"
              disabled={busy}
              key={demo.file}
              className="btn"
              onClick={() => void openDemo(demo)}
            >
              <Clapperboard size={16} />
              {demo.title}
            </button>
          ))}
        </div>
        <p>
          Choose a clip to preview the shelf map. You can run local gaze for free or approve Astra
          separately.
        </p>
      </details>
      <Models catalog={catalog} />
      <History recent />
    </div>
  )
}
