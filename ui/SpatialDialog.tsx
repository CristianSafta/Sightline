import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Box, Camera, ChevronDown, Download, FileJson, Maximize2, QrCode, ScanLine } from 'lucide-react'
import { Registration } from './Registration'
import { explain, mediaUrl, type Point, type Run, type Study } from './api'
import { makeShelfGlb, photoLabel, shelfFace, shelfPaint, shelfSummary, type ShelfSurface } from './glb'
import { photoShelfMap, type PhotoShelfSource } from './photoShelf'
import { prepareShot, type PhotoReport } from './photo'
import { Dialog, Notice, Spinner } from './kit'
import { asset, downloadJson, portable } from './portable'
import {
  demoCamera,
  demoLens,
  distance,
  offsetMarks,
  projected,
  throughLens,
  type Pose,
  type PoseInput,
  type Solver,
  type V3,
} from './pose'
import { ShelfOrbit } from './ShelfOrbit'
import { cameraJson, poseEngine, shelfMap, textureMatrix } from './spatial'
import { percent, project, seconds } from './utils'
import diagnostics from '../docs/pose-results.json'
import './spatial.css'

type Size = { width: number; height: number }
type Lens = Omit<PoseInput, 'pixels'>
type Props = { study: Study; run: Run; close: () => void }
export type ShelfFrame = Size & {
  src: string
  corners: Point[]
  // Only the bundled photos and clips have an independently measured camera.
  calibration?: 'reference' | 'qr'
}
type SpatialProps = {
  frame?: ShelfFrame
  startOnFrame?: boolean
  build: (width: number, height: number) => ShelfSurface
  showScaleTest?: boolean
  close: () => void
}
export type PhotoSpatialProps = {
  report: PhotoReport
  source: PhotoShelfSource
  frame?: ShelfFrame
  alternate?: { file: File; digest: string; corners: Point[] }
  showScaleTest?: boolean
  close: () => void
}
const noFrame = { width: 0, height: 0 }
type View = 'orbit' | 'image' | 'face'
const views = [
  ['orbit', 'Orbit', Box],
  ['image', 'Camera', Camera],
  ['face', 'Shelf', Maximize2],
] as const
const trials = [
  ['exact', 'Original'],
  ['marks', 'Corners ±5 px'],
  ['size', 'Size +5%'],
  ['lens', 'Lens +5%'],
] as const
type Trial = (typeof trials)[number][0] | 'qr'
const isSize = (n: number) => Number.isFinite(n) && n >= 0.1 && n <= 20
const value = (n: number, unit: string) => (n < 0.01 ? '< 0.01 ' + unit : n.toFixed(2) + ' ' + unit)
const settings: Record<keyof Lens, [string, number, string]> = {
  width: ['Width (m)', 0.1, '1.44'],
  height: ['Height (m)', 0.1, '0.76'],
  fx: ['Focal x (px)', 10, 'fx'],
  fy: ['Focal y (px)', 10, 'fy'],
  cx: ['Centre x (px)', 0, 'cx'],
  cy: ['Centre y (px)', 0, 'cy'],
}

function cameraTrial(base: PoseInput, trial: Trial): PoseInput {
  switch (trial) {
    case 'marks':
      return offsetMarks(base, 5)
    case 'size':
      return { ...base, width: base.width * 1.05, height: base.height * 1.05 }
    case 'lens':
      return { ...base, fx: base.fx * 1.05, fy: base.fy * 1.05 }
    default:
      return base
  }
}

function Overlay({ quad, map }: { quad: Point[]; map: ShelfSurface }) {
  const surface = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const container = surface.current!
    const canvas = shelfFace(map)
    container.replaceChildren(canvas)
    return () => container.replaceChildren()
  }, [map])
  useLayoutEffect(() => {
    const container = surface.current!
    const resize = () => {
      const { width, height } = container.parentElement!.getBoundingClientRect()
      if (width > 0 && height > 0)
        container.style.transform = 'matrix3d(' + textureMatrix(quad, width, height).join(',') + ')'
    }
    const observer = new ResizeObserver(resize)
    resize()
    observer.observe(container.parentElement!)
    return () => observer.disconnect()
  }, [quad])
  return <div className="sp-texture" ref={surface} aria-hidden="true" />
}

function CameraPreview({
  frame,
  pose,
  input,
  selected,
  pick,
  map,
}: {
  frame: ShelfFrame
  pose: Pose | null
  input: PoseInput
  selected: string
  pick: (id: string) => void
  map: ShelfSurface
}) {
  const [overlay, draw] = useState(true)
  const { rows, cols } = map
  const { width, height } = frame
  const points = (values: (Point | null)[]) =>
    values.every((x) => x != null) ? values.map((v) => v!.join(',')).join(' ') : ''
  // A planar label map only needs the four marks. Never present it as a solved camera.
  const direct =
    !pose && map.unit === 'photos' && !frame.calibration && isSize(map.width) && isSize(map.height)
  const quad = pose
    ? projected(pose, input).flatMap((p) => (p ? [[p[0] / width, p[1] / height] as Point] : []))
    : direct
      ? frame.corners
      : []
  const texture = overlay && quad.length === 4
  return (
    <div className="sp-image">
      <div
        style={{
          aspectRatio: width / height,
          width: `min(100%, ${(410 * width) / height}px, ${(86 * width) / height}dvh)`,
        }}
      >
        <img
          src={frame.src}
          alt={map.unit === 'photos' ? 'Survey photo and marked shelf' : 'First frame and marked shelf'}
        />
        {texture && <Overlay quad={quad} map={map} />}
        <svg viewBox={'0 0 ' + width + ' ' + height} aria-label="Corner checks in the source image">
          {(pose || direct) &&
            map.zones.map(({ id }) => {
              const i = id.charCodeAt(0) - 65,
                j = +id[1] - 1
              const corners: V3[] = [
                [j, i],
                [j + 1, i],
                [j + 1, i + 1],
                [j, i + 1],
              ].map(([x, y]) => [(x / cols) * input.width, (1 - y / rows) * input.height, 0])
              const active = id === selected
              return (
                <polygon
                  key={id}
                  fill={texture ? 'transparent' : active ? '#3ae7e878' : '#11255624'}
                  stroke={active ? '#fff' : texture ? 'transparent' : '#85e9ff'}
                  strokeWidth="1.6"
                  points={points(
                    corners.map((v): Point | null => {
                      if (pose) return throughLens(v, pose, input)
                      const [x, y] = project(frame.corners, v[0] / input.width, 1 - v[1] / input.height)
                      return [x * width, y * height]
                    }),
                  )}
                  vectorEffect="non-scaling-stroke"
                  onClick={() => pick(id)}
                />
              )
            })}
          <polygon
            fill="none"
            stroke="#fbb969"
            strokeDasharray="6 4"
            strokeWidth="1.6"
            vectorEffect="non-scaling-stroke"
            points={points(input.pixels)}
          />
          {input.pixels.map(([x, y], i) => (
            <circle
              key={i}
              cx={x}
              cy={y}
              r={width / 115}
              fill="#ffaf59"
              stroke="#0d2e4c"
              strokeWidth={width / 640}
            />
          ))}
          {pose &&
            projected(pose, input).map(
              (p, i) =>
                p && (
                  <circle
                    key={i}
                    cx={p[0]}
                    cy={p[1]}
                    r={width / 220}
                    fill="#76fbff"
                    stroke="#103e7b"
                    strokeWidth={width / 640}
                  />
                ),
            )}
        </svg>
      </div>
      <p>
        <span>Marked corners</span>
        {(pose || direct) && (
          <>
            {pose ? <span>Projection</span> : <b>From marks · No pose</b>}
            <button aria-pressed={overlay} onClick={() => draw(!overlay)}>
              {overlay ? 'Hide map' : 'Show map'}
            </button>
          </>
        )}
      </p>
    </div>
  )
}

function SizeComparison({ original, larger, big }: { original: Pose; larger: Pose; big: boolean }) {
  const error = (pose: Pose) => value(distance(pose.position, demoCamera) * 100, 'cm')
  return (
    <table
      className="sp-compare"
      aria-label="Measured and oversized shelf"
      data-current={big ? 'large' : 'measured'}
    >
      <thead>
        <tr>
          <th scope="col">Camera check</th>
          <th scope="col">Original</th>
          <th scope="col">Size +5%</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row">Reprojection RMS</th>
          <td>{value(original.rms, 'px')}</td>
          <td>{value(larger.rms, 'px')}</td>
        </tr>
        <tr>
          <th scope="row">Position error</th>
          <td>{error(original)}</td>
          <td>{error(larger)}</td>
        </tr>
      </tbody>
    </table>
  )
}

function PoseReadout({
  pose,
  known,
  trial,
  otherSize,
}: {
  pose: Pose
  known: boolean
  trial: Trial
  otherSize?: Pose | null
}) {
  const position = pose.position
  return (
    <div className="sp-position">
      <div className="section-top wrap">
        <h3>Camera position</h3>
        <span className="badge">{pose.variant}</span>
      </div>
      <dl>
        {['X · Right', 'Y · Up', 'Z · Aisle'].map((l, i) => (
          <div key={l}>
            <dt>{l}</dt>
            <dd>{position[i].toFixed(3)} m</dd>
          </div>
        ))}
      </dl>
      {otherSize ? (
        <SizeComparison
          original={trial === 'size' ? otherSize : pose}
          larger={trial === 'size' ? pose : otherSize}
          big={trial === 'size'}
        />
      ) : (
        <div className="sp-errors">
          <span>
            Reprojection RMS <b>{value(pose.rms, 'px')}</b>
          </span>
          {known && (
            <span>
              Position error <b>{value(distance(position, demoCamera) * 100, 'cm')}</b>
            </span>
          )}
        </div>
      )}
      {known ? (
        <p>
          {otherSize
            ? 'Both outlines fit, but the camera positions differ. Scan the cards to check scale. The counts stay fixed.'
            : trial === 'qr'
              ? 'Auki QR Lab located the four shelf corners in a separate setup image. These marks replace the exact coordinates for this check.'
              : trial === 'size'
                ? 'A larger shelf can still fit every corner. The camera appears farther away, so an aligned overlay alone cannot verify scale.'
                : trial === 'marks'
                  ? 'Each coordinate moved by exactly five pixels in a fixed direction. The diagram shows this one example.'
                  : trial === 'lens'
                    ? 'Increasing both focal lengths changes the estimated distance even though the four marks stay fixed.'
                    : 'The solver sees four corners, shelf size and lens settings. The original Blender camera provides an independent check.'}
        </p>
      ) : (
        <p>
          Check this estimate against measured camera distances. A close pixel fit cannot confirm scale
          or rule out a second possible pose.
        </p>
      )}
    </div>
  )
}

function FixedTest({ trial, choose }: { trial: Trial; choose: (t: Trial) => void }) {
  const result = diagnostics.uniform_mark_error.find((r) => r.px === 5)!
  return (
    <div className="sp-trials">
      <h3>Change one input</h3>
      <div role="group" aria-label="Calibration experiment">
        {trials.map(([id, title]) => (
          <button
            className="btn small-btn"
            key={id}
            aria-pressed={trial === id}
            onClick={() => choose(id)}
          >
            {title}
          </button>
        ))}
      </div>
      <button className="text-btn sp-markers" aria-pressed={trial === 'qr'} onClick={() => choose('qr')}>
        <QrCode />
        {trial === 'qr' ? 'Rescan QR cards' : 'Scan four QR cards'}
      </button>
      <details>
        <summary>What if the marks move at random?</summary>
        <p>
          Across {diagnostics.draws.toLocaleString('en-US')} simulated trials with independent errors up
          to five pixels per axis, median camera error was{' '}
          {(result.position_error_mm.median / 10).toFixed(1)} cm. The 95th percentile was{' '}
          {(result.position_error_mm.p95 / 10).toFixed(1)} cm.
        </p>
        <p>
          These results use one synthetic camera, a flat bay and a pinhole lens. Real lenses may also
          distort the image.
        </p>
        <button
          className="text-btn"
          onClick={() => downloadJson(diagnostics, 'sightline-pose-test.json')}
        >
          <Download />
          Download experiment
        </button>
      </details>
    </div>
  )
}

function readInputs(media: Size, values: Record<keyof Lens, string>) {
  const result = Object.fromEntries(
    Object.entries(values).map(([k, v]) => [k, v.trim() === '' ? NaN : Number(v)]),
  ) as Lens
  const sized = isSize(result.width) && isSize(result.height)
  const lens =
    sized &&
    [result.fx, result.fy].every((x) => x >= 10 && x <= 50000) &&
    result.cx >= 0 &&
    result.cx <= media.width &&
    result.cy >= 0 &&
    result.cy <= media.height
  return { sized, lens, result }
}

function MapInfo({
  map,
  selected,
  pick,
}: {
  map: ShelfSurface
  selected: string
  pick: (id: string) => void
}) {
  const { values, peak, total, unresolved } = shelfSummary(map)
  const amount = values[map.zones.findIndex((z) => z.id === selected)]
  const photos = map.unit === 'photos'
  const selectedValue = photos
    ? amount + ' of ' + photoLabel(total) + ' · ' + percent(amount / total, 1)
    : seconds(amount, amount % 100 ? 2 : 1) + ' · ' + percent(amount / total, 1) + ' of clip'
  return (
    <div className="sp-map-info">
      <div className="section-top wrap">
        <label className="sp-pick">
          <select
            aria-label="Inspect spatial zone"
            value={selected}
            onChange={(e) => pick(e.target.value)}
          >
            {map.zones.map((z) => (
              <option key={z.id} value={z.id}>
                {z.id}
                {z.name ? ' · ' + z.name : ''}
              </option>
            ))}
          </select>
          <ChevronDown />
        </label>
        <b>{unresolved ? 'Unresolved' : selectedValue}</b>
      </div>
      {unresolved ? (
        <p>
          All estimates are unknown. No zone received{' '}
          {photos ? 'a photo assignment' : 'a reliable time estimate'}.
        </p>
      ) : (
        <>
          {peak > 0 && (
            <div className="sp-scale">
              {photos ? '0 photos' : '0 s'}
              <i />
              {photos ? photoLabel(peak) : seconds(peak)} maximum
            </div>
          )}
          <p>
            {map.method} ·{' '}
            {photos ? (
              <>
                {photoLabel(map.photos)} · {map.off} outside · {map.unknown} unknown
              </>
            ) : (
              <>
                {seconds(map.duration_ms)} clip · {seconds(map.off_ms)} off shelf ·{' '}
                {seconds(map.unknown_ms)} unknown
              </>
            )}
          </p>
        </>
      )}
    </div>
  )
}

export function Spatial({ study, run, close }: Props) {
  const { width, height, demo } = study.media
  const known = study.reference_kind === 'scripted' && demo === 1 && width === 1280 && height === 720
  return (
    <ShelfDialog
      close={close}
      frame={{
        width,
        height,
        corners: study.layout.corners,
        src: mediaUrl(study.media_id, 'frame.webp'),
        calibration: known ? 'reference' : undefined,
      }}
      build={(w, h) => shelfMap(study, run, w, h)}
    />
  )
}

export function PhotoSpatial({
  report,
  source,
  frame,
  alternate,
  close,
  showScaleTest,
}: PhotoSpatialProps) {
  // A partial batch can finish with an unanalysed photo selected. In that case
  // use the first counted photo after verifying its pixels, or show counts only.
  const [loaded, load] = useState<ShelfFrame | null | undefined>()
  const backup = !frame && alternate ? alternate : undefined
  useEffect(() => {
    if (!backup) return
    let gone = false
    prepareShot(backup.file)
      .then((shot) => {
        if (gone) return
        load(
          shot.digest === backup.digest
            ? {
                width: shot.width,
                height: shot.height,
                corners: backup.corners,
                src: 'data:image/jpeg;base64,' + shot.image,
              }
            : null,
        )
      })
      .catch(() => {
        if (!gone) load(null)
      })
    return () => {
      gone = true
    }
  }, [backup])
  if (backup && loaded === undefined)
    return (
      <Dialog title="3D shelf" close={close}>
        <div className="dialog-body">
          <Spinner label="Checking the first counted photo…" />
        </div>
      </Dialog>
    )
  const actual = frame ?? loaded ?? undefined
  return (
    <ShelfDialog
      frame={actual}
      startOnFrame={!!actual && !actual.calibration}
      showScaleTest={showScaleTest}
      close={close}
      build={(w, h) => photoShelfMap(report, w, h, source)}
    />
  )
}

function FlatGrid({
  map,
  pick,
  selected,
}: {
  map: ShelfSurface
  pick: (id: string) => void
  selected: string
}) {
  const { values, peak, unresolved } = shelfSummary(map)
  return (
    <div className="sp-flat">
      <p>Grid preview · Enter the measured width and height for 3D.</p>
      <div style={{ gridTemplateColumns: 'repeat(' + map.cols + ',minmax(0,1fr))' }}>
        {map.zones.map(({ id }, i) => {
          const { background, ink } = shelfPaint(peak ? values[i] / peak : 0, unresolved)
          return (
            <button
              key={id}
              style={{ background, color: ink }}
              aria-pressed={id === selected}
              onClick={() => pick(id)}
            >
              <b>{id}</b> {unresolved ? '—' : values[i]}
            </button>
          )
        })}
      </div>
    </div>
  )
}

function ShelfDialog({
  frame,
  build,
  showScaleTest = false,
  close,
  startOnFrame = false,
}: SpatialProps) {
  const actual = frame ?? noFrame
  const known = !!frame?.calibration
  const [values, edit] = useState<Record<keyof Lens, string>>({
    width: '',
    height: '',
    fx: '',
    fy: '',
    cx: String(actual.width / 2),
    cy: String(actual.height / 2),
  })
  const [useLens, toggle] = useState(false)
  const [trial, choose] = useState<Trial>(showScaleTest && known ? 'size' : 'exact')
  const [marks, assign] = useState<Point[]>()
  const [register, openRegistration] = useState(false)
  const [view, switchView] = useState<View>(startOnFrame ? 'image' : 'orbit')
  const [pick, select] = useState('')
  const [solve, set] = useState<Solver>()
  const [problem, fail] = useState('')
  const [attempt, retry] = useState(0)
  const [saving, save] = useState(false)
  const [error, showError] = useState('')
  const test = trial !== 'exact'
  const { sized, lens } = readInputs(actual, values)
  const ready = known || sized
  const camera = known || (!!frame && useLens)
  const valid = known || (camera && lens)
  const input = useMemo(() => {
    const pixels = (trial === 'qr' && marks ? marks : (frame?.corners ?? [])).map(([u, v]): Point => [
      u * actual.width,
      v * actual.height,
    ])
    return cameraTrial({ ...(known ? demoLens : readInputs(actual, values).result), pixels }, trial)
  }, [frame, actual, known, values, trial, marks])
  useEffect(() => {
    if (!camera) return
    fail('')
    let active = true
    poseEngine()
      .then((fn) => {
        if (active) set(() => fn)
      })
      .catch(() => {
        if (active)
          fail(
            'Camera pose is unavailable. Use a browser that supports WebAssembly, or view the shelf alone.',
          )
      })
    return () => {
      active = false
    }
  }, [camera, attempt])
  const pose = useMemo(() => (solve && valid ? solve(input) : null), [solve, valid, input])
  const otherSize = useMemo(() => {
    if (!solve || !known || !showScaleTest || (trial !== 'exact' && trial !== 'size')) return null
    return solve(cameraTrial({ ...demoLens, pixels: input.pixels }, trial === 'size' ? 'exact' : 'size'))
  }, [solve, known, showScaleTest, trial, input])
  const map = useMemo(() => build(input.width, input.height), [build, input.width, input.height])
  const photos = map.unit === 'photos'
  const { values: amounts, peak } = shelfSummary(map)
  const selected = pick || map.zones[amounts.indexOf(peak)].id
  const startDownload = async () => {
    if (!ready || saving || test) return
    save(true)
    showError('')
    try {
      const blob = await makeShelfGlb(map)
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = photos ? 'sightline-photo-shelf.glb' : 'sightline-shelf.glb'
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(a.href), 5000)
    } catch (e) {
      showError(explain(e))
    } finally {
      save(false)
    }
  }
  const fields = (ids: (keyof Lens)[]) => (
    <div className="sp-inputs">
      {ids.map((id) => {
        const [label, min, placeholder] = settings[id]
        const max =
          id === 'width' || id === 'height'
            ? 20
            : id === 'cx'
              ? actual.width
              : id === 'cy'
                ? actual.height
                : 50000
        return (
          <label key={id}>
            {label}
            <input
              type="number"
              inputMode="decimal"
              min={min}
              max={max}
              step="any"
              value={values[id]}
              placeholder={placeholder}
              onChange={(e) => edit({ ...values, [id]: e.target.value })}
            />
          </label>
        )
      })}
    </div>
  )
  return (
    <Dialog title="3D shelf" wide close={close} className="spatial">
      <div className="dialog-body">
        <div className="sp-grid">
          <section className="sp-model">
            <div className="section-top wrap">
              <h3>
                {photos
                  ? photoLabel(map.photos) +
                    (known
                      ? frame?.calibration === 'qr'
                        ? ' · QR marks'
                        : ' · Reference marks'
                      : ' · Shelf map')
                  : known
                    ? 'Synthetic bay'
                    : 'Measured bay'}
              </h3>
              <div className="switcher" role="group" aria-label="Spatial view">
                {views
                  .filter(([key]) => key !== 'image' || !!frame)
                  .map(([key, title, Icon]) => (
                    <button
                      key={key}
                      aria-pressed={(ready ? view : 'image') === key}
                      onClick={() => switchView(key)}
                      disabled={key !== 'image' && !ready}
                    >
                      <Icon />
                      {title}
                    </button>
                  ))}
              </div>
            </div>
            {!ready && !frame ? (
              <FlatGrid map={map} selected={selected} pick={select} />
            ) : frame && (view === 'image' || !ready) ? (
              <CameraPreview
                frame={frame}
                pose={pose}
                input={input}
                selected={selected}
                pick={select}
                map={map}
              />
            ) : (
              <ShelfOrbit
                shelf={map}
                pose={pose}
                origin={test ? demoCamera : undefined}
                face={view === 'face'}
                selected={selected}
                pick={select}
              />
            )}
            <MapInfo map={map} selected={selected} pick={select} />
          </section>
          <aside className="sp-options">
            <div className="sp-solver">
              <ScanLine />
              <div>
                <h3>{frame ? 'Auki PnPLab' : 'Shelf dimensions'}</h3>
                <p>
                  {!frame
                    ? 'Counts only · No attached photo'
                    : showScaleTest && trial === 'size'
                      ? 'Test · Shelf dimensions 5% too large'
                      : 'Camera pose · Runs in this browser'}
                </p>
                {showScaleTest && pose && known && (
                  <p className="sp-quick-error">
                    Position error{' '}
                    <strong>{value(distance(pose.position, demoCamera) * 100, 'cm')}</strong>
                  </p>
                )}
              </div>
            </div>
            {!known && (
              <>
                <p>
                  Measure the rectangle you marked. Each side can be 0.1 to 20 m. Measurements stay in
                  this dialog.
                </p>
                {fields(['width', 'height'])}
                {values.width && values.height && !sized && (
                  <Notice tone="warn">Check both dimensions in metres.</Notice>
                )}
                {frame && (
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={useLens}
                      onChange={(e) => toggle(e.target.checked)}
                    />
                    I have calibrated lens settings
                  </label>
                )}
                {useLens && (
                  <>
                    <p>
                      Use pixel units for this {actual.width} × {actual.height} frame. Use an undistorted
                      image. Replace the initial image centre with your calibrated principal point.
                    </p>
                    {fields(['fx', 'fy', 'cx', 'cy'])}
                    {sized && !lens && (
                      <p>Enter focal lengths from 10 to 50,000 px and a centre within the frame.</p>
                    )}
                  </>
                )}
              </>
            )}
            {valid &&
              (problem ? (
                <Notice tone="warn">
                  {problem}{' '}
                  <button className="text-btn" onClick={() => retry(attempt + 1)}>
                    Retry camera solver
                  </button>
                </Notice>
              ) : !solve ? (
                <Spinner label="Solving camera pose…" />
              ) : !pose ? (
                <Notice tone="warn">
                  The marked rectangle and lens did not yield a camera facing the shelf. Check the corner
                  order and measurements.
                </Notice>
              ) : (
                <PoseReadout pose={pose} known={known} trial={trial} otherSize={otherSize} />
              ))}
            {known && (
              <FixedTest
                trial={trial}
                choose={(id) => {
                  if (id === 'qr') {
                    openRegistration(true)
                    return
                  }
                  choose(id)
                  if (view === 'face') switchView('orbit')
                }}
              />
            )}
            {ready && (
              <details>
                <summary>Coordinates and limits</summary>
                <p>
                  The origin is at the lower left of the marked area. X points right as you face the
                  shelf, Y points up and Z points into the aisle.{' '}
                  {frame && 'The lines connect a camera to the four corners. '}This drawing cannot
                  establish a shopper’s gaze or depth.
                </p>
                {valid && (
                  <p>
                    Input plane {input.width.toFixed(3)} × {input.height.toFixed(3)} m. Focal lengths{' '}
                    {input.fx.toFixed(1)}, {input.fy.toFixed(1)} px. Image centre setting{' '}
                    {input.cx.toFixed(1)}, {input.cy.toFixed(1)} px. Reprojection RMS measures how
                    closely the solved corners match the marks.
                  </p>
                )}
                {known && (
                  <p>
                    Blender reference (2.040, 0.920, 2.485) m. The orange ring marks this position during
                    an experiment. The only held-out check is on this synthetic camera.
                  </p>
                )}
                <a
                  className="text-btn"
                  href={asset(portable ? '/notices.txt' : '/api/pose-credits.txt')}
                  download="Sightline-credits.txt"
                >
                  Software credits
                </a>
              </details>
            )}
          </aside>
        </div>
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
          </Notice>
        )}
      </div>
      {register && (
        <Registration
          media={actual}
          demo
          oversized={trial === 'size'}
          close={() => openRegistration(false)}
          apply={(corners) => {
            assign(corners)
            choose('qr')
            switchView('image')
            openRegistration(false)
          }}
        />
      )}
      <div className="dialog-footer">
        <p>
          {test
            ? 'Reset to the measured inputs before exporting.'
            : photos
              ? 'GLB contains dimensions, zone names and photo counts. It excludes images and camera data.'
              : 'GLB contains shelf size, zone names and estimates. Camera JSON contains geometry only.'}
        </p>
        {test ? (
          <button className="btn" onClick={() => choose('exact')}>
            Reset inputs
          </button>
        ) : (
          <>
            {valid && pose && (
              <button
                className="btn"
                onClick={() =>
                  downloadJson(
                    cameraJson(
                      input,
                      pose,
                      [actual.width, actual.height],
                      photos ? map.synthetic : known,
                    ),
                    'sightline-camera.json',
                  )
                }
              >
                <FileJson />
                Camera JSON
              </button>
            )}
            <button className="btn primary" disabled={!ready || saving} onClick={startDownload}>
              {saving ? <Spinner /> : <Download />}Shelf GLB
            </button>
          </>
        )}
      </div>
    </Dialog>
  )
}
