import { useState } from 'react'
import { Download, ExternalLink } from 'lucide-react'
import data from '../docs/delayed-check.json'
import { downloadJson } from './portable'
import './afterPickup.css'

const main = data.total.primary
const pct = (n: number, d: number) => ((100 * n) / d).toFixed(1) + '%'
type Spot = typeof main.spot
type Mode = 'primary' | 'time' | 'radius'

const changes: [Mode, string][] = [
  ['primary', 'One minute'],
  ['time', 'Vary delay'],
  ['radius', 'Vary radius'],
]
const counts = [
  ['original', 'Original present'],
  ['other_only', 'Other objects only'],
  ['empty', 'Empty'],
] as const
const settings: Record<Mode, [string, Spot][]> = {
  primary: [['10 cm', main.spot]],
  time: Object.entries(data.common_delays).map(([delay, r]) => [delay + ' s', r.spot]),
  radius: Object.entries(data.common_radii).map(([radius, r]) => [radius + ' cm', r.spot]),
}

export function AfterPickup() {
  const [mode, setMode] = useState<Mode>('primary')
  const [index, select] = useState(0)
  const rows = settings[mode]
  const [label, s] = rows[index]
  const present = s.original + s.other_only
  const description = mode === 'time' ? 'at ' + label + ' · 10 cm' : 'at 60 s · ' + label
  return (
    <section className="se-block ap-study">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">MoGaze · Seven people · Tracked objects</div>
          <h2>The spot filled up. Did the same object come back?</h2>
          <p>
            People moved tableware between two shelves and a table on cue. We checked the old spot a
            minute later. Object trackers let us distinguish the original item from another one nearby.
          </p>
        </div>
        <button
          className="btn small-btn"
          onClick={() => downloadJson(data, 'Sightline-after-pickup.json')}
        >
          <Download />
          Study data
        </button>
      </div>
      <article className="sh-sheet se-article">
        <div className="se-controls">
          <b>What was near the original spot?</b>
          <div className="sh-choices" role="group" aria-label="Shelf check">
            {changes.map(([value, name]) => (
              <button
                key={value}
                aria-pressed={value === mode}
                onClick={() => {
                  setMode(value)
                  select(value === 'primary' ? 0 : value === 'time' ? 2 : 1)
                }}
              >
                {name}
              </button>
            ))}
          </div>
        </div>
        <div className="ap-grid">
          <div>
            <h3>
              {mode === 'primary'
                ? 'Within 10 cm after 60 seconds'
                : mode === 'time'
                  ? 'Same 10 cm radius, different delays'
                  : 'Same 60 second delay, different radii'}
            </h3>
            <div className="ap-legend">
              {counts.map(([key, name]) => (
                <span key={key}>
                  <i className={'ap-' + key} />
                  {name}
                </span>
              ))}
            </div>
            {rows.map(([title, r], i) => {
              const bar = (
                <span aria-hidden="true" className="ap-bar">
                  {counts.map(([key]) => (
                    <i
                      key={key}
                      className={'ap-' + key}
                      style={{ width: (100 * r[key]) / r.paired + '%' }}
                    />
                  ))}
                </span>
              )
              return mode === 'primary' ? (
                <div key={title}>{bar}</div>
              ) : (
                <button
                  key={title}
                  className="ap-line"
                  aria-pressed={i === index}
                  onClick={() => select(i)}
                  aria-label={
                    title +
                    ' · ' +
                    r.original +
                    ' original, ' +
                    r.other_only +
                    ' other only, ' +
                    r.empty +
                    ' empty'
                  }
                >
                  <b>{title}</b>
                  {bar}
                  <span>{r.other_only} other</span>
                </button>
              )
            })}
            <dl aria-live="polite">
              {counts.map(([key, name]) => (
                <div key={key}>
                  <dt>{name}</dt>
                  <dd>
                    {s[key]} <small>{pct(s[key], s.paired)}</small>
                  </dd>
                </div>
              ))}
            </dl>
            <p>
              {mode === 'primary'
                ? s.paired +
                  ' readable checks from ' +
                  main.departures +
                  ' shelf departures. We excluded ' +
                  (main.departures - s.paired) +
                  ' checks with missing time or objects in motion.'
                : 'Each bar uses the same ' +
                  s.paired +
                  ' departures, readable at every ' +
                  (mode === 'time' ? 'delay' : 'radius') +
                  '. Select a bar to see the counts.'}
            </p>
          </div>
          <aside aria-live="polite">
            <span className="sh-kicker">Occupied {description}</span>
            <h3>
              <b>
                {s.original} of {present}
              </b>{' '}
              included the original
            </h3>
            <p>
              Only different objects were present in <strong>{s.other_only}</strong> checks. In{' '}
              {s.other_away} of those, the original was on a different shelf or table.
            </p>
          </aside>
        </div>
        <div className="ap-note">
          <b>Why keep the object ID?</b> A filled spot alone cannot confirm a return. In these household
          tasks, {main.new_instruction} of {main.observed} one-minute checks crossed a new instruction.
          Shopper behaviour could differ.
        </div>
        <details className="sh-detail">
          <summary>What counted as an occupied spot?</summary>
          <p>
            We used the tracked 3D position on the source shelf before each move to a different fixture.
            At the deadline a stable object's tracked position had to be inside the chosen radius
            relative to the shelf. The original took priority if several objects qualified. A product
            code alone might also match another identical unit.
          </p>
          <p>
            These are repeated observations of tracked objects. No model inferred identity from an image.
            At one minute we lost {main.clipped} checks to short recordings, {main.locations.moving} to
            motion of the original item and {main.blocked} to other objects crossing the spot.
          </p>
          <p>
            <a
              className="text-btn"
              href="https://arxiv.org/abs/2011.11552"
              target="_blank"
              rel="noreferrer"
            >
              Kratzer et al., MoGaze <ExternalLink />
            </a>{' '}
            ·{' '}
            <a className="text-btn" href={data.source} target="_blank" rel="noreferrer">
              Original dataset <ExternalLink />
            </a>
          </p>
        </details>
      </article>
    </section>
  )
}
