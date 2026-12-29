import { useEffect, useState } from 'react'
import { explain, type Point } from './api'
import { Notice, Spinner } from './kit'
import { demoLens, throughLens, type V3, type PoseInput, type Pose } from './pose'
import { poseEngine } from './spatial'
import { checked } from './verifiedMedia'
import type { LocationResult, Mapping } from './domain'
import proof from '../docs/domain-proof.json'

const input: PoseInput = { ...demoLens, pixels: proof.runs.qr.pixels as Point[] }
const still = {
  file: '250.jpg',
  sha256: '26a4004cf4d744dbc56ca152fc38b667c984c6729fcf3665a72027f8409e175d',
}
async function load(signal: AbortSignal) {
  const [blob, solve] = await Promise.all([
    checked(still, signal, '/api/photo-study/demo/'),
    poseEngine(),
  ])
  const pose = solve(input)
  if (!pose) throw Error('Could not fit the sample shelf.')
  for (const [i, p] of proof.points.entries()) {
    const shown = throughLens(p.shelf_m as V3, pose, input)
    const [x, y] = proof.runs.qr.projected_px[i]
    if (!shown || Math.hypot(shown[0] - x, shown[1] - y) > 0.02)
      throw Error('The shelf calibration differs from the recorded check.')
  }
  return { blob, pose }
}
function Overlay({ pose, result }: { pose: Pose; result: LocationResult }) {
  const project = (p: V3) => throughLens(p, pose, input)!
  const plane = (x: number, y: number) => project([x * input.width, y * input.height, 0])
  const mirror = result.decision === 'witness'
  const mark = result.shelf_m ? project(result.shelf_m) : null
  const check = proof.points[4]
  const [u, v] = check.truth_px,
    [x, y] = check.flipped_px
  return (
    <svg className="domain-overlay" viewBox="0 0 1280 720" aria-hidden="true">
      {['A1', 'B1'].map((zone, i) => {
        const h = 1 - i / 2
        const points = [plane(0, h), plane(1, h), plane(1, h - 0.5), plane(0, h - 0.5)]
        const active = zone === result.zone
        const [x, y] = plane(0.93, h - 0.25)
        return (
          <g key={zone}>
            <polygon
              points={points.join(' ')}
              fill={active ? '#165aff30' : '#09163022'}
              stroke="#fff"
              strokeDasharray={active ? undefined : '13 9'}
              strokeWidth={active ? 5 : 3}
            />
            <g transform={'translate(' + x + ' ' + y + ')'}>
              <rect
                x="-41"
                y="-27"
                width="82"
                height="54"
                rx="11"
                fill={active ? '#1747df' : '#0a192ccc'}
                stroke="white"
                strokeWidth={2}
              />
              <text y={12} fill="white" textAnchor="middle" fontWeight={680} fontSize={34}>
                {zone}
              </text>
            </g>
          </g>
        )
      })}
      {mark && (
        <g transform={'translate(' + mark.join(' ') + ')'}>
          <circle r="28" fill={result.zone ? '#1753ed' : '#a14902'} stroke="white" strokeWidth={5} />
          <circle r="7" fill="white" />
          <path
            d="M0 -43v24M0 19v24M-43 0h24M19 0h24"
            stroke="#fff"
            strokeWidth="6"
            strokeLinecap="round"
          />
        </g>
      )}
      {mirror && (
        <g>
          <line x1={u} y1={v} x2={x} y2={y} stroke="#192b43" strokeWidth="14" />
          <line x1={u} y1={v} x2={x} y2={y} stroke="white" strokeWidth="6" strokeDasharray="10 6" />
          <circle cx={u} cy={v} r="22" fill="#007e62" stroke="white" strokeWidth={4} />
          <g transform={'translate(' + x + ' ' + y + ')'}>
            <rect
              x="-21"
              y="-21"
              width="42"
              height="42"
              rx="4"
              fill="#b82b35"
              stroke="white"
              strokeWidth={4}
            />
          </g>
          <rect x={u - 30} y={v + 42} width="224" height="61" rx="10" fill="#101e33" />
          <text x={u + 82} y={v + 85} fontSize="36" textAnchor="middle" fontWeight="690" fill="white">
            {Math.round(check.flip_error_px)} px
          </text>
        </g>
      )}
    </svg>
  )
}
export function DomainPhoto({ result }: { result: LocationResult }) {
  const [image, set] = useState<{ url: string; pose: Pose }>()
  const [error, fail] = useState('')
  useEffect(() => {
    const stop = new AbortController()
    let url = ''
    load(stop.signal)
      .then(({ blob, pose }) => {
        if (stop.signal.aborted) return
        url = URL.createObjectURL(blob)
        set({ url, pose })
      })
      .catch((e) => {
        if (!stop.signal.aborted) fail(explain(e))
      })
    return () => {
      stop.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [])
  return (
    <div className="domain-photo">
      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : image ? (
        <>
          <img
            src={image.url}
            alt="Synthetic shopper facing two marked rows of chilled drinks"
            onError={() => fail('The example photo did not open.')}
          />
          <Overlay pose={image.pose} result={result} />
        </>
      ) : (
        <Spinner label="Checking photo and camera…" />
      )}
    </div>
  )
}

export function ImportedShelf({ data, result }: { data: Mapping; result: LocationResult }) {
  const s = data.shelf
  if (!s)
    return (
      <div className="domain-sketch">
        <p>No shelf survey supplied</p>
      </div>
    )
  const cells = Array.from(
    { length: s.rows * s.columns },
    (_, i) => String.fromCharCode(65 + Math.floor(i / s.columns)) + ((i % s.columns) + 1),
  )
  const marker = result.shelf_m
  return (
    <div className="domain-sketch">
      <div
        role="img"
        aria-label={'Uploaded grid · ' + (result.zone ?? 'unresolved')}
        style={{ gridTemplateColumns: 'repeat(' + s.columns + ', minmax(0,1fr))' }}
      >
        {cells.map((id) => (
          <span key={id} data-selected={id === result.zone}>
            {id}
          </span>
        ))}
        {marker && result.decision !== 'outside' && (
          <i
            style={{
              bottom: (100 * marker[1]) / s.height_m + '%',
              left: (100 * marker[0]) / s.width_m + '%',
            }}
          />
        )}
      </div>
    </div>
  )
}
