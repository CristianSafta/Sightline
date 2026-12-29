import { useState } from 'react'
import { ArrowRight, Download } from 'lucide-react'
import observations from '../docs/turn-pairs.json'
import intervals from '../docs/turn-pairs-intervals.json'
import intel from '../docs/elevation-turn.json'
import { downloadJson } from './portable'
import { paired, type Block, type EdgeCount, type Reader, mainReaders, detailReaders } from './turnPairs'
import './pairTest.css'

const names: Record<Reader, string> = {
  visible: 'Astra · original',
  eyes: 'Astra · eyes covered',
  lower: 'Astra · lower face covered',
  quarter: 'Astra · quarter detail',
  eighth: 'Astra · eighth detail',
  intel2: 'Intel · 2° cutoff',
  intel0: 'Intel · 0° cutoff',
  intel5: 'Intel · 5° cutoff',
  quarter2: 'Intel · 2° at quarter size',
  eighth2: 'Intel · 2° at eighth size',
  head: 'Measured head tilt',
}
const rows: Block[] = observations.rows
const reduced = rows.filter((r) => r.answers.eyes !== undefined)
type Span = { lower: number; upper: number }
function range(s: Span) {
  return (100 * s.lower).toFixed(1) + '–' + (100 * s.upper).toFixed(1) + '%'
}
function Edge({
  name,
  counts,
  n,
  control = false,
}: {
  name: string
  counts: EdgeCount
  n: number
  control?: boolean
}) {
  const keys = control
    ? (['direction', 'below', 'failed'] as const)
    : (['right', 'wrong', 'below', 'failed'] as const)
  return (
    <div className="pt-edge">
      <div>
        <b>{name}</b>
        <span>
          {control ? counts.direction : counts.right} / {n}
        </span>
      </div>
      <div className="el-strip" aria-hidden="true">
        {keys.map((k) => (
          <i key={k} data-score={k} style={{ width: (100 * counts[k]) / n + '%' }} />
        ))}
      </div>
      <small>
        {control
          ? counts.earlier + ' earlier · ' + counts.later + ' later'
          : counts.right + ' correct · ' + counts.wrong + ' opposite'}
        {' · '}
        {counts.below} unclear{' · '}
        {counts.failed} failed
      </small>
    </div>
  )
}

export function PairTest() {
  const [detail, selectSample] = useState(false)
  const [method, selectReader] = useState<Reader>('visible')
  const choices: readonly Reader[] = detail ? detailReaders : mainReaders
  const reader = choices.includes(method) ? method : 'visible'
  const c = paired(detail ? reduced : rows, reader)
  const stats: Partial<Record<Reader, typeof intervals.all.visible>> = detail
    ? intervals.detail
    : intervals.all
  const ci = stats[reader]!
  const flip = reader === 'visible' ? (detail ? 'eyes' : 'intel2') : 'visible'
  const select = (value: boolean) => {
    selectSample(value)
    selectReader('visible')
  }
  return (
    <>
      <p>
        Each set uses four photos of one person. They face two ways and look at each marker in each pose.
        Can a reader find the steeper look when the near marker comes first <b>and</b> when it comes
        second?
      </p>
      <div className="pt-controls">
        <div className="sh-choices" role="group" aria-label="Photo sample">
          <button aria-pressed={!detail} onClick={() => select(false)}>
            All 150 sets
          </button>
          <button aria-pressed={detail} onClick={() => select(true)}>
            24 detail checks
          </button>
        </div>
        <label className="el-select">
          Reader and input
          <select value={reader} onChange={(e) => selectReader(e.target.value as Reader)}>
            {choices.map((s) => (
              <option key={s} value={s}>
                {names[s]}
              </option>
            ))}
          </select>
        </label>
        <button className="text-btn" onClick={() => selectReader(flip)}>
          {flip === 'visible' ? 'Show original' : detail ? 'Cover eyes' : 'Compare with Intel'}
          <ArrowRight size={15} />
        </button>
      </div>
      <div className="pt-report" aria-live="polite">
        <div className="el-panes">
          <section className="el-result">
            <h3>Different markers</h3>
            <p className="el-big">
              <strong>{c.both}</strong> / {c.n} <span>sets correct both ways</span>
            </p>
            <Edge name="Far → Near" counts={c.toNear} n={c.n} />
            <Edge name="Near → Far" counts={c.toFar} n={c.n} />
            <p>
              {c.correct} correct and {c.opposite} opposite answers in {2 * c.n} comparisons. Always
              picking the later picture gets one per set right.
            </p>
          </section>
          <section className="el-result">
            <h3>Same marker</h3>
            <p className="el-big">
              <strong>{c.direction}</strong> / {c.n * 2} <span>pairs with a direction</span>
            </p>
            <Edge name="Far → Far" counts={c.far} n={c.n} control />
            <Edge name="Near → Near" counts={c.near} n={c.n} control />
            <p>
              At least one directional answer for {c.affected} of {c.people} people. Head motion can
              alter the angle even with the same target.
            </p>
          </section>
        </div>
        <p className="el-scale">
          <b>
            {c.strict} of {c.n} sets
          </b>{' '}
          got both changes right and withheld both answers on unchanged markers. A failed reading never
          counts as withholding. A directional answer alone can’t establish a switch of products.
        </p>
      </div>
      <details className="sh-detail">
        <summary>What did the readers see?</summary>
        <p>
          The two pictures in a comparison share a crop around the head. Astra saw each comparison on its
          own and could choose left, right or unclear. Near and far refer to the instructed targets. No
          eye tracker verified fixation. The pictures came from separate recordings. The arrows show
          recording order, with no video of a continuous turn.
        </p>
        <p>
          We reused the same 300 photographs as in Compare readers. Each one appears in a change and a
          control in its set. Both targets occur first and second equally often. The time gap is still
          usually longer when the near marker comes second.
        </p>
        <p>
          For 24 of the sets, one per person, we also covered part of the face or averaged 4 × 4 or 8 × 8
          pixel squares. Astra saw crops at constant display size. Intel used full frames with head boxes
          and repeated its own processing at each resolution. It withheld ties and differences below the
          cutoff. Measured head tilt uses motion capture. That reader gets extra information and only
          compares downward head angles.
        </p>
      </details>
      <details className="sh-detail">
        <summary>How precise are these numbers?</summary>
        <p>
          For {names[reader]} on {c.people} people, the 95% ranges are <b>{range(ci.both)}</b> for sets
          correct both ways, <b>{range(ci.direction)}</b> for directional answers on unchanged pairs and{' '}
          <b>{range(ci.strict)}</b> for sets meeting the stricter test above.
        </p>
        <p>
          We resampled people 20,000 times with replacement, keeping all their pictures together. These
          ranges describe variation within this study. They can collapse to a point if every participant
          has the same result. They tell us little about a new store or camera.
        </p>
      </details>
      <div className="sh-line">
        <p>50 people · 300 photos · 984 isolated readings</p>
        <button
          className="btn small-btn"
          onClick={() => downloadJson({ observations, intervals, intel }, 'Sightline-head-turns.json')}
        >
          <Download />
          All 984 readings
        </button>
      </div>
    </>
  )
}
