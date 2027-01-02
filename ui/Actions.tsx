import { lazy, useState } from 'react'
import { ArrowRight, Download, Eye, Hand, ScanLine, ZoomIn } from 'lucide-react'
import { asset, downloadJson } from './portable'
import {
  currentPose,
  displacement,
  hands,
  height,
  labels,
  looks,
  poses,
  reachStudy,
  rowLabel,
  selectedPose,
  shelf,
  width,
  type Look,
  type HandPose,
} from './reach'

const PackStudy = lazy(() => import('./PackStudy').then((m) => ({ default: m.PackStudy })))
const InspectionStudy = lazy(() =>
  import('./InspectionStudy').then((m) => ({ default: m.InspectionStudy })),
)
const AngleStudy = lazy(() => import('./AngleStudy').then((m) => ({ default: m.AngleStudy })))
const DomainStudy = lazy(() => import('./DomainStudy').then((m) => ({ default: m.DomainStudy })))
const FixtureStudy = lazy(() => import('./FixtureStudy').then((m) => ({ default: m.FixtureStudy })))
const Products = lazy(() => import('./ProductStudy').then((m) => ({ default: m.Products })))
const TrackLab = lazy(() => import('./TrackLab').then((m) => ({ default: m.TrackLab })))
const MovementStudy = lazy(() => import('./MovementStudy').then((m) => ({ default: m.MovementStudy })))
const ActionLab = lazy(() => import('./ActionLab').then((m) => ({ default: m.ActionLab })))
const StreamStudy = lazy(() => import('./StreamStudy').then((m) => ({ default: m.StreamStudy })))
const RecoveryStudy = lazy(() => import('./RecoveryStudy').then((m) => ({ default: m.RecoveryStudy })))
const ShelfChange = lazy(() => import('./ChangeStudy').then((m) => ({ default: m.ShelfChange })))
const PathStudy = lazy(() => import('./PathStudy').then((m) => ({ default: m.PathStudy })))

export type ActionRoute = { query: URLSearchParams; replaceView: (next: string) => void }
const tabs = [
  ['reach', 'Look & reach'],
  ['transfer', 'Shelf changes'],
  ['location', 'Location'],
  ['motion', 'Movement'],
  ['alerts', 'Alerts'],
  ['clip', 'Try a clip'],
] as const

export function Actions(route: ActionRoute) {
  const path = route.query.get('study') === 'path'
  const recover = route.query.get('study') === 'recover'
  const products = route.query.get('study') === 'products'
  const packs = route.query.get('study') === 'packs'
  const domain = route.query.get('study') === 'domain'
  const inspection = route.query.get('study') === 'inspection'
  const angles = route.query.get('study') === 'angles'
  const track = route.query.get('study') === 'track'
  const tab =
    path || recover || products || packs || inspection || angles
      ? 'transfer'
      : domain
        ? 'location'
        : track
          ? 'clip'
          : (tabs.find(([id]) => id === route.query.get('study'))?.[0] ?? 'reach')
  return (
    <main className="page action-page">
      <header className="act-heading">
        <div>
          <h1>{domain ? 'Shelf location' : inspection ? 'Shelf inspection' : 'Shopper actions'}</h1>
          <p>
            {domain
              ? 'Which product position belongs to this row?'
              : inspection
                ? 'Has the shelf changed since the first report?'
                : 'What can a shelf camera tell us beyond a heatmap?'}
          </p>
        </div>
        <div className="act-tabs" aria-label="Action studies">
          {tabs.map(([id, label]) => (
            <a key={id} href={'#/actions?study=' + id} aria-current={tab === id ? 'page' : undefined}>
              {label}
            </a>
          ))}
        </div>
      </header>
      {domain ? (
        <DomainStudy {...route} />
      ) : packs ? (
        <PackStudy />
      ) : angles ? (
        <AngleStudy {...route} />
      ) : inspection ? (
        <InspectionStudy {...route} />
      ) : products ? (
        <Products {...route} />
      ) : recover ? (
        <RecoveryStudy {...route} />
      ) : path ? (
        <PathStudy {...route} />
      ) : tab === 'alerts' ? (
        <StreamStudy {...route} />
      ) : tab === 'location' ? (
        <FixtureStudy {...route} />
      ) : tab === 'transfer' ? (
        <ShelfChange {...route} />
      ) : tab === 'motion' ? (
        <MovementStudy {...route} />
      ) : tab === 'clip' ? (
        <>
          <div className="act-row track-mode">
            <div className="track-tools" role="navigation" aria-label="Choose a clip tool">
              <a aria-current={track ? undefined : 'page'} href="#/actions?study=clip">
                Hand movement
              </a>
              <a aria-current={track ? 'page' : undefined} href="#/actions?study=track">
                Follow a product
              </a>
            </div>
            {track && <span className="tiny">In this tab only · No automatic upload</span>}
          </div>
          {track ? <TrackLab /> : <ActionLab />}
        </>
      ) : (
        <Reach {...route} />
      )}
    </main>
  )
}

type Pose = ReturnType<typeof currentPose>
function ReachOverlay({ pose }: { pose: Pose }) {
  const { sample: s } = pose
  const { estimate, rest, shift } = displacement(pose)
  const [x, y] = s.target_px
  const [fx, fy] = s.fingertip
  const [tx, ty] = s.eye
  const rows = [0, 0.5, 1].map((v) => [shelf(0, v), shelf(1, v)])
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="act-overlay" aria-hidden="true">
      <g stroke="#fff" fill="none" strokeWidth="1.8" opacity=".8">
        <polygon points={[rows[0][0], rows[0][1], rows[2][1], rows[2][0]].join(' ')} />
        <polyline points={rows[1].join(' ')} strokeDasharray="10 6" />
      </g>
      {[0.25, 0.75].map((v, i) => {
        const [ax, ay] = shelf(0.94, v)
        return (
          <g key={v} transform={`translate(${ax}, ${ay})`}>
            <rect x="-28" y="-21" width="56" height="42" rx="9" fill="#0b152adf" />
            <text y="8" textAnchor="middle" fill="#fff" fontSize="23" fontWeight="670">
              {i ? 'B1' : 'A1'}
            </text>
          </g>
        )
      })}
      <g stroke="#15283d" strokeWidth="7" opacity=".84">
        <line x1={tx} y1={ty} x2={x} y2={y} />
      </g>
      <g stroke="#78fbed" strokeWidth="4.5">
        <line x1={tx} y1={ty} x2={x} y2={y} />
        <circle cx={tx} cy={ty} r="5" fill="#052825" />
        <circle cx={x} cy={y} r="13" fill="#063833" />
        <circle cx={x} cy={y} r="3" fill="#78fbed" />
      </g>
      {estimate && rest && !!shift && (
        <g strokeWidth={3.5} stroke="white" fill="none">
          <polyline points={[rest, estimate].join(' ')} strokeDasharray="9 7" />
          <rect x={rest[0] - 11} y={rest[1] - 11} width="22" height="22" rx="4" fill="#20315266" />
        </g>
      )}
      <circle cx={fx} cy={fy} r="19" stroke="#111729b3" strokeWidth="8" fill="none" />
      <circle cx={fx} cy={fy} r="19" stroke="#ffb544" strokeWidth="5" fill="none" />
      {estimate && (
        <rect
          x={estimate[0] - 10}
          y={estimate[1] - 10}
          width="20"
          height="20"
          rx="4"
          stroke="#fff"
          strokeWidth={4}
          fill="#224ef2"
        />
      )}
    </svg>
  )
}

function ReachPhoto({ pose, markers, zoom }: { pose: Pose; markers: boolean; zoom: boolean }) {
  const { sample, look, hand } = pose
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  return (
    <div className="act-photo" data-zoom={zoom}>
      <img
        src={asset('/api/interactions/' + sample.file)}
        alt={`Simulated shopper looking at the ${look} row, ${hand === 'rest' ? 'arms at rest' : 'hand extended toward the ' + hand + ' row'}.`}
        onLoad={() => setState('ready')}
        onError={() => setState('failed')}
      />
      {state === 'ready' ? (
        markers && <ReachOverlay pose={pose} />
      ) : (
        <span role="status">
          {state === 'loading' ? 'Loading scene…' : 'Scene unavailable. Reload the complete build.'}
        </span>
      )}
    </div>
  )
}

function PointNote({ pose }: { pose: Pose }) {
  const { hand, look, sample, reference } = pose
  const { shift, finger } = displacement(pose)
  if (hand === 'rest')
    return (
      <p>
        <strong>Baseline pose.</strong>{' '}
        {sample.point
          ? 'The blue square marks the local gaze estimate.'
          : 'The local model withheld a point.'}{' '}
        Move the hand to either row. The eyes and head stay fixed.
      </p>
    )
  if (!sample.point)
    return (
      <p>
        <strong>No local point.</strong> The local model abstained with the hand at rest and with the
        hand raised. The scripted gaze stays on the {look} row.
      </p>
    )
  if (!reference.point)
    return (
      <p>
        <strong>Unknown → {sample.local}.</strong> The local model only returned a point once the hand
        reached the lower row. There is no baseline point to measure a shift from.
      </p>
    )
  if (!shift)
    return (
      <p>
        <strong>Same estimated point.</strong> The local model held the exact same position as at rest,
        even though the hand reached toward the other row.
      </p>
    )
  return (
    <p>
      <strong>{Math.round(shift)} px shift, same row.</strong> The estimate moved from the white square
      to within {finger?.toFixed(1)} px of the fingertip. The eyes and head stayed fixed.
    </p>
  )
}

function Reach({ query, replaceView }: ActionRoute) {
  const pose = currentPose(query)
  const { look, hand, sample } = pose
  const [markers, showMarkers] = useState(true)
  const [zoom, setZoom] = useState(false)
  const move = (next: Look, arm: HandPose) => replaceView(selectedPose(next, arm))
  return (
    <>
      <div className="act-main">
        <figure className="panel act-stage">
          <header className="act-row">
            <h2>Does a reach shift the estimate?</h2>
            <div className="inline act-tools">
              <button className="btn small" aria-pressed={zoom} onClick={() => setZoom(!zoom)}>
                <ZoomIn />
                Close-up
              </button>
              <button className="btn small" aria-pressed={markers} onClick={() => showMarkers(!markers)}>
                <ScanLine />
                Guides
              </button>
            </div>
          </header>
          <ReachPhoto key={sample.file} pose={pose} markers={markers} zoom={zoom} />
          <figcaption className="act-traces">
            <span>
              <i className="act-ray" />
              Scripted gaze
            </span>
            <span>
              <i className="act-finger" />
              Fingertip
            </span>
            <span>
              <i className="act-point" />
              Gaze-LLE{sample.point ? '' : ' · unknown'}
            </span>
            <span className="act-size mono">1280 × 720</span>
          </figcaption>
        </figure>
        <aside className="panel act-controls">
          <div>
            <div className="act-row">
              <h2>Change the pose</h2>
              <span className="badge">Synthetic</span>
            </div>
            <p>Choose where she looks, then move her hand.</p>
          </div>
          <div>
            <h3 className="inline">
              <Eye />
              Head and eyes
            </h3>
            <div role="group" aria-label="Head and eyes" className="act-segments">
              {looks.map((value) => (
                <button key={value} aria-pressed={value === look} onClick={() => move(value, hand)}>
                  {labels[value]} <span>· {value === 'upper' ? 'A1' : 'B1'}</span>
                </button>
              ))}
            </div>
          </div>
          <div>
            <h3 className="inline">
              <Hand />
              Hand position
            </h3>
            <div role="group" aria-label="Hand position" className="act-segments">
              {hands.map((value) => (
                <button key={value} aria-pressed={value === hand} onClick={() => move(look, value)}>
                  {labels[value]}
                </button>
              ))}
            </div>
          </div>
          <div aria-live="polite" aria-atomic="true" className="act-readings">
            <div className="act-row">
              <h3>Astra</h3>
              <small>Saved joint answer</small>
            </div>
            <dl>
              <div>
                <dt>Look</dt>
                <dd>{rowLabel(sample.joint.look)}</dd>
              </div>
              <div>
                <dt>Hand</dt>
                <dd>{rowLabel(sample.joint.hand)}</dd>
              </div>
              <div>
                <dt>Contact</dt>
                <dd>{rowLabel(sample.joint.contact)}</dd>
              </div>
            </dl>
            <p>
              {sample.gap === null
                ? 'Both arms are at rest. The model reports no contact.'
                : 'Measured straight out from the front of the pack, the fingertip is 8 cm away. The camera angle hides the gap.'}
            </p>
            <div className="act-note">
              <div className="act-row">
                <h3>Gaze-LLE</h3>
                <b>{rowLabel(sample.local)}</b>
              </div>
              <PointNote pose={pose} />
            </div>
          </div>
        </aside>
      </div>
      <ProofTable pose={pose} move={move} />
    </>
  )
}

function ProofTable({ pose, move }: { pose: Pose; move: (look: Look, arm: HandPose) => void }) {
  const choose = (look: Look, arm: HandPose) => {
    move(look, arm)
    document.querySelector<HTMLElement>('.act-controls button')?.focus({ preventScroll: true })
    document.querySelector('.act-main')?.scrollIntoView({ block: 'start' })
  }
  return (
    <section className="panel act-proof">
      <div className="act-row">
        <div>
          <h2>All six poses</h2>
          <p>Choose a pose to see its frame. Each row shows the first answer from each reader.</p>
        </div>
        <button className="btn" onClick={() => downloadJson(reachStudy, 'Sightline-reach.json')}>
          <Download />
          Results JSON
        </button>
      </div>
      <div className="act-scroll" tabIndex={0} role="region" aria-label="All pose results">
        <table>
          <thead>
            <tr>
              <th colSpan={2}>Script</th>
              <th>Gaze-LLE</th>
              <th>Astra · gaze only</th>
              <th colSpan={3}>Astra · joint prompt</th>
            </tr>
            <tr>
              <th>Look</th>
              <th>Hand</th>
              <th>Look</th>
              <th>Look</th>
              <th>Look</th>
              <th>Hand</th>
              <th>Contact</th>
            </tr>
          </thead>
          <tbody>
            {poses.map((s) => (
              <tr key={s.file} data-selected={s === pose.sample}>
                <th scope="row">
                  <button
                    className="text-btn"
                    aria-current={s === pose.sample ? 'true' : undefined}
                    aria-label={'Show ' + s.look + ' gaze, hand ' + s.aim}
                    onClick={() => choose(s.look as Look, s.aim as HandPose)}
                  >
                    {rowLabel(s.target)} <ArrowRight />
                  </button>
                </th>
                <td>{rowLabel(s.hand)}</td>
                {[s.local, s.original, s.joint.look, s.joint.hand, s.joint.contact].map((value, i) => (
                  <td key={i} className={value === 'unknown' ? 'muted' : ''}>
                    {rowLabel(value)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="act-cards">
        {poses.map((s) => (
          <div className="act-card" key={s.file} data-selected={s === pose.sample}>
            <button
              className="text-btn"
              aria-current={s === pose.sample ? 'true' : undefined}
              onClick={() => choose(s.look as Look, s.aim as HandPose)}
            >
              {rowLabel(s.target)} gaze · {s.aim === 'rest' ? 'hand at rest' : 'hand ' + s.aim}
              <ArrowRight />
            </button>
            <dl>
              <div>
                <dt>Gaze-LLE</dt>
                <dd>{rowLabel(s.local)}</dd>
              </div>
              <div>
                <dt>Astra · gaze only</dt>
                <dd>{rowLabel(s.original)}</dd>
              </div>
              <div>
                <dt>Astra · joint</dt>
                <dd>
                  {rowLabel(s.joint.look)} gaze, {'hand ' + rowLabel(s.joint.hand).toLowerCase()}
                </dd>
              </div>
              <div>
                <dt>Contact</dt>
                <dd>{rowLabel(s.joint.contact)}</dd>
              </div>
            </dl>
          </div>
        ))}
      </div>
      <div className="act-summary">
        <p>
          <strong>Six of six gaze rows.</strong> Both Astra prompts followed the scripted look in all six
          scenes, including both conflicting reaches. The joint prompt also got all six hand positions
          right. Gaze-LLE got four rows right and abstained twice.
        </p>
        <p>
          <strong>Zero actual touches.</strong> Astra left contact unknown on all four extensions and
          reported clear separation twice at rest. These poses cannot tell us whether Astra would catch
          real contact.
        </p>
      </div>
      <details>
        <summary>How we ran this test</summary>
        <p>
          One rendered actor and a fixed camera. Both pupils and the head aim at a package. Our line
          follows the nearer eye to the shelf plane. The two head poses differ by{' '}
          {reachStudy.geometry.head_separation_deg.toFixed(1)}°. Within a set of three, the head and eyes
          stay fixed. Moving the arm can also change the light.
        </p>
        <p>
          Two separate GPT-6.3 Astra readers in Codex saw the same marked pixels for each pose, with a
          head box, two shelf rows and no answer overlays. The local ViT-B/14 model received the original
          pixels and the same geometry. A square shows a point only when it passes the local model’s
          threshold. All pixel distances use the original image size.
        </p>
        <p>
          This exercise tests large, deliberate head movements. It gives no estimate of real shopper
          accuracy, intent or sales.
        </p>
      </details>
    </section>
  )
}
