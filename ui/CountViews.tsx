import { useState } from 'react'
import { ArrowRight, EyeOff, Route, SlidersHorizontal } from 'lucide-react'
import { type Count, items, reaches } from './visitReport'
import { itemsByReach, reviewLooks, type LookReview } from './lookReview'
import './lookReview.css'

function lead(r: LookReview) {
  if (!r.paired) return r.unclear ? 'No clear look and reach pairs' : 'No visits to compare'
  if (!r.margin) return 'The recorded counts are tied'
  return r.margin > 0 ? 'More reaches matched the first look' : 'More reaches went to the other row'
}

export function vulnerability(r: LookReview) {
  if (!r.paired) return 'Try ignoring first looks to see what the hand and item reveal.'
  if (r.toLoseLead === null) return 'Neither row pattern leads among visits with two clear answers.'
  if (!r.toLoseLead) return 'Resolving unclear visits could erase this lead.'
  if (r.toLoseLead === 1)
    return (
      'One changed first look could erase this lead' +
      (r.unclear ? ' once unclear visits are resolved.' : '.')
    )
  return (
    'It would take at least ' +
    r.toLoseLead +
    ' changed first looks to erase this lead, even allowing for unclear visits.'
  )
}

function outcome(r: LookReview) {
  if (r.low.margin > 0) return 'Same row still leads in every case.'
  if (r.high.margin < 0) return 'Crossed rows still lead in every case.'
  if (!r.low.margin && !r.high.margin) return 'The counts remain tied.'
  if (r.low.margin === 0 || r.high.margin === 0) return 'A tie is possible. The lead cannot reverse.'
  return r.canTie
    ? 'Either pattern could lead. A tie is also possible.'
    : 'Either pattern could lead. A tie is impossible with these counts.'
}

function PatternBar({
  label,
  row,
  note,
}: {
  label: string
  row: { same: number; crossed: number }
  note: string
}) {
  const n = row.same + row.crossed
  return (
    <div className="lr-bar">
      <div>
        <span>{label}</span>
        <b>
          {row.same} same <i>·</i> {row.crossed} crossed
        </b>
      </div>
      <div className="lr-track" aria-hidden="true">
        {n > 0 && (
          <>
            <span style={{ width: (row.same / n) * 100 + '%' }} />
            <span style={{ width: (row.crossed / n) * 100 + '%' }} />
          </>
        )}
      </div>
      <small>{note}</small>
    </div>
  )
}
function Looks({ counts, onIgnore, split }: { counts: Count[]; onIgnore: () => void; split: boolean }) {
  const [k, choose] = useState(0)
  const r = reviewLooks(counts, k)
  const changes = (w: LookReview['low']) =>
    [
      w.flips ? w.flips + (w.flips === 1 ? ' look changed' : ' looks changed') : 'Looks kept',
      w.resolved ? w.resolved + ' unclear filled in' : null,
    ]
      .filter(Boolean)
      .join(' · ')
  return (
    <section className="lr-check" aria-label="Check for first look errors">
      <div>
        <div className="sh-kicker">
          {r.total} {r.total === 1 ? 'visit' : 'visits'} · Full report
        </div>
        <h3>{lead(r)}</h3>
        <p>{vulnerability(r)}</p>
        {r.paired > 0 && (
          <>
            <label className="lr-allow">
              <span>
                First looks allowed to switch rows <b>{r.budget}</b>
              </span>
              <input
                aria-label="First looks allowed to switch rows"
                type="range"
                min={0}
                max={r.paired}
                value={r.budget}
                onChange={(e) => choose(Number(e.target.value))}
              />
            </label>
            <div className="lr-presets">
              <button className="btn small-btn" aria-pressed={k === 0} onClick={() => choose(0)}>
                Keep all
              </button>
              <button className="btn small-btn" aria-pressed={k === 1} onClick={() => choose(1)}>
                Change one look
              </button>
            </div>
          </>
        )}
        <p>
          {r.unclear > 0 && (
            <>
              {r.unclear} unclear {r.unclear === 1 ? 'visit could' : 'visits could'} count either
              way.{' '}
            </>
          )}
          {r.setAside > 0 && <>{r.setAside} set aside for a look elsewhere or no visible reach. </>}
          {r.paired > 0 &&
            'Keep each known reach fixed. Try changing the shopper’s recorded first look.'}
        </p>
        <button className="text-btn" onClick={onIgnore}>
          See reaches and item outcomes <ArrowRight size={15} />
        </button>
      </div>
      <div className="lr-results" aria-live="polite">
        <div className="lr-key">
          <span>Same row</span>
          <span>Crossed rows</span>
        </div>
        <PatternBar
          label="Recorded"
          row={r}
          note={
            r.paired
              ? 'Look and reach recorded for ' + r.paired + (r.paired === 1 ? ' visit' : ' visits')
              : 'No clear pairs to compare'
          }
        />
        {r.paired + r.unclear > 0 && (
          <>
            <div className="lr-hypothesis">Possible outcomes</div>
            {(r.unclear > 0 || r.budget > 0) && (
              <>
                <PatternBar label="Fewest matches" row={r.low} note={changes(r.low)} />
                <PatternBar label="Most matches" row={r.high} note={changes(r.high)} />
              </>
            )}
            <strong>{outcome(r)}</strong>
          </>
        )}
      </div>
      <small className="lr-foot">
        Hypothetical changes leave your report untouched. A popular row can produce many matches by
        chance.{' '}
        {split
          ? 'Each change affects a single visit. The full set of 14 examples reuses two opening pictures.'
          : 'This check assumes named reaches stay fixed.'}
      </small>
    </section>
  )
}

function Hands({ counts }: { counts: Count[] }) {
  const { rows, totals } = itemsByReach(counts)
  const names = Object.keys(items) as (keyof typeof items)[]
  const returned = rows[0].R + rows[1].R
  return (
    <section className="lr-hands" aria-label="Reach and item outcomes">
      <div>
        <div className="sh-kicker">
          {totals.total} {totals.total === 1 ? 'visit' : 'visits'} · First looks ignored
        </div>
        <h3>What happened after a reach?</h3>
        <p>
          {returned ? (
            <>
              In {returned} {returned === 1 ? 'visit' : 'visits'}, someone reached for a known row and an
              item came out and went back.
            </>
          ) : (
            'No visits combined a reach to a known row with a visible return.'
          )}{' '}
          Timing alone cannot confirm which row the item came from.
        </p>
      </div>
      <div className="lr-matrix">
        <div className="lr-head" aria-hidden="true">
          <span>Reached for</span>
          {names.map((key) => (
            <span key={key}>{items[key]}</span>
          ))}
          <span>Total</span>
        </div>
        {rows.map(({ reach, ...values }) => (
          <div className="lr-row" key={reach} data-empty={values.total === 0}>
            <h4>
              {reaches[reach]}
              <span>
                {values.total} {values.total === 1 ? 'visit' : 'visits'}
              </span>
            </h4>
            <dl>
              {names.map((key) => (
                <div key={key} data-on={values[key] > 0}>
                  <dt>{items[key]}</dt>
                  <dd>{values[key]}</dd>
                </div>
              ))}
              <div>
                <dt>Total</dt>
                <dd>{values.total}</dd>
              </div>
            </dl>
          </div>
        ))}
        <div className="lr-row lr-total">
          <h4>
            All visits<span>{totals.total}</span>
          </h4>
          <dl>
            {names.map((key) => (
              <div key={key}>
                <dt>{items[key]}</dt>
                <dd>{totals[key]}</dd>
              </div>
            ))}
            <div>
              <dt>Total</dt>
              <dd>{totals.total}</dd>
            </div>
          </dl>
        </div>
      </div>
      <small>
        Each visit counts once. Both unclear answers and visits with no visible reach remain in the
        totals.
      </small>
    </section>
  )
}

export function CountViews({
  counts,
  split,
  children,
}: {
  counts: Count[]
  split: boolean
  children: React.ReactNode
}) {
  const [view, show] = useState<'paths' | 'check' | 'hands'>('paths')
  const choices = [
    ['paths', Route, 'Visit paths'],
    ['check', SlidersHorizontal, 'Check first looks'],
    ['hands', EyeOff, 'Ignore first looks'],
  ] as const
  return (
    <>
      <div className="lr-choices" role="group" aria-label="How to explore these counts">
        {choices.map(([id, Icon, label]) => (
          <button type="button" aria-pressed={view === id} key={id} onClick={() => show(id)}>
            <Icon size={15} />
            {label}
          </button>
        ))}
      </div>
      {view === 'paths' ? (
        children
      ) : view === 'check' ? (
        <Looks counts={counts} split={split} onIgnore={() => show('hands')} />
      ) : (
        <Hands counts={counts} />
      )}
    </>
  )
}
