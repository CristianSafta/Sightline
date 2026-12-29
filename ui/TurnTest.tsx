import { useState } from 'react'
import { Download, RotateCcw } from 'lucide-react'
import data from '../docs/elevation-turn.json'
import { turns, type Check, type Scale, type Threshold, type Turn } from './elevationTurns'
import { downloadJson } from './portable'

const groups = [
  ['fixed', 'Same head instruction'],
  ['all', 'Different instructions'],
  ['lm', 'Left and middle'],
  ['mr', 'Middle and right'],
  ['lr', 'Left and right'],
] as const
const checks = [
  ['all', 'All comparisons'],
  ['steady', 'Little camera motion'],
  ['close', 'Similar marker angles'],
  ['both', 'Both checks'],
] as const

type Tally = ReturnType<typeof turns>['changing']
const labels = {
  right: 'Correct',
  wrong: 'Opposite',
  direction: 'Direction',
  below: 'Withheld',
  failed: 'No usable crop',
} as const

function Comparison({ counts, unchanged = false }: { counts: Tally; unchanged?: boolean }) {
  const keys = unchanged
    ? (['direction', 'below', 'failed'] as const)
    : (['right', 'wrong', 'below', 'failed'] as const)
  return (
    <section className="el-result">
      <div className="sh-line">
        <h3>{unchanged ? 'Same marker' : 'Different markers'}</h3>
        <small>{counts.people} people</small>
      </div>
      <p className="el-big">
        <strong>{unchanged ? counts.direction : counts.right}</strong> / {counts.pairs}{' '}
        <span>{unchanged ? 'picked a direction' : 'in the right direction'}</span>
      </p>
      <div className="el-strip" aria-hidden="true">
        {keys.map((k) => (
          <i key={k} data-score={k} style={{ width: (100 * counts[k]) / counts.pairs + '%' }} />
        ))}
      </div>
      <dl className="el-tallies">
        {keys.map((k) => (
          <div key={k}>
            <dt>
              <i data-score={k} />
              {labels[k]}
            </dt>
            <dd>{counts[k]}</dd>
          </div>
        ))}
      </dl>
      <p>
        {unchanged ? (
          <>
            <b>
              {counts.affected} of {counts.people} people
            </b>{' '}
            had at least one apparent change despite the same target.
          </>
        ) : (
          <>
            The nearer marker required a steeper look. The model gave the opposite direction on{' '}
            <b>
              {counts.wrong} of {counts.right + counts.wrong} answered pairs
            </b>
            .
          </>
        )}
      </p>
    </section>
  )
}

export function TurnTest() {
  const [size, resize] = useState<Scale>(1)
  const [cutoff, setCut] = useState<Threshold>(2)
  const [group, choose] = useState<Turn>('all')
  const [check, filter] = useState<Check>('all')
  const { changing, same } = turns(size, cutoff, group, check)
  const fixed = group === 'fixed'
  const short = turns(size, cutoff, 'fixed', 'all').same
  const other = turns(size, cutoff, 'all', 'all').same
  const close = check === 'close' || check === 'both'
  const steady = check === 'steady' || check === 'both'
  const reset = () => {
    resize(1)
    setCut(2)
    choose('all')
    filter('all')
  }
  return (
    <>
      <p>
        Intel’s local model compares two downward angles. It points to the steeper look when their
        difference reaches the cutoff. Ties stay unanswered.{' '}
        {!fixed ? (
          <>
            Try <b>Same head instruction</b> for a shorter control.
          </>
        ) : (
          <>
            Choose <b>Different instructions</b> to test a change of head pose.
          </>
        )}
      </p>
      <div className="el-options">
        <label>
          Head position
          <select
            value={group}
            onChange={(e) => {
              choose(e.target.value as Turn)
              filter('all')
            }}
          >
            {groups.map(([id, text]) => (
              <option key={id} value={id}>
                {text}
              </option>
            ))}
          </select>
        </label>
        <label>
          Extra checks
          <select value={check} disabled={fixed} onChange={(e) => filter(e.target.value as Check)}>
            {checks.map(([id, text]) => (
              <option value={id} key={id}>
                {text}
              </option>
            ))}
          </select>
        </label>
        <label>
          Image size
          <select value={size} onChange={(e) => resize(Number(e.target.value) as Scale)}>
            {data.scales.map((n) => (
              <option key={n} value={n}>
                {1920 / n} × {1080 / n}
              </option>
            ))}
          </select>
        </label>
        <div>
          Cutoff
          <div role="group" aria-label="Angle cutoff" className="sh-choices">
            {([0, 2, 5] as const).map((value) => (
              <button key={value} aria-pressed={value === cutoff} onClick={() => setCut(value)}>
                {value}°
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="el-decisions" aria-live="polite" aria-atomic="true">
        <div className="el-panes">
          <Comparison counts={changing} />
          <Comparison counts={same} unchanged />
        </div>
        <p className="el-insight">
          {fixed ? (
            <>
              The same-marker pictures here are about 1.5 seconds apart. With different head instructions
              across trials, the reader gave{' '}
              <b>
                {other.direction} directions in {other.pairs} pairs
              </b>{' '}
              for an unchanged marker.
            </>
          ) : (
            <>
              Across head positions the pictures come from different recordings. In the short same-marker
              test, just 1.5 seconds apart, this setting gave{' '}
              <b>
                {short.direction} {short.direction === 1 ? 'direction' : 'directions'} in {short.pairs}{' '}
                pairs
              </b>
              .
            </>
          )}
          {steady && (
            <> Both columns require a camera shift of at most 1 mm and a rotation of at most 1°.</>
          )}
          {close && (
            <>
              {' '}
              Only the same-marker column requires a change of at most 1° in marker elevation, measured
              in both world and camera coordinates.
            </>
          )}
        </p>
        {size !== 1 && (
          <p className="el-scale">
            Of {changing.kept + changing.lost} correct at full size,{' '}
            <b>{changing.kept} stayed correct</b> and {changing.lost} did not. Another {changing.gained}{' '}
            became correct.
          </p>
        )}
      </div>
      <div className="sh-line">
        <button className="text-btn" onClick={reset}>
          <RotateCcw size={15} /> Reset controls
        </button>
        <button
          className="btn small-btn"
          onClick={() => downloadJson(data, 'Sightline-gaze-turns.json')}
        >
          <Download />
          All 800 comparisons
        </button>
      </div>
      <details className="sh-detail">
        <summary>What does a direction tell us?</summary>
        <p>
          Two different angle estimates can arise while someone is facing the same marker. Head movement
          changes the eye position. Lighting, actual eye movement and the model can also affect the
          result. We lack independent measurements of eye rotation. A direction alone cannot establish
          that a shopper switched products.
        </p>
        <p>
          We used 400 frames. The 50 short controls used two extra frames per person within one trial.
          Each of the other 300 frames appears in several pairs. More pairs do not add people. The
          original photos are 1920 × 1080. Smaller images average square blocks before face detection.
        </p>
        <p>
          “Withheld” includes ties and estimates closer than the selected cutoff. “No usable crop” means
          at least one expanded face region crossed the edge of the picture. Every pair stays in its
          group.
        </p>
        <p>
          We ran the{' '}
          <a
            href="https://docs.openvino.ai/2023.3/omz_models_model_gaze_estimation_adas_0002.html"
            target="_blank"
            rel="noreferrer"
          >
            Intel gaze model
          </a>{' '}
          on the original camera images with supplied head boxes. No Astra readings enter these
          comparisons.
        </p>
      </details>
    </>
  )
}
