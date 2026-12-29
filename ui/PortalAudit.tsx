import { useState } from 'react'
import { ArrowLeft, ArrowRight, Download, TriangleAlert } from 'lucide-react'
import { downloadJson } from './portable'
import scan from '../docs/domain-scan.json'
import proof from '../docs/domain-proof.json'
import challenge from '../docs/anchor-results.json'
import './portal.css'

const outliers = scan.diagnostics.outliers
const blue = '#2856e5',
  amber = '#b74b15'
const witnesses = [2, 0, 3]
type Estimate = (typeof outliers)[number]['selected']
const top = ([x, , z]: number[]) => [42 + x * 268, 255 + z * 268]

function Overhead({ fit }: { fit: Estimate }) {
  const path = (s: number[][]) => witnesses.map((i) => top(s[i]).join(',')).join(' ')
  const actual = proof.points.map((p) => p.shelf_m)
  const projected = fit.shelf_points_m
  const [x, y] = top(projected[3])
  const [anchorX, anchorY] = top(proof.portal.shelf_m)
  return (
    <figure className="portal-figure">
      <div className="portal-legend">
        <span>Known positions</span>
        <span>Estimated</span>
      </div>
      <svg
        viewBox="0 0 470 344"
        role="img"
        aria-label={
          'Top view. The right point is ' +
          Math.round(-projected[3][2] * 100) +
          ' cm behind the shelf face.'
        }
      >
        <defs>
          <pattern
            id="portal-lines"
            width="26.8"
            height="26.8"
            x="42"
            y="255"
            patternUnits="userSpaceOnUse"
          >
            <path d="M0 26.8V0H26.8" fill="none" stroke="#d1dbe9" strokeWidth="1" />
          </pattern>
        </defs>
        <rect x="15" y="12" width="440" height="320" rx="10" fill="#edf2f9" />
        <rect x="15" y="255" width="440" height="77" fill="#fafcff" />
        <rect x="15" y="12" width="440" height="320" rx="10" fill="url(#portal-lines)" />
        <g fill="#495c7d" fontSize="14" fontWeight="550">
          <text x="36" y="44">
            Behind shelf
          </text>
          <text x="36" y="321">
            Aisle
          </text>
          <text x="432" y="314" textAnchor="end">
            20 cm
          </text>
        </g>
        <path d="M302 305v7m0-3.5h53.6m0-3.5v7" stroke="#496181" strokeWidth={2} fill="none" />
        <line x1="42" y1="255" x2="428" y2="255" stroke="#6882c2" strokeWidth="2" />
        <polyline fill="none" points={path(actual)} stroke={blue} strokeWidth={4} />
        <polyline fill="none" points={path(projected)} stroke={amber} strokeWidth={4} />
        {witnesses.map((i, j) => {
          const [u, v] = top(actual[i])
          const [a, b] = top(projected[i])
          return (
            <g key={i}>
              <line x1={u} y1={v} x2={a} y2={b} stroke={amber} strokeDasharray="5 6" strokeWidth="1.8" />
              <circle cx={u} cy={v} r="8" fill={blue} stroke="white" strokeWidth="2" />
              <rect
                x={a - 6}
                y={b - 6}
                width="12"
                height="12"
                fill={amber}
                stroke="white"
                strokeWidth="1.5"
              />
              <text
                x={u}
                y="256"
                transform={j === 0 ? 'translate(-42 -16)' : 'translate(0 29)'}
                fill="#133eaf"
                fontSize="15"
                fontWeight={620}
                textAnchor="middle"
              >
                {['Left', 'Upper pack', 'Right'][j]}
              </text>
            </g>
          )
        })}
        <g transform={'translate(' + anchorX + ' ' + anchorY + ')'}>
          <path d="M-5 0L0-5 5 0 0 5Z" stroke="#fff" strokeWidth="1.5" fill="#1f3046" />
          <path d="M0 6v29" stroke="#52657b" />
          <text fill="#233448" fontSize={14} x="0" y="55" textAnchor="middle">
            Marker
          </text>
        </g>
        <g transform={'translate(' + Math.min(293, x + 13) + ' ' + Math.min(173, y + 6) + ')'}>
          <text fill="#923a11" fontSize={17} fontWeight={640}>
            {Math.round(-projected[3][2] * 100)} cm back
          </text>
        </g>
      </svg>
      <figcaption>
        Top view of three upper-row points. Each square shows where the estimate puts the corresponding
        circle. The reported errors include height.
      </figcaption>
    </figure>
  )
}

const methodNames = {
  residual: 'One marker',
  ratio: 'Reject close fits',
  parallel: 'Check the tilt',
  point: 'Check a point',
  pair: 'Two markers',
  mount: 'Measured mount',
}
const scenarioNames = { nominal: 'As surveyed', b_only: 'Second off by 8 cm', both: 'Both off by 8 cm' }
type Scenario = keyof typeof scenarioNames
const methods = Object.keys(methodNames) as (keyof typeof methodNames)[]
function SurveyTest() {
  const [scenario, set] = useState<Scenario>('nominal')
  const [full, expand] = useState(false)
  const data = challenge[scenario]
  const rows = full ? methods : methods.filter((k) => k === 'residual' || k === 'pair')
  return (
    <section className="panel portal-trial">
      <div className="portal-head">
        <div>
          <h2>What would catch the error?</h2>
          <p>
            {challenge.cameras} new camera positions · {challenge.trials} synthetic trials · Same 15 mm
            limit
          </p>
        </div>
        <select
          aria-label="Surveyed marker positions"
          value={scenario}
          onChange={(e) => set(e.target.value as Scenario)}
        >
          {Object.entries(scenarioNames).map(([key, label]) => (
            <option value={key} key={key}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <div className="portal-trial-grid">
        <div className="portal-chart">
          <div className="portal-keys" aria-hidden="true">
            <span>Within 15 mm</span>
            <span>Missed</span>
            <span>Withheld</span>
          </div>
          {rows.map((key) => {
            const r = data[key]
            return (
              <div className="portal-entry" key={key} data-key={key}>
                <div>
                  <b>{methodNames[key]}</b>
                  <span>
                    {r.useful} within · {r.miss} missed · {r.withheld} withheld
                  </span>
                </div>
                <div aria-hidden="true" className="portal-bar">
                  {[r.useful, r.miss, r.withheld].map((n, i) => (
                    <i key={i} style={{ flex: n }} />
                  ))}
                </div>
              </div>
            )
          })}
          <button type="button" aria-expanded={full} className="text-btn" onClick={() => expand(!full)}>
            {full ? 'Show one vs two' : 'Compare four more checks'}
          </button>
        </div>
        <div className="portal-note" aria-live="polite">
          {scenario === 'nominal' ? (
            <>
              <h3>{data.pair.miss} misses with two markers</h3>
              <p>
                With one marker, {data.residual.miss} placements missed the limit. Eight were off by more
                than 5 cm. The second marker sits 22 cm farther into the aisle. Using its four corners as
                well kept every accepted fit within {data.pair.max_mm.toFixed(1)} mm.
              </p>
              <p>
                <strong>Try changing the survey.</strong> A marker can be easy to read and still be in
                the wrong place on the map.
              </p>
            </>
          ) : scenario === 'b_only' ? (
            <>
              <h3>{data.pair.miss} bad placements still pass</h3>
              <p>
                Only the second marker moved on the map. The fit now rejects {data.pair.withheld} cases.
                The other {data.pair.accepted} all miss by more than 5 cm.
              </p>
              <p>
                The one-marker method never sees the changed coordinate. It makes exactly the same
                mistakes as before.
              </p>
            </>
          ) : (
            <>
              <h3>All {data.pair.miss} accepted placements miss</h3>
              <p>
                Both map entries moved 8 cm toward the aisle. The distance between them stayed the same.
                Every image still fits as well as before.
              </p>
              <p>
                <strong>Check a separate landmark.</strong> Measure a point independently from the same
                physical shelf before assigning any product to a row.
              </p>
            </>
          )}
        </div>
      </div>
      <p>
        Each placement has five known test points. A miss means at least one point is more than 15 mm
        from its true position. Withheld cases include unreadable labels. These repeated views assume a
        fixed camera and known lens. No store accuracy is implied.
      </p>
      {full && (
        <p>
          “Reject close fits” compares the two image errors. “Check the tilt” assumes parallel surfaces.
          “Check a point” tests the second marker’s centre without refitting. “Measured mount” assumes a
          4 cm offset. Supplying 8 cm instead caused {challenge.bad_offset.miss} accepted errors in a
          separate test.
        </p>
      )}
      <button
        className="text-btn"
        onClick={() => downloadJson(challenge, 'sightline-anchor-results.json')}
      >
        <Download /> Save all seven checks
      </button>
    </section>
  )
}

export function PortalAudit({ back }: { back: string }) {
  const [index, setCase] = useState(0)
  const [second, choose] = useState(false)
  const record = outliers[index]
  const fit = second ? record.alternative : record.selected
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href={back}>
          <ArrowLeft />
          Map a product
        </a>
        <a className="text-btn" href={back + '&lab=robot'}>
          Try real robot photos <ArrowRight />
        </a>
        <button className="text-btn" onClick={() => downloadJson(scan, 'sightline-marker-replay.json')}>
          <Download /> Marker readings
        </button>
      </div>
      <div className="portal-head">
        <div>
          <h2>Why a marker missed by a metre</h2>
          <p>One synthetic view · All 64 labels decoded · Two placements missed by over 1 m</p>
        </div>
        <div className="portal-width">
          <span>Marker width</span>
          <div role="group" aria-label="Marker width" className="switcher">
            {outliers.map((r, i) => (
              <button key={i} aria-pressed={index === i} onClick={() => setCase(i)}>
                {r.size_mm} mm
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="portal-grid">
        <Overhead fit={fit} />
        <section className="panel portal-compare">
          <h3>Two camera poses fit the same square</h3>
          <p>
            The solver picked the closer fit to the four corners. Switch poses to see which comes closer
            to putting every point within 15 mm of its true position.
          </p>
          <div className="portal-choices" role="group" aria-label="Camera pose">
            {[record.selected, record.alternative].map((r, i) => (
              <button key={i} aria-pressed={second === !!i} onClick={() => choose(!!i)}>
                <strong>{i ? 'Other pose' : 'Solver choice'}</strong>
                <span>{r.rms_px.toFixed(3)} px RMS</span>
              </button>
            ))}
          </div>
          <dl className="portal-counts" aria-live="polite">
            <div>
              <dt>Upper pack error</dt>
              <dd>{fit.errors_mm[0].toFixed(1)} mm</dd>
            </div>
            <div>
              <dt>Worst of five</dt>
              <dd>{fit.max_domain_error_mm.toFixed(1)} mm</dd>
            </div>
          </dl>
          <p className="portal-hold">
            <TriangleAlert />{' '}
            {second
              ? 'The alternative also misses the 15 mm target. We checked it only after scoring.'
              : 'The closer image fit hides a large tilt. Hold this placement for a second measurement.'}
          </p>
        </section>
      </div>
      <SurveyTest />
      <p>
        These are recorded tests of a shelf and a simulated reference marker. QR Lab read the printed
        pattern in rendered images. OpenCV estimated the marker pose. Auki PnP Lab estimated the shelf
        pose independently. The five test points were hidden during fitting.
      </p>
    </>
  )
}
