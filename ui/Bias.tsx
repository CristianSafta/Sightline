import { useState } from 'react'
import { ChevronDown, Download, MousePointerClick } from 'lucide-react'
import { downloadJson } from './portable'
import retail from '../docs/page-retail.json'
import { shelfHeat } from './shelfHeat'
import { percent } from './utils'

const methods = {
  astra: 'Astra · Codex',
  gaze: 'Gaze-LLE',
  page: 'PaGE',
  cascade: 'Gaze-LLE with Astra fallback',
  agreement: 'Astra and Gaze-LLE agree',
} as const
type Method = keyof typeof methods
type Pair = {
  answered: number
  astra_correct: number
  gaze_correct: number
  difference_ci: [number, number] | null
  both_correct: number
  agreement: number
}
type Archived = Exclude<Method, 'page'>
type MethodCounts = Record<Archived, number>
type FalseCalls = MethodCounts & { total: number; difference_ci: [number, number] | null }
type Counts = Record<Archived | 'reference', number[]> & { labels: string[] }
type JointResolution = { answered: number; astra: number[]; gaze: number[] }
type Sheet = {
  joint_resolution: JointResolution
  joint_on_resolution: JointResolution
  images: number
  joint: Pair
  joint_on: Pair
  agreement: { zone_calls: number; on_correct: number }
  totals: { zone: Counts; column: Counts }
  confusion: { zone: Record<Archived, number[][]> }
  by_camera: { camera: number; false_shelf: FalseCalls }[]
  false_shelf: FalseCalls
}
export type Diagnostics = Record<'pilot' | 'extension' | 'full', Sheet>
const definitions: Record<Method, string> = {
  astra: 'Astra saw each photograph with a shopper marked and a grid drawn over the shelf.',
  gaze: 'The local model received a photograph and head box. It can withhold weak predictions.',
  page: 'PaGE used the same head box and shelf grid as Gaze-LLE. Weak estimates stay unassigned.',
  cascade: 'In this simulation, Astra fills only those samples where Gaze-LLE withheld its answer.',
  agreement:
    'This simulation keeps a label only when both methods gave the same answer. All other cases become unknown.',
}
const sign = (n: number) => (n > 0 ? '+' : '') + n
const rate = (count: number, base: number) => percent(base ? count / base : null, 1)
const label = (key: string) => (key === 'off' ? 'Off shelf' : key === 'unknown' ? 'Unknown' : key)

function Shelf({
  title,
  values,
  names,
  selected,
  choose,
  max,
}: {
  title: string
  values: number[]
  names: string[]
  selected: number
  choose: (i: number) => void
  max: number
}) {
  return (
    <div className="bias-shelf">
      <div className="section-top">
        <h3>{title}</h3>
        <span>{values.slice(0, 6).reduce((n, v) => n + v, 0)} on shelf</span>
      </div>
      <div className="bias-cells">
        {values.slice(0, 6).map((count, i) => (
          <button
            key={i}
            aria-label={title + ' ' + names[i] + ', ' + count + ' photos'}
            aria-pressed={selected === i}
            onClick={() => choose(i)}
            style={shelfHeat(count / max)}
          >
            <span>{names[i]}</span> <b>{count}</b>
          </button>
        ))}
      </div>
      <div className="bias-rest">
        <span>
          Off shelf <b>{values[6]}</b>
        </span>
        <span>
          Unknown <b>{values[7]}</b>
        </span>
      </div>
    </div>
  )
}

export function Bias({ report }: { report: Diagnostics }) {
  const [method, change] = useState<Method>('astra')
  const [selected, choose] = useState(1)
  const data = report.full
  const cols = { ...data.totals.column, page: retail.bias.totals.column.page }
  const cells = { ...data.totals.zone, page: retail.bias.totals.zone.page }
  const matrix = method === 'page' ? retail.bias.confusion.zone.page : data.confusion.zone[method]
  const predicted = cells[method],
    truth = cells.reference
  const max = Math.max(1, ...predicted.slice(0, 6), ...truth.slice(0, 6))
  const correct = matrix[selected][selected]
  const called = predicted[selected],
    actual = truth[selected]
  const name = cells.labels[selected]
  const falseCounts = data.by_camera.map((view) => ({
    ...view.false_shelf,
    page: retail.bias.false_by_camera.find((c) => c.camera === view.camera)!.page,
  }))
  const interval = data.false_shelf.difference_ci
  const peak = Math.max(...cols.reference.slice(0, 3), ...cols[method].slice(0, 3))
  return (
    <div className="bias">
      <section className="panel">
        <div className="section-top wrap">
          <div>
            <h2>Does the shelf tally hold up?</h2>
            <p>
              Each photo counts once. Both maps use the same scale, including cases the model missed.
            </p>
          </div>
          <label className="select-box">
            <select
              aria-label="Estimation method"
              value={method}
              onChange={(e) => change(e.target.value as Method)}
            >
              {(Object.keys(methods) as Method[]).map((key) => (
                <option value={key} key={key}>
                  {methods[key]}
                </option>
              ))}
            </select>
            <ChevronDown />
          </label>
        </div>
        <div className="bias-shelves">
          <Shelf
            title="Reference targets"
            values={truth}
            names={cells.labels}
            {...{ selected, choose, max }}
          />
          <Shelf
            title={methods[method]}
            values={predicted}
            names={cells.labels}
            {...{ selected, choose, max }}
          />
        </div>
        <div className="pairing-info">
          <MousePointerClick />
          <p>
            Choose a zone to trace its totals. {definitions[method]} These are counts from instructed
            looks, so they cannot measure shopper preference.
          </p>
        </div>
      </section>
      <div className="benchmark-lead">
        <section className="panel trace-panel" aria-live="polite">
          <div className="section-top wrap">
            <h2>Where did the {name} count come from?</h2>
            <span className="badge">{sign(called - actual)} vs reference</span>
          </div>
          <p>
            Of {called} predictions for {name}, {correct} were right. The method missed{' '}
            {actual - correct} of {actual} actual targets here.
          </p>
          <div className="count-grid">
            <div className="count-row">
              <span>Reference</span>
              <span>Assigned to {name}</span>
              <span>Share</span>
            </div>
            {matrix.slice(0, 7).map((row, i) => (
              <div className={'count-row ' + (i === selected ? 'own-zone' : '')} key={i}>
                <span>{label(cells.labels[i])}</span>
                <span>{row[selected]}</span>
                <span>{rate(row[selected], called)}</span>
              </div>
            ))}
          </div>
        </section>
        <section className="panel bias-columns">
          <h2>Column totals</h2>
          <p>
            Small errors in opposite directions can cancel in the overall tally. Compare each part of the
            shelf.
          </p>
          <div className="legend">
            <span>
              <i />
              Reference
            </span>
            <span>
              <i />
              Estimate
            </span>
          </div>
          <div className="column-chart">
            {['Left', 'Middle', 'Right'].map((column, i) => (
              <div key={column}>
                <h3>{column}</h3>
                <span>{sign(cols[method][i] - cols.reference[i])}</span>
                {[cols.reference[i], cols[method][i]].map((value, j) => (
                  <div key={j}>
                    <span style={{ width: percent(value / peak, 2) }} />
                    <b>{value}</b>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </section>
      </div>
      <div className="benchmark-lead">
        <section className="panel method-note">
          <h2>Can agreement act as a filter?</h2>
          <p>
            Astra and Gaze-LLE agreed on a cell or a target outside the bay {data.joint.agreement} times.
            They were wrong on {data.joint.agreement - data.joint.both_correct} of those photographs.
          </p>
          <p>
            They named the same shelf zone in {data.agreement.zone_calls} cases and got{' '}
            {data.agreement.on_correct} of {data.agreement.zone_calls} right. Agreement still leaves room
            for shared mistakes.
          </p>
          <button
            className="text-btn"
            onClick={() => downloadJson({ ...report, page: retail.bias }, 'shelf-diagnostics.json')}
          >
            Download diagnostics <Download />
          </button>
        </section>
        <section className="panel method-note">
          <h2>False assignments by camera</h2>
          <p>
            False shelf assignments across {data.false_shelf.total} off-shelf targets, split by view.
          </p>
          <div className="count-grid">
            <div className="count-row">
              <span>View</span>
              <span>Astra</span>
              <span>Gaze-LLE</span>
              <span>PaGE</span>
            </div>
            {falseCounts.map((v, i) => (
              <div key={i} className="count-row">
                <span>Camera {data.by_camera[i].camera}</span>
                <span>
                  {v.astra} / {v.total}
                </span>
                <span>
                  {v.gaze} / {v.total}
                </span>
                <span>
                  {v.page} / {v.total}
                </span>
              </div>
            ))}
          </div>
          {interval && (
            <p>
              The overall difference between Astra and Gaze-LLE has a 95% interval from{' '}
              {(interval[0] * 100).toFixed(1)} to {(interval[1] * 100).toFixed(1)} percentage points.
            </p>
          )}
        </section>
      </div>
      <p className="tiny">
        Exploratory analysis of the same {data.images} GOO-Real images. The two camera views also differ
        in subject position and target mix.
      </p>
    </div>
  )
}
