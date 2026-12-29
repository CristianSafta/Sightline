import { useState } from 'react'
import { ArrowRight, Check, Minus, Plus } from 'lucide-react'
import type { View } from './products'
import { scanBudget } from './scanBudgetData'
import './scanBudget.css'

const titles = { shift: 'Shifted shelf', centre: 'Centred shelf', phone: 'Phone photos' }

export function ScanBudget({
  view,
  move,
}: {
  view: View
  move: (value: Partial<View>, focus?: boolean) => void
}) {
  const [budget, setBudget] = useState(12)
  const set = view.set === 'phone' ? 'phone' : view.mode
  const { checks, total, found, errors, random, tie, split, splitErrors } = scanBudget(set, budget)
  return (
    <section className="panel scan-budget" aria-label="Spot check experiment">
      <div className="act-row">
        <div>
          <h2>Which mistakes would spot checks catch?</h2>
          <p>
            {titles[set]} · Replay the {total} matches Astra accepted. Reveal publisher labels, lowest
            support first.
          </p>
        </div>
        <a className="btn" href="#/actions?study=packs">
          Check a pack <ArrowRight />
        </a>
      </div>
      <div className="scan-compare">
        <div className="scan-control">
          <div className="act-row">
            <label htmlFor="scan-count">Independent checks</label>
            <b>
              {checks} / {total}
            </b>
          </div>
          <div className="scan-range">
            <button
              className="icon"
              aria-label="One fewer check"
              disabled={!checks}
              onClick={() => setBudget(checks - 1)}
            >
              <Minus />
            </button>
            <input
              id="scan-count"
              type="range"
              min={0}
              max={total}
              value={checks}
              onChange={(event) => setBudget(event.currentTarget.valueAsNumber)}
            />
            <button
              className="icon"
              aria-label="One more check"
              disabled={checks === total}
              onClick={() => setBudget(checks + 1)}
            >
              <Plus />
            </button>
          </div>
        </div>
        <div className="scan-outcome">
          <div className="act-row" aria-live="polite" aria-atomic="true">
            <h3>
              Mistakes found · {found} of {errors.length}
            </h3>
            <p>Random checks average {Number(random.toFixed(2))}.</p>
          </div>
          <div className="scan-mistakes" role="group" aria-label="Open a mistaken match">
            {errors.map(({ n, step, support, checked }) => (
              <button
                key={n}
                data-checked={checked}
                aria-current={view.n === n ? 'true' : undefined}
                aria-label={
                  'Open picture ' +
                  n +
                  ' · ' +
                  (checked ? 'Found' : 'Unchecked') +
                  ' · Check ' +
                  step +
                  ' · Support ' +
                  support
                }
                onClick={() => move({ n }, true)}
              >
                <b>
                  {checked ? <Check /> : <span />} Picture {n}
                </b>
                <span>
                  Check {step} · {support}/100
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="scan-note" data-tie={!!tie} role="status">
        {tie ? (
          <span>
            <b>
              {tie.size} tied at {tie.support}/100.
            </b>{' '}
            Check {tie.slots} in picture order.{' '}
            {tie.low !== tie.high
              ? 'Depending on the tie order, checks could find ' +
                tie.low +
                '–' +
                tie.high +
                ' mistakes in total.'
              : 'The total stays at ' + tie.low + ' in any tie order.'}
          </span>
        ) : (
          <span>Equal scores go in picture order. No tie crosses this cutoff.</span>
        )}
      </div>
      <details>
        <summary>What if staff only check disagreements?</summary>
        <p>
          At least one local reader disagreed with Astra’s best guess in {split} cases. Checking those
          would leave {errors.length - splitErrors}{' '}
          {errors.length - splitErrors === 1 ? 'mistake' : 'mistakes'} unchecked. The comparison includes
          guesses the {set === 'phone' ? 'two' : 'three'} local visual readers withheld.
        </p>
        <p>
          This exploratory replay assumes every check reveals the dataset label. Random checks draw from
          the same accepted matches without replacement. No one scanned the pictured products. A field
          trial should also sample agreements and deferrals.
        </p>
      </details>
    </section>
  )
}
