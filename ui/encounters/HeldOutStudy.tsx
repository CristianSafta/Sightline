import { ChartNoAxesCombined } from 'lucide-react'
import { useState } from 'react'
import data from '../../docs/shopbench-heldout.json'
import audit from '../../docs/benchmark-audit.json'

const methods = [
  ['page', 'PaGE'],
  ['gazelle', 'Gaze-LLE'],
  ['center', 'Image center'],
] as const
const views = {
  test: 'All eligible moments',
  distinct_openings: 'Distinct first looks',
  development: 'Development set',
}
const percent = (n: number) => (n * 100).toFixed(1) + '%'
const counts = (a: number, b: number) => a.toLocaleString('en-US') + ' / ' + b.toLocaleString('en-US')

export function HeldOutStudy() {
  const [view, setView] = useState<keyof typeof views>('test')
  const [slice, setSlice] = useState('test')
  const scores =
    view === 'test' && slice !== 'test' ? data.tags[slice as keyof typeof data.tags] : data[view]
  const paired = data.paired.page
  const { contact, tracker, triage } = audit.checks
  const adaptive = contact['astra-video']
  const [low, high] = paired.ci95
  return (
    <article className="sl-card sl-trial sl-trial-field sl-heldout">
      <div className="sl-kicker">
        <ChartNoAxesCombined />
        ShopBench v1.2 · Held-out test
      </div>
      <h2>How well does gaze estimation transfer to new shoppers?</h2>
      <p>
        Each of {data.shoppers} new synthetic shoppers performed the same 24 scenarios. Across{' '}
        {data.cases} videos, PaGE hit {percent(data.test.page.hit_rate)} of eligible moments and Gaze-LLE
        hit {percent(data.test.gazelle.hit_rate)}. The gap was {(paired.delta * 100).toFixed(1)}{' '}
        percentage points, with a 95% shopper bootstrap interval of {(low * 100).toFixed(1)} to{' '}
        {(high * 100).toFixed(1)} points.
      </p>
      <div className="sl-heldout-filters">
        <label>
          Comparison
          <select
            aria-label="Local gaze comparison"
            value={view}
            onChange={(e) => {
              setView(e.target.value as keyof typeof views)
              setSlice('test')
            }}
          >
            {Object.entries(views).map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </label>
        {view === 'test' && (
          <label>
            Scenes
            <select
              aria-label="Held-out scenes"
              value={slice}
              onChange={(e) => setSlice(e.target.value)}
            >
              <option value="test">All videos</option>
              {Object.keys(data.tags).map((key) => (
                <option key={key} value={key}>
                  {key.replaceAll('_', ' ')}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <table className="sl-outcomes" aria-label="Local gaze accuracy">
        <thead>
          <tr>
            <th scope="col">Method</th>
            <th scope="col">Hits / eligible</th>
            <th scope="col">Hit rate</th>
            <th scope="col">Unclear</th>
          </tr>
        </thead>
        <tbody>
          {methods.map(([key, name]) => {
            const row = scores[key]
            return (
              <tr key={key}>
                <th scope="row">{name}</th>
                <td>{counts(row.hits, row.eligible)}</td>
                <td>{percent(row.hit_rate)}</td>
                <td>{row.unclear}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="sl-limit" aria-live="polite">
        {view === 'distinct_openings'
          ? 'Each shared opening counts once. We checked the decoded first frame and the estimates for both endings.'
          : view === 'development'
            ? 'The six development shoppers contributed 144 videos. These are the updated v1.2 scenes. The original local study below uses v1.'
            : `This selection includes ${scores.page.assessed} videos with 12 samples each. We excluded ${scores.page.ignored} masked moments. Scene tags can overlap.`}{' '}
        A hit requires a point within 5% of the image diagonal or a correct offscreen call. Unclear
        answers count as misses. Local models estimate gaze only.
      </p>
      <details className="sl-timing">
        <summary>How scoring changes the results across benchmarks</summary>
        <p>
          <strong>ShopBench touch.</strong> Astra was asked for contact. The clock starts at completed
          grip. In the archived adaptive run, {adaptive.between_surface_and_grip} of {adaptive.touches}{' '}
          touch times fell between the first mesh crossing and grip, and {adaptive.before_surface} came
          even earlier. Starting at the crossing would raise fully timed visits from{' '}
          {adaptive.published_timed} to {adaptive.surface_timed} of {adaptive.visits}. The official
          result stays unchanged.
        </p>
        <p>
          <strong>Retail Gaze tracking.</strong> The tracker found the right head box{' '}
          {counts(tracker.hits, tracker.returned)} times when it returned a box, or{' '}
          {counts(tracker.hits, tracker.all)} across every scored frame.
        </p>
        <p>
          <strong>MERL review.</strong> The filter kept {triage.kept} of {triage.available} available
          gestures. There were {triage.eligible} eligible gestures in the original footage. Most were
          already missing before the filter ran.
        </p>
      </details>
    </article>
  )
}
