import { useEffect, useState } from 'react'
import { QrCode } from 'lucide-react'
import { explain, type Point } from '../api'
import { Registration } from '../Registration'
import { grid, project } from '../utils'
import { videoPath } from './data'
import { demoCamera, matchesDemo, scanShelf, type Shelf } from './shelf'

type Frame = { id: string; width: number; height: number }
type Props = {
  frame: Frame
  initial?: Shelf | null
  demo: boolean
  supported: boolean
  disabled: boolean
  onChange: (value: Shelf | null | undefined) => void
}

export function ShelfPreview({ id, shelf }: { id: string; shelf: Shelf }) {
  const cells = grid(shelf)
  return (
    <div className="sl-qr-image">
      <img src={videoPath(id, 'frame.webp')} alt="First frame with the calibrated shelf grid" />
      <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden>
        {Object.values(cells).map((quad, i) => (
          <polygon key={i} points={quad.map(([x, y]) => [x * 1000, y * 1000].join(',')).join(' ')} />
        ))}
      </svg>
      {Object.keys(cells).map((name, i) => {
        const [x, y] = project(
          shelf.corners,
          ((i % shelf.cols) + 0.5) / shelf.cols,
          (Math.floor(i / shelf.cols) + 0.5) / shelf.rows,
        )
        return (
          <span key={name} style={{ left: x * 100 + '%', top: y * 100 + '%' }}>
            {name}
          </span>
        )
      })}
    </div>
  )
}

export function ShelfSetup({ frame, initial, demo, supported, disabled, onChange }: Props) {
  const [setup, setSetup] = useState<Shelf | null>(initial ?? null)
  const [photo, showPhoto] = useState(false)
  const [error, setError] = useState('')
  const [metric, useMetric] = useState(!!initial?.camera)
  const [values, change] = useState(initial?.camera ?? { width_m: 0, height_m: 0, focal_px: 0 })
  const valid =
    values.width_m >= 0.1 &&
    values.width_m <= 20 &&
    values.height_m >= 0.1 &&
    values.height_m <= 20 &&
    values.focal_px >= 10 &&
    values.focal_px <= 50000
  useEffect(() => {
    if (setup) return
    const controller = new AbortController()
    const { signal } = controller
    void scanShelf(frame.id, frame, signal)
      .then((corners) => {
        if (signal.aborted) return
        const camera = demo && matchesDemo(frame, corners) ? demoCamera : null
        if (camera) {
          useMetric(true)
          change(camera)
        }
        setSetup({ source: 'frame', rows: 2, cols: 2, corners, camera })
      })
      .catch((e) => {
        if (!signal.aborted) setError(explain(e))
      })
    return () => controller.abort()
  }, [frame, demo, setup])
  useEffect(() => {
    onChange(setup && (!metric || valid) ? { ...setup, camera: metric ? values : null } : undefined)
  }, [setup, metric, valid, values, onChange])
  function apply(corners: Point[]) {
    showPhoto(false)
    setError('')
    setSetup({ source: 'photo', rows: setup?.rows ?? 2, cols: setup?.cols ?? 2, corners, camera: null })
  }
  return (
    <div className="sl-qr-config">
      <p>
        Auki QR Lab reads four shelf cards locally. Keep the camera fixed. Only the shelf geometry is
        saved with the analysis.
      </p>
      {setup ? (
        <>
          <div className="sl-qr-pair">
            <ShelfPreview id={frame.id} shelf={setup} />
            <div>
              <b role="status">
                4 cards found · {setup.source === 'photo' ? 'Setup photo' : 'First frame'}
              </b>
              {supported && (
                <div className="sl-qr-fields">
                  {(['rows', 'cols'] as const).map((key) => (
                    <label key={key}>
                      {key === 'rows' ? 'Rows' : 'Columns'}
                      <select
                        value={setup[key]}
                        disabled={disabled}
                        onChange={(e) => setSetup({ ...setup, [key]: Number(e.target.value) })}
                      >
                        {[1, 2, 3, 4].map((n) => (
                          <option key={n}>{n}</option>
                        ))}
                      </select>
                    </label>
                  ))}
                </div>
              )}
              {!supported && <p>2 × 2 shelf grid{metric ? ' · Demo camera' : ''}</p>}
              <p>Check that the grid follows the shelf.</p>
            </div>
          </div>
          {supported && (
            <>
              <label>
                <input
                  type="checkbox"
                  checked={metric}
                  disabled={disabled}
                  onChange={(e) => useMetric(e.target.checked)}
                />{' '}
                Estimate camera position with Auki PnP Lab
              </label>
              {metric && (
                <>
                  <p>
                    Measure between card centres. Use the focal length in pixels for this {frame.width} ×{' '}
                    {frame.height} frame. Assumes a centred lens and square pixels.
                  </p>
                  <div className="sl-qr-fields">
                    {(
                      [
                        ['width_m', 'Width (m)'],
                        ['height_m', 'Height (m)'],
                        ['focal_px', 'Focal length (px)'],
                      ] as const
                    ).map(([key, label]) => (
                      <label key={key}>
                        {label}
                        <input
                          type="number"
                          min="0"
                          step="any"
                          disabled={disabled}
                          value={values[key] || ''}
                          onChange={(e) => change({ ...values, [key]: Number(e.target.value) })}
                        />
                      </label>
                    ))}
                  </div>
                  {!valid && (
                    <p role="alert">
                      Use dimensions of 0.1–20 m and a focal length of 10–50,000 px, or turn off the
                      camera estimate.
                    </p>
                  )}
                </>
              )}
            </>
          )}
        </>
      ) : error ? (
        <p role="alert">{error} Turn off shelf mapping to continue without it.</p>
      ) : (
        <p role="status">Reading the first frame…</p>
      )}
      <div className="sl-qr-tools">
        {supported && (
          <button type="button" className="text-btn" disabled={disabled} onClick={() => showPhoto(true)}>
            Use a setup photo
          </button>
        )}
        <a href="/api/registration/cards.pdf" download="Sightline-cards.pdf" className="text-btn">
          <QrCode size={15} /> Print four cards
        </a>
      </div>
      {!supported && (
        <p>
          This server saves the first-frame option with an “Auki QR” title prefix. Restart Sightline for
          custom grids, lens settings and setup photos.
        </p>
      )}
      {photo && <Registration media={frame} close={() => showPhoto(false)} apply={apply} />}
    </div>
  )
}
