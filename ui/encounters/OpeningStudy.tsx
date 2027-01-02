import { exampleAsset } from './data'
import { useState } from 'react'
import audit from '../../docs/shopbench-openings.json'
import dense from '../../docs/shopbench-dense.json'

const poses = [
  ['rest', 'At rest', 'shopbench-rest.webp', 'The shopper’s hand is below both drinks'],
  ['same', 'Grips apple', 'shopbench-same.webp', 'The shopper grips the upper green apple bottle'],
  ['other', 'Grips orange', 'shopbench-other.webp', 'The shopper grips the lower orange can'],
] as const

const { example, methods, checks, pairs, redirect } = audit
const before = dense.phases.before_motion
type Pose = (typeof poses)[number][0]

function Marker({ point, kind }: { point: number[]; kind: string }) {
  return (
    <i
      aria-hidden="true"
      className={kind}
      style={{ left: point[0] * 100 + '%', top: point[1] * 100 + '%' }}
    />
  )
}

function ArmControl() {
  const [pose, setPose] = useState<Pose>('rest')
  const [page, setPage] = useState(false)
  const [, , src, alt] = poses.find(([id]) => id === pose)!
  const id = page ? (`page_${pose}` as const) : pose
  const p = example.poses[id]
  const row = pairs[id]
  const offscreen = p.state === 'away'
  const decision = offscreen ? 'Called offscreen' : p.distance_px <= audit.radius_px ? 'Hit' : 'Miss'
  return (
    <section aria-label="Controlled arm comparison" className="sl-arm">
      <div className="sl-bench-line">
        <h3>Same look, different grip</h3>
        <div role="group" className="sl-modes" aria-label="Control model">
          <button aria-pressed={!page} onClick={() => setPage(false)}>
            Gaze-LLE
          </button>
          <button aria-pressed={page} onClick={() => setPage(true)}>
            PaGE
          </button>
        </div>
      </div>
      <figure>
        <div className="sl-arm-stage">
          <img
            loading="lazy"
            src={exampleAsset(src)}
            alt={alt + '. The gaze stays on the upper apple bottle.'}
            width="960"
            height="540"
          />
          <Marker kind="sl-aim-ring" point={example.target} />
          <Marker kind={'sl-peak-dot' + (offscreen ? ' sl-suppressed' : '')} point={p.point} />
        </div>
        <figcaption aria-live="polite">
          <span>
            <i className="sl-aim-ring" />
            Scripted aim
          </span>
          <span>
            <i className={'sl-peak-dot' + (offscreen ? ' sl-suppressed' : '')} />
            {offscreen ? 'Withheld peak' : 'Model point'}
          </span>
          <strong>
            {decision} · {Math.round(p.distance_px)} px
          </strong>
        </figcaption>
      </figure>
      <div className="sl-modes sl-arm-poses" role="group" aria-label="Arm position">
        {poses.map(([id, label]) => (
          <button key={id} aria-pressed={pose === id} onClick={() => setPose(id)}>
            {label}
          </button>
        ))}
      </div>
      <p aria-live="polite">
        Across {row.n} two-drink scenes with this arm position, {page ? 'PaGE' : 'Gaze-LLE'} hit the
        target <b>{row.hits} times</b>.{' '}
        {pose === 'other' ? (
          <>
            It pointed at the held drink {row.other} times and called {row.away} offscreen.
          </>
        ) : (
          <>The shopper’s eyes, head and camera stayed fixed as we moved the arm.</>
        )}
      </p>
      <p className="sl-limit">
        These are separately rendered stills. The ring marks the intended look. The dot shows the
        strongest point even when the model withholds it.
      </p>
    </section>
  )
}

export function OpeningStudy() {
  return (
    <>
      <div className="sl-video-study-grid">
        <section>
          <h3>Why did Gaze-LLE miss every first look?</h3>
          <p>
            The {audit.visits} visits have {audit.unique} distinct opening frames. Every shopper starts
            by looking at a drink. Each opening counts once.
          </p>
          <table className="sl-outcomes" aria-label="Distinct opening frames">
            <thead>
              <tr>
                <th scope="col">First frame</th>
                <th scope="col">PaGE</th>
                <th scope="col">Gaze-LLE</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Within {Math.round(audit.radius_px)} px</th>
                <td>
                  {methods.page.hits} / {audit.unique}
                </td>
                <td>
                  {methods.gpu.hits} / {audit.unique}
                </td>
              </tr>
              <tr>
                <th scope="row">Called offscreen</th>
                <td>{methods.page.away}</td>
                <td>{methods.gpu.away}</td>
              </tr>
              <tr>
                <th scope="row">Point too far away</th>
                <td>{methods.page.mapped - methods.page.hits}</td>
                <td>{methods.gpu.mapped - methods.gpu.hits}</td>
              </tr>
              <tr>
                <th scope="row">Multiple possible heads</th>
                <td>{audit.multiple}</td>
                <td>{audit.multiple}</td>
              </tr>
            </tbody>
          </table>
          <p>
            All {checks.mapped_below} points Gaze-LLE reported were below the target, by a median of{' '}
            {Math.round(checks.median_drop_px)} pixels. A further {checks.hidden_hits} peaks were close
            enough, but the model called each one offscreen.
          </p>
          <p className="sl-limit">
            Lowering the offscreen cutoff alone would recover zero hits. Even the strongest of those{' '}
            {checks.hidden_hits} combined scores was {checks.hidden_max_score.toFixed(3)}, below the
            app’s {checks.score_threshold} minimum.
          </p>
          <p>
            <b>The miss persisted before the reach.</b> Across {before.samples.toLocaleString('en-US')}{' '}
            frames where the shopper still looked at the first drink, Gaze-LLE scored{' '}
            {before.gazelle.hits} hits and PaGE scored {before.page.hits.toLocaleString('en-US')}.
          </p>
          <p>
            Moving just the arm from rest to the target raised Gaze-LLE from {pairs.rest.hits} to{' '}
            {pairs.same.hits} hits in {pairs.same.n} controlled scenes. Gripping the other drink drew{' '}
            {pairs.other.other} reported points to the wrong shelf.
          </p>
        </section>
        <ArmControl />
      </div>
      <details className="sl-timing">
        <summary>What changed when we moved the hand, eyes or head?</summary>
        <div>
          <section>
            <h3>One change at a time</h3>
            <table className="sl-outcomes" aria-label="Controlled opening hits">
              <thead>
                <tr>
                  <th scope="col">Hits in {pairs.rest.n} scenes</th>
                  <th scope="col">PaGE</th>
                  <th scope="col">Gaze-LLE</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Resting arm</th>
                  <td>{pairs.page_rest.hits}</td>
                  <td>{pairs.rest.hits}</td>
                </tr>
                <tr>
                  <th scope="row">Grip target</th>
                  <td>{pairs.page_same.hits}</td>
                  <td>{pairs.same.hits}</td>
                </tr>
                <tr>
                  <th scope="row">Grip other drink</th>
                  <td>{pairs.page_other.hits}</td>
                  <td>{pairs.other.hits}</td>
                </tr>
                <tr>
                  <th scope="row">Shift eyes only</th>
                  <td>{redirect.page_eyes.hits}</td>
                  <td>{redirect.eyes.hits}</td>
                </tr>
                <tr>
                  <th scope="row">Turn head and eyes</th>
                  <td>{redirect.page_turn.hits}</td>
                  <td>{redirect.turn.hits}</td>
                </tr>
              </tbody>
            </table>
            <p className="sl-limit">
              All five conditions use the same two-product scenes and original detected head boxes. For
              the last two, the arm rests and the target switches shelves. Moving the eyes alone changed
              a median of {audit.median_eye_pixels} pixels in the projected head area.
            </p>
            <h3>Which shelf did the shopper look at?</h3>
            <p>
              On the original two-drink openings, PaGE hit {audit.by_shelf.upper.page_hits} of{' '}
              {audit.by_shelf.upper.n} upper targets and {audit.by_shelf.lower.page_hits} of{' '}
              {audit.by_shelf.lower.n} lower targets. Gaze-LLE called {audit.by_shelf.upper.away} upper
              targets and {audit.by_shelf.lower.away} lower targets offscreen.
            </p>
          </section>
          <section>
            <h3>The hand can draw the estimate away</h3>
            <p>
              When the shopper held the other drink, Gaze-LLE’s strongest point fell near that drink in{' '}
              {pairs.other.raw_other} of {pairs.other.n} scenes. It reported {pairs.other.other} of those
              points. Even in the {audit.identical_head.rest.n} scenes with identical head pixels, it hit
              the intended look {audit.identical_head.same.hits} times with a matching grip and{' '}
              {audit.identical_head.other.hits} times with the opposite grip.
            </p>
            <h3>Checks on the original frames</h3>
            <p>
              The detected head box contained the projected eye in {audit.eye_inside} of {methods.gpu.n}{' '}
              cases. Using the 3D head outline to set the box produced {methods.mesh.hits} hits in{' '}
              {methods.mesh.n} openings. CPU and GPU agreed on all {checks.cpu_state_matches} decisions
              made with a detected head.
            </p>
            <p>
              In {audit.by_shopper.S01.multiple} of the {audit.multiple} ambiguous openings the same
              shopper appeared. Trying just the top-ranked box on all {audit.multiple} gave PaGE{' '}
              {audit.first_box.page_first.hits} hits and Gaze-LLE {audit.first_box.first.hits}. The
              scores above keep the original rule.
            </p>
            <p className="sl-limit">
              The results show sensitivity to the arm and what it covers in these scenes. They cannot
              establish what the models use on real shoppers.
            </p>
          </section>
        </div>
      </details>
    </>
  )
}
