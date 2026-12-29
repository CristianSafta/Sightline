import { Scissors } from 'lucide-react'
import { spaced } from './trackVideo'

export function fitWindow(first: number, last: number, n: number) {
  if (
    !Number.isInteger(first) ||
    !Number.isInteger(last) ||
    !Number.isInteger(n) ||
    first < 0 ||
    last >= n ||
    last - first < 4
  )
    throw Error('The review window needs five different samples.')
  return spaced(last - first + 1).map((i) => first + i)
}

export function VisitWindow({
  samples,
  indices,
  change,
}: {
  samples: { actualSeconds: number }[]
  indices: number[]
  change: (v: number[], edge: 0 | 4) => void
}) {
  const first = indices[0],
    last = indices[4],
    max = samples.length - 1
  const label = (i: number) => samples[i].actualSeconds.toFixed(2) + ' s'
  const shorter = first > 0 || last < max
  function move(edge: 0 | 4, to: number) {
    const a = edge === 0 ? Math.max(0, Math.min(to, last - 4)) : first
    const b = edge === 4 ? Math.min(max, Math.max(to, first + 4)) : last
    change(fitWindow(a, b, max + 1), edge)
  }
  return (
    <details className="vw-window">
      <summary>
        <Scissors size={15} /> Trim around one gesture
        <small className="mono">
          {label(first)} – {label(last)}
        </small>
      </summary>
      <p>
        Leave about half a second before the reach and after the hand comes back. Moving either end
        spaces all five pictures evenly inside the cut. Adjust individual pictures afterwards.
      </p>
      <div className="vw-track" aria-hidden="true">
        <span style={{ left: (100 * first) / max + '%', right: 100 * (1 - last / max) + '%' }} />
        {indices.map((i) => (
          <i key={i} style={{ left: (100 * i) / max + '%' }} />
        ))}
      </div>
      {([0, 4] as const).map((edge) => (
        <label key={edge}>
          {edge === 0 ? 'Start' : 'End'}
          <input
            type="range"
            min={edge === 0 ? 0 : first + 4}
            max={edge === 0 ? last - 4 : max}
            step="1"
            value={indices[edge]}
            aria-label={edge === 0 ? 'Trim start' : 'Trim end'}
            aria-valuetext={label(indices[edge])}
            onChange={(e) => move(edge, Number(e.target.value))}
          />
          <span className="mono">{label(indices[edge])}</span>
        </label>
      ))}
      <div className="sh-line">
        <button className="text-btn" disabled={!shorter} onClick={() => change(spaced(max + 1), 0)}>
          Restore full length
        </button>
        <small>
          {(samples[last].actualSeconds - samples[first].actualSeconds).toFixed(2)} s selected
        </small>
      </div>
      <small>The original video stays unchanged. The three presets use the full clip.</small>
      <details className="vw-reason">
        <summary>Why trim?</summary>
        <p>
          In staged MERL footage, even spacing showed both parts of the gesture in 128 of 138 cases with
          half a second on each side. With 2.5 seconds on each side it showed both in 11 cases. Allow
          more time if the first look or return falls outside the cut.
        </p>
      </details>
    </details>
  )
}
