import { useState } from 'react'
import { ArrowRight, Download, ExternalLink } from 'lucide-react'
import data from '../docs/virtual-shelf.json'
import { downloadJson } from './portable'
import './virtualShelf.css'

type Point = (typeof data.settings)[number]
type Rule = keyof Point['methods']
const entries = data.settings.filter((p) => p.minimum_ms === 100).sort((a, b) => b.lead_ms - a.lead_ms)
const rules = [
  ['last', 'Last look', '#164fe0', ''],
  ['most', 'Most time', '#a45c11', '7 3'],
  ['first', 'First look', '#784799', '2 3'],
] as const
const fmt = (n: number) => n.toLocaleString('en-US')
const pct = (v: number) => (100 * v).toFixed(1)
const base = (p: Point, answered: boolean) => (answered ? p.answered : p.n)
const share = (p: Point, k: Rule, answered: boolean) => p.methods[k].matches / base(p, answered)
const x = (p: Point) => 100 - p.lead_ms / 10
const when = (p: Point) => (p.lead_ms ? fmt(p.lead_ms) + ' ms before pickup' : 'Just before pickup')

function Plot({
  point,
  answered,
  choose,
}: {
  point: Point
  answered: boolean
  choose: (p: Point) => void
}) {
  const y = (p: Point, k: Rule) => 100 - 100 * share(p, k, answered)
  return (
    <div className="vs-plot">
      {[100, 75, 50, 25, 0].map((value) => (
        <div key={value} className="vs-mark" style={{ top: 100 - value + '%' }}>
          <span>{value}%</span>
        </div>
      ))}
      <div className="vs-rule" style={{ left: x(point) + '%' }} />
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        {rules.map(([k, , color, dash]) => (
          <polyline
            key={k}
            stroke={color}
            fill="none"
            strokeWidth="2.5"
            strokeDasharray={dash}
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
            points={entries.map((p) => x(p) + ',' + y(p, k)).join(' ')}
          />
        ))}
      </svg>
      {entries.map((p) => (
        <button
          type="button"
          key={p.lead_ms}
          style={{ left: x(p) + '%' }}
          aria-pressed={point === p}
          aria-label={when(p)}
          onClick={() => choose(p)}
        >
          {rules.map(([k, , color]) => (
            <i key={k} style={{ top: y(p, k) + '%', background: color }} />
          ))}
          <span>{p.lead_ms}</span>
        </button>
      ))}
    </div>
  )
}

function Differences({ p }: { p: Point }) {
  const d = p.paired.first_last
  const total = p.answered - d.agree
  const delta = (p.methods.last.matches - p.methods.first.matches) / p.n
  const segments = [
    [d.left_only, 'First right'],
    [d.right_only, 'Last right'],
    [d.disagree_wrong, 'Both wrong'],
  ] as const
  return (
    <div className="vs-pairs" aria-live="polite">
      <div>
        <div className="sh-kicker">Different objects · {when(p)}</div>
        <h3>First and last differed {fmt(total)} times</h3>
        <div className="vs-band" aria-hidden="true">
          {segments.map(([v, k]) => (
            <i key={k} style={{ width: (100 * v) / total + '%' }} />
          ))}
        </div>
        <dl>
          {segments.map(([v, k]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{fmt(v)}</dd>
            </div>
          ))}
        </dl>
        <p>
          They agreed on {fmt(d.agree)} objects. Both were wrong {fmt(d.agree - d.agree_right)} times.
        </p>
      </div>
      <div>
        <div className="sh-kicker">Last minus first · All {fmt(p.n)} pickups</div>
        <h3>+{pct(delta)} percentage points</h3>
        <p>
          The last look matched more often for {d.by_person.higher} of {p.people} people. Resampling
          whole people gave a 95% interval of {pct(d.ci[0])} to {pct(d.ci[1])} points for the difference.
        </p>
        <p>
          In a camera view, a reaching hand might give the row away before the grip. A correct answer
          alone cannot show that a model read the eyes.
        </p>
      </div>
    </div>
  )
}

export function VirtualShelf() {
  const [p, choose] = useState(entries.find((p) => p.lead_ms === 250)!)
  const [answered, filter] = useState(false)
  const count = base(p, answered)
  return (
    <section className="se-block vs-study">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">
            Virtual shelf · {p.people} people · Eye tracker and hand controller
          </div>
          <h2>Which look goes with the pickup?</h2>
          <p>
            People sorted 16 objects by shape and colour. Stop the eye tracker early and see which object
            matches the next pickup. We know the pickup time. No AI estimated these looks.
          </p>
        </div>
        <button
          className="btn small-btn"
          onClick={() => downloadJson(data, 'Sightline-virtual-shelf.json')}
        >
          <Download />
          Study data
        </button>
      </div>
      <div className="sh-sheet se-article">
        <div className="se-controls">
          <b>Share matching the object picked up</b>
          <div className="sh-choices">
            <button aria-pressed={!answered} onClick={() => filter(false)}>
              All pickups
            </button>
            <button aria-pressed={answered} onClick={() => filter(true)}>
              Answered only
            </button>
          </div>
        </div>
        <div className="vs-grid">
          <div>
            <div className="vs-keys">
              {rules.map(([k, name, color, dash]) => (
                <span key={k}>
                  <svg width="22" height="4" aria-hidden="true">
                    <path
                      d="M2 2 H20"
                      stroke={color}
                      strokeDasharray={dash}
                      strokeLinecap="round"
                      strokeWidth="2.5"
                    />
                  </svg>
                  {name}
                </span>
              ))}
            </div>
            <Plot point={p} answered={answered} choose={choose} />
            <div className="vs-caption">Choose a cutoff in milliseconds before pickup</div>
          </div>
          <div className="vs-read" aria-live="polite">
            <div className="sh-kicker">{p.lead_ms === 250 ? 'Planned comparison' : 'Timing check'}</div>
            <h3>{when(p)}</h3>
            <table aria-label={'Matches across ' + fmt(count) + ' pickups'}>
              <thead>
                <tr>
                  <th scope="col">Rule</th>
                  <th scope="col">Matches</th>
                  <th scope="col">Of {fmt(count)}</th>
                </tr>
              </thead>
              <tbody>
                {rules.map(([k, name, color]) => (
                  <tr key={k}>
                    <th scope="row">{name}</th>
                    <td>{fmt(p.methods[k].matches)}</td>
                    <td style={{ color }}>{pct(share(p, k, answered))}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              All three rules answered {fmt(p.answered)} of {fmt(p.n)} ({pct(p.answered / p.n)}%).{' '}
              {fmt(p.n - p.answered)} pickups had no stable look
              {answered ? ' and are excluded.' : ' and count as misses.'}
            </p>
          </div>
        </div>
        <Differences p={p} />
        <a href="#/shopper?view=readings&clip=A-reachB&part=late" className="text-btn">
          Compare Astra’s two readings in the same visit <ArrowRight size={15} />
        </a>
        <details className="sh-detail">
          <summary>How we counted looks and tested the timing</summary>
          <p>
            Start at trial onset or the previous release. Stop strictly before the chosen cutoff. A
            stable look needs 100 ms on the same object, with gaps of at most 50 ms. “Most time” adds the
            duration of separate stable looks at the same object.
          </p>
          <p>
            Reassigning the last looks within each trial while keeping their object counts would give{' '}
            {p.methods.last.expected.toFixed(1)} matches on average at this cutoff. The lines connect
            four measured cutoffs. They do not represent continuous estimates.
          </p>
          <p>
            We kept repeated pickups and same-cell moves. We excluded one trial with unmatched controller
            events. The authors used different exclusions for their research. Our counts describe virtual
            sorting and cannot tell us what people buy.
          </p>
        </details>
        <p className="ec-credit">
          Our analysis of Keshava et al. (2024), PLOS Computational Biology.{' '}
          <a
            className="text-btn"
            href="https://doi.org/10.1371/journal.pcbi.1012529"
            target="_blank"
            rel="noreferrer"
          >
            Paper <ExternalLink size={13} />
          </a>
          {' · '}
          <a className="text-btn" href="https://osf.io/gq6aj/" target="_blank" rel="noreferrer">
            Source tables <ExternalLink size={13} />
          </a>
        </p>
      </div>
    </section>
  )
}
