import { useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { stressRanking, type Allocation } from './allocation'
import { percent } from './utils'
import './ranking.css'

function name(z: Allocation) {
  return z.id + (z.name && z.name !== z.id ? ' · ' + z.name : '')
}

const status = {
  holds: 'The lead survives all unknowns',
  changes: 'Unknowns could change the leader',
  ties: 'Unknowns could erase the lead',
  tied: 'The top zones are tied',
}
export function Ranking({
  zones,
  unknown,
  unit,
}: {
  zones: Allocation[]
  unknown: number
  unit: 'ms' | 'photos'
}) {
  const [selected, select] = useState<string>()
  const state = stressRanking(zones, unknown, selected)
  if (!state) return null
  const { first, other, others, possible, outcome } = state
  const scale = Math.max(first.value, possible)
  const format = (n: number) =>
    unit === 'ms'
      ? (n / 1000).toLocaleString('en-US', { maximumFractionDigits: 3 }) + 's'
      : n + (n === 1 ? ' photo' : ' photos')
  const sentence =
    outcome === 'ties'
      ? 'would tie'
      : outcome === 'overtakes'
        ? 'would move ahead of'
        : 'would still trail'
  return (
    <details className="ranking">
      <summary>
        <span>{status[state.status]}</span>
        <ChevronDown size={17} />
      </summary>
      <div className="ranking-body">
        <label>
          Assign {format(unknown)} of unknowns to
          <select
            aria-label="Give unknowns to another zone"
            value={other.id}
            onChange={(e) => select(e.target.value)}
          >
            {others.map((z) => (
              <option value={z.id} key={z.id}>
                {name(z)}
              </option>
            ))}
          </select>
        </label>
        <div aria-live="polite">
          <div className="rank-what">
            <span>{name(first)}</span>
            <b>{format(first.value)}</b>
          </div>
          <div className="rank-projection" aria-hidden="true">
            <span style={{ width: percent(first.value / scale, 4) }} />
          </div>
          <div className="rank-what">
            <span>{name(other)}</span>
            <b>
              {format(other.value)} → {format(possible)}
            </b>
          </div>
          <div className="rank-projection" aria-hidden="true">
            <span style={{ width: percent(other.value / scale, 4) }} />
            <i style={{ width: percent(unknown / scale, 4) }} />
          </div>
          <p>
            With all unknowns added to {other.id}, it {sentence} {first.id}. Stripes show the
            hypothetical addition.
          </p>
        </div>
        <small>
          All existing assignments stay fixed. This checks only missing evidence. Errors in accepted
          estimates could also change the result. Saved totals stay unchanged.
        </small>
      </div>
    </details>
  )
}
