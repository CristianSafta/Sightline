import { useEffect, useState } from 'react'
import { ArrowLeft, Download, ZoomIn, ZoomOut } from 'lucide-react'
import { explain } from './api'
import { Notice, Spinner } from './kit'
import { downloadJson } from './portable'
import type { PoseInput, Solver } from './pose'
import { turnDegrees } from './robotPose'
import { poseEngine } from './spatial'
import { checked } from './verifiedMedia'
import study from '../docs/robot-results.json'
import './robot.css'

const { example } = study
const methods = { single: 'One tag', fixed: 'Four tags', rectangle: 'Largest rectangle' }
const options = [
  ['Follow-up · Small · Cam 1', study.panels.followup['small_workcell/camera1']],
  ['Follow-up · Small · Cam 2', study.panels.followup['small_workcell/camera2']],
  ['Follow-up · Large · Cam 2', study.panels.followup['large_workcell/camera2']],
  ['First test · Small · Cam 1', study.panels.scheduled['small_workcell/camera1']],
  ['First test · Large · Cam 2', study.panels.scheduled['large_workcell/camera2']],
] as const
type Fit = 'single' | 'fixed'
function solvePair(solve: Solver, method: Fit) {
  const fits = example.images.map((img) => {
    const result = solve(img.observations[method].input as PoseInput)
    if (!result) throw Error('The camera pose could not be recovered.')
    return result
  })
  const angle = turnDegrees(fits[0].rotation, fits[1].rotation)
  const rms = Math.max(...fits.map((r) => r.rms))
  const saved = example.methods[method]
  if (Math.abs(angle - saved.visual_deg) > 0.0001 || Math.abs(rms - saved.max_rms_px) > 0.0001)
    throw Error('The live fit disagrees with the saved run. Check this build.')
  return { angle, rms, fits }
}
type Solved = {
  images: string[]
  single: ReturnType<typeof solvePair>
  fixed: ReturnType<typeof solvePair>
}

function PanelResults() {
  const [index, pick] = useState(0)
  const [screen, filter] = useState(false)
  const { attempts, all, within_one_px } = options[index][1].overall
  const rows = screen ? within_one_px : all
  return (
    <section className="panel robot-survey">
      <div className="portal-head">
        <h3>When do four tags help?</h3>
        <select aria-label="Robot photo group" value={index} onChange={(e) => pick(+e.target.value)}>
          {options.map(([name], i) => (
            <option key={i} value={i}>
              {name}
            </option>
          ))}
        </select>
      </div>
      <p>
        Each method had {attempts} pairs to try. Fewer large errors can mean more missing answers. The
        last method uses the largest visible rectangle of tag centres.
      </p>
      <div className="robot-rows" aria-live="polite">
        {(Object.keys(methods) as (keyof typeof methods)[]).map((k) => {
          const r = rows[k]
          return (
            <div key={k} className="robot-row" data-mode={k}>
              <strong>{methods[k]}</strong>
              <div className="robot-track" aria-hidden="true">
                {[r.within_5, r.through_10, r.over_10, r.missing].map((n, i) => (
                  <i key={i} style={{ flex: n }} />
                ))}
              </div>
              <span>
                {r.within_5} within 5° · {r.through_10} over 5° to 10° · {r.over_10} over 10° ·{' '}
                {r.missing} missing
              </span>
            </div>
          )
        })}
      </div>
      <label>
        <input type="checkbox" checked={screen} onChange={(e) => filter(e.target.checked)} />
        Require a fit within 1 pixel in both photos
      </label>
      <p>
        {rows.fixed.paired.n ? (
          <>
            Both the single and fixed four-tag methods gave a result on {rows.fixed.paired.n} pairs. One
            tag came within 5° on {rows.fixed.paired.single} of those. Four did so on{' '}
            {rows.fixed.paired.other}.
          </>
        ) : (
          'No pair had a result from both the single and fixed four-tag methods.'
        )}{' '}
        The follow-up groups were chosen after seeing poor visibility in the first test. Each group pools
        three sensors. These are repeated views of a lab target.
      </p>
    </section>
  )
}

export function RobotStudy({ back }: { back: string }) {
  const [mode, pick] = useState<Fit>('single')
  const [room, zoom] = useState(false)
  const [result, show] = useState<Solved>()
  const [error, fail] = useState('')
  useEffect(() => {
    const abort = new AbortController()
    const urls: string[] = []
    Promise.all([poseEngine(), ...example.images.map((photo) => checked(photo, abort.signal))] as const)
      .then(([solve, ...photos]) => {
        if (abort.signal.aborted) return
        const single = solvePair(solve, 'single'),
          fixed = solvePair(solve, 'fixed')
        for (const b of photos) urls.push(URL.createObjectURL(b))
        show({ images: urls, single, fixed })
      })
      .catch((e) => {
        if (!abort.signal.aborted) fail(explain(e))
      })
    return () => {
      abort.abort()
      for (const url of urls) URL.revokeObjectURL(url)
    }
  }, [])
  const fit = result?.[mode]
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href={back}>
          <ArrowLeft />
          Marker test
        </a>
        <button className="text-btn" onClick={() => downloadJson(study, 'sightline-robot-study.json')}>
          <Download />
          Robot results
        </button>
      </div>
      <div className="portal-head">
        <div>
          <h2>How far did the robot turn?</h2>
          <p>Real robot photos · Selected failure case · Auki PnP Lab runs in this browser</p>
        </div>
        <div className="robot-tools">
          <button className="btn" onClick={() => zoom(!room)}>
            {room ? (
              <>
                <ZoomIn />
                Zoom in
              </>
            ) : (
              <>
                <ZoomOut />
                Show room
              </>
            )}
          </button>
          <div className="switcher" role="group" aria-label="Tags used for pose">
            {(['single', 'fixed'] as const).map((k) => (
              <button key={k} aria-pressed={mode === k} onClick={() => pick(k)}>
                {methods[k]}
              </button>
            ))}
          </div>
        </div>
      </div>
      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : !fit || !result ? (
        <Spinner label="Checking both photos and solving four poses…" />
      ) : (
        <div className="robot-work">
          <div className="robot-pair">
            {example.images.map((photo, index) => (
              <figure key={photo.file}>
                <svg
                  viewBox={room ? '0 0 1920 1080' : '1024 442 352 390'}
                  role="img"
                  aria-label={
                    'Robot photo ' +
                    example.frames[index] +
                    ', ' +
                    methods[mode] +
                    ' highlighted on the board'
                  }
                >
                  <image width="1920" height="1080" href={result.images[index]} />
                  {photo.observations[mode].quads_px.map((quad, j) => (
                    <polygon
                      key={j}
                      points={quad.map((p) => p.join(',')).join(' ')}
                      fill="#00ffe326"
                      stroke="#03ffe2"
                      strokeWidth={room ? 5 : 2.2}
                    />
                  ))}
                </svg>
                <figcaption>
                  <b>Frame {example.frames[index]}</b> <span>{fit.fits[index].rms.toFixed(3)} px</span>
                </figcaption>
              </figure>
            ))}
          </div>
          <section className="panel robot-fits" aria-live="polite">
            <div className="robot-angle">
              <h3>Robot encoders</h3>
              <b>{example.encoder_deg.toFixed(1)}°</b>
              <div>
                <i style={{ width: (100 * example.encoder_deg) / 90 + '%' }} />
              </div>
            </div>
            <div className="robot-angle" data-miss={Math.abs(fit.angle - example.encoder_deg) > 5}>
              <h3>From photos</h3>
              <b>{fit.angle.toFixed(1)}°</b>
              <div>
                <i style={{ width: (100 * fit.angle) / 90 + '%' }} />
              </div>
            </div>
            <p className="robot-err">
              Off by {Math.abs(fit.angle - example.encoder_deg).toFixed(1)}° · {fit.rms.toFixed(2)} px
              worst fit
            </p>
            <p>
              {mode === 'single'
                ? 'The four corners fit within a pixel, yet the small square leaves room for a large tilt error. Try four tags.'
                : 'The centres of four tags span more of the board. The pixel fit gets worse here, but the turn is much closer.'}
            </p>
          </section>
        </div>
      )}
      <p className="robot-note">
        The outlines show the recorded tag corners. The solver uses four points per image, corrected for
        lens distortion. Pixel values show root mean squared image error. The angle measures total
        rotation, irrespective of direction. This pair was selected for a large error in an earlier test
        and sits outside the groups below.
      </p>
      <PanelResults />
      <p className="robot-note">
        Photos and measurements from{' '}
        <a
          className="text-btn"
          href="https://doi.org/10.5281/zenodo.7976757"
          target="_blank"
          rel="noreferrer"
        >
          METRIC
        </a>{' '}
        by Davide Allegro, Matteo Terreran and Stefano Ghidoni,{' '}
        <a
          className="text-btn"
          href="https://creativecommons.org/licenses/by/4.0/"
          target="_blank"
          rel="noreferrer"
        >
          CC BY 4.0
        </a>
        . Original L515 files shown with zoom and overlays. Sightline computed the estimates.
      </p>
    </>
  )
}
