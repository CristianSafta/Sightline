import { useState } from 'react'
import { Download } from 'lucide-react'
import routing from '../docs/elevation-routing.json'
import { downloadJson } from './portable'

const rules = [
  ['intel2', 'Intel at 2°', 'Keep the local direction only when the estimated gap is at least 2°.'],
  [
    'fill',
    'Fill unclear pairs',
    'Start with Intel at 2°. Ask Astra whenever that rule gives no direction, including unusable crops.',
  ],
  [
    'small',
    'Check small gaps',
    'Keep Intel at 2°. Below 2°, accept the direction only when Astra agrees. Leave unusable crops unresolved.',
  ],
  [
    'strong',
    'Check large gaps',
    'Ask Astra only when Intel gives a direction at 2°. Keep agreements and withhold the rest.',
  ],
  [
    'agree',
    'Require agreement',
    'Ask Astra for every local direction, even below 2°. Keep only agreements.',
  ],
  [
    'intel',
    'Intel without a cutoff',
    'Use every available local direction, including small differences.',
  ],
  ['astra', 'Astra on every pair', 'Use the original uncovered answer from Astra alone.'],
] as const

type Rule = (typeof rules)[number][0]
const reference = routing.rules.intel2

function Line({ name, value }: { name: string; value: typeof reference }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td>{value.all.right}</td>
      <td>{value.all.wrong}</td>
      <td>{value.all.unclear}</td>
      <td>{value.all.requests}</td>
    </tr>
  )
}

export function SecondReading() {
  const [rule, choose] = useState<Rule>('fill')
  const current = routing.rules[rule]
  const { all, same } = current
  return (
    <details className="sh-detail el-second">
      <summary>When would a second opinion help?</summary>
      <div className="el-decision">
        <div>
          <label className="el-select">
            Which pairs go to Astra?
            <select value={rule} onChange={(e) => choose(e.target.value as Rule)}>
              {rules.map(([id, title]) => (
                <option key={id} value={id}>
                  {title}
                </option>
              ))}
            </select>
          </label>
          <p>{rules.find(([id]) => id === rule)![2]}</p>
        </div>
        <div aria-live="polite">
          <table>
            <caption>All {all.pairs} marker changes · Calls to Astra</caption>
            <thead>
              <tr>
                <th scope="col">Rule</th>
                <th scope="col">Right</th>
                <th scope="col">Opposite</th>
                <th scope="col">Unclear</th>
                <th scope="col">Calls</th>
              </tr>
            </thead>
            <tbody>
              <Line name="Intel 2°" value={reference} />
              {rule !== 'intel2' && <Line name="Selected" value={current} />}
            </tbody>
          </table>
          <p>
            {rule !== 'intel2' && (
              <>
                This rule adds{' '}
                <b>
                  {all.gained} correct {all.gained === 1 ? 'answer' : 'answers'}
                </b>{' '}
                and loses <b>{all.lost}</b> of the {reference.all.right} that Intel got right at 2°.{' '}
              </>
            )}
            On the <b>{same.pairs} same-marker controls</b>, this rule would call Astra {same.requests}{' '}
            times and pick a side on {same.direction} {same.direction === 1 ? 'pair' : 'pairs'}.
          </p>
        </div>
      </div>
      <div className="sh-line">
        <p>
          Replay of all 200 comparisons, regardless of filters. No new requests. Each short control keeps
          the same marker and head instruction. A turn can change the result.
        </p>
        <button
          className="btn small-btn"
          onClick={() => downloadJson(routing, 'Sightline-second-opinion.json')}
        >
          <Download /> Seven rules
        </button>
      </div>
    </details>
  )
}
