import { useState } from 'react'
import { ArrowRight, Download } from 'lucide-react'
import data from '../docs/elevation.json'
import stats from '../docs/elevation-intervals.json'
import {
  comparePairs,
  contrasts,
  controls,
  filters,
  readers,
  scorePairs,
  selectPairs,
  type Filter,
  type Pair,
  type Reader,
  type Result,
} from './elevation'
import { SecondReading } from './SecondReading'
import { downloadJson } from './portable'

const names: Record<Result, string> = { right: 'Correct', wrong: 'Opposite', below: 'Unclear' }
const outcomes = ['right', 'wrong', 'below'] as const
const readerName = (key: Reader) => readers.find(([id]) => id === key)![1]
const percent = (x: number) => (100 * x).toFixed(1) + '%'

function Markers() {
  return (
    <figure className="el-sketch">
      <svg
        viewBox="0 0 305 124"
        role="img"
        aria-label="Side view. From the same eye, the line to the nearer table marker points more steeply down."
      >
        <path d="M36 23H287" stroke="#bbc8da" strokeWidth="1.3" strokeDasharray="4 4" />
        <path d="M36 23L147 91L253 91Z" fill="#dbe7ff" />
        <path d="M36 23L253 91" stroke="#60718c" strokeWidth="2" strokeDasharray="5 3" />
        <path d="M36 23L147 91" stroke="#2458db" strokeWidth="2.5" />
        <path d="M107 45Q104 54 99 62" fill="none" stroke="#2c5dde" strokeWidth="2" />
        <path d="M7 23Q25 1 43 23Q25 45 7 23Z" stroke="#385373" strokeWidth="2" fill="#fff" />
        <circle cx="29" cy="25" r="6" fill="#223d69" />
        <circle cx="31" cy="23" r="1.7" fill="white" />
        <path d="M84 94H290" stroke="#a0b0c9" strokeWidth="4" strokeLinecap="round" />
        <circle cx="147" cy="90" r="6" fill="#235ae2" stroke="white" strokeWidth="1.5" />
        <circle cx="253" cy="90" r="6" fill="#60718c" stroke="white" strokeWidth="1.5" />
        <g fontSize="13" fontWeight="590" fill="#4a5f79">
          <text x="147" y="114" textAnchor="middle" fill="#1447ba">
            Near · steeper
          </text>
          <text x="253" y="114" textAnchor="middle">
            Far
          </text>
          <text x="286" y="15" textAnchor="end" fontSize="11" fontWeight="520">
            Side view · illustration
          </text>
        </g>
      </svg>
    </figure>
  )
}

function Ranking({ rows }: { rows: Pair[] }) {
  return (
    <div className="el-rank">
      <div className="sh-line">
        <h3>Which direction?</h3>
        <div className="el-key">
          {outcomes.map((k) => (
            <span key={k}>
              <i data-score={k} />
              {names[k]}
            </span>
          ))}
        </div>
      </div>
      <table>
        <caption className="ca-alt">Direction compared with the instructed marker for each pair</caption>
        <thead>
          <tr>
            <th scope="col">Reader</th>
            <th scope="col" className="el-graphic">
              <span className="ca-alt">Share of pairs</span>
            </th>
            {outcomes.map((k) => (
              <th key={k} scope="col">
                {names[k]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {readers.map(([key, title]) => {
            const result = scorePairs(rows, key)
            return (
              <tr key={key}>
                <th scope="row">{title}</th>
                <td className="el-graphic">
                  <div className="el-strip" aria-hidden="true">
                    {outcomes.map((k) => (
                      <i
                        key={k}
                        data-score={k}
                        style={{ width: (100 * result[k]) / rows.length + '%' }}
                      />
                    ))}
                  </div>
                </td>
                {outcomes.map((k) => (
                  <td key={k}>{result[k]}</td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
      <p>
        The first three rows use Astra. Head tilt comes from a sensor. Intel uses the full frames and
        supplied head boxes. If a face crop crossed an image edge, the pair counts as unclear.
      </p>
    </div>
  )
}

function Crossover({ rows }: { rows: Pair[] }) {
  const [index, set] = useState(1)
  const [a, b] = contrasts[index]
  const { matrix, common, lost, gained, neither } = comparePairs(rows, a, b)
  return (
    <div className="el-matrix">
      <div className="sh-line">
        <h3>Same pairs, different answers</h3>
        <label className="el-select">
          <span className="ca-alt">Compare answers</span>
          <select value={index} onChange={(e) => set(Number(e.target.value))}>
            {contrasts.map(([x, y, name], i) => (
              <option key={x + y} value={i}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="el-matrix-body">
        <table>
          <caption>
            Rows show {readerName(a)}. Columns show {readerName(b)}.
          </caption>
          <thead>
            <tr>
              <th scope="col">
                <span className="ca-alt">Outcome</span>
              </th>
              {outcomes.map((k) => (
                <th key={k} scope="col">
                  {names[k]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {outcomes.map((first) => (
              <tr key={first}>
                <th scope="row">{names[first]}</th>
                {outcomes.map((second) => (
                  <td key={second} data-hit={first === 'right' && second === 'right'}>
                    {matrix[first][second]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <div aria-live="polite">
          <ul>
            <li>
              <span>Both correct</span>
              <b>{common}</b>
            </li>
            <li>
              <span>Only {readerName(a)}</span>
              <b>{lost}</b>
            </li>
            <li>
              <span>Only {readerName(b)}</span>
              <b>{gained}</b>
            </li>
            <li>
              <span>Neither correct</span>
              <b>{neither}</b>
            </li>
          </ul>
          <p>
            Of the {common + lost} correct with {readerName(a)}, {matrix.right.wrong} were opposite and{' '}
            {matrix.right.below} unclear with {readerName(b)}.
          </p>
        </div>
      </div>
    </div>
  )
}

function Audits() {
  const q = controls(data.rows)
  return (
    <details className="sh-detail">
      <summary>What if we reverse the pictures or keep the same marker?</summary>
      <div className="el-audits">
        <div>
          <h3>Reverse the order</h3>
          <p>
            Astra picked the same photograph on{' '}
            <b>
              {q.identical} of {q.pairs} pairs
            </b>
            .
            {q.different
              ? ` It switched photographs on ${q.different} pairs.`
              : ' It never switched photographs.'}{' '}
            In {q.one} pairs it said “unclear” once. In {q.both} it said “unclear” twice.
          </p>
          <p>
            It got {q.original} right in the first layout, {q.swapped} in the reversed layout and{' '}
            {q.rightAgain} in both. Each layout went to a fresh session. Ordinary variation can also
            change an answer.
          </p>
        </div>
        <div>
          <h3>Keep the same marker</h3>
          <p>
            Astra picked a side in{' '}
            <b>
              {q.chosen} of {q.pairs} pairs
            </b>
            . It chose the later photo {q.later === 1 ? 'once' : `${q.later} times`}. It said “unclear”{' '}
            {q.pairs - q.chosen} times.
          </p>
          <p>
            These stills were about 1.5 seconds apart in the same recording. People could move. The
            marker’s downward angle changed by less than one degree in every pair.
          </p>
        </div>
      </div>
      <p>Both checks use one example per person across all 50 people, regardless of the filter above.</p>
    </details>
  )
}

function Uncertainty() {
  return (
    <details className="sh-detail">
      <summary>How much did results vary across people?</summary>
      <p>
        These figures always use all 150 pairs. We drew 50 people with replacement 20,000 times, keeping
        each person’s three pairs together. The middle 95% of those results describe variation across
        participants here. They leave out repeat readings, calibration error and differences between
        cameras.
      </p>
      <ul className="el-ranges">
        {readers.map(([key, title]) => {
          const stat = stats.intervals[(key + '.right') as keyof typeof stats.intervals]
          return (
            <li key={key}>
              <span>{title}</span>
              <b>{percent(stat.count / stats.denominator)}</b>
              <span>
                {percent(stat.lower)} to {percent(stat.upper)}
              </span>
            </li>
          )
        })}
      </ul>
    </details>
  )
}

export function MarkerTest({ link }: { link: string }) {
  const [filter, choose] = useState<Filter>('all')
  const rows = selectPairs(data.rows, filter)
  const people = new Set(rows.map((r) => r.group)).size
  const [, , note] = filters.find(([id]) => id === filter)!
  const score = scorePairs(rows, 'visible')
  return (
    <>
      <div className="el-main">
        <div className="el-explain">
          <Markers />
          <p>
            Each pair shows two close views of the same person. Their instructions changed between the
            near and far markers. Astra saw only two matching crops around the head.
          </p>
          <label className="el-select">
            Compare pairs
            <select value={filter} onChange={(e) => choose(e.target.value as Filter)}>
              {filters.map(([id, title]) => (
                <option key={id} value={id}>
                  {title}
                </option>
              ))}
            </select>
          </label>
          <p>{note}</p>
        </div>
        <div className="el-flow">
          <div className="sh-line" aria-live="polite" aria-atomic="true">
            <p className="el-big">
              <strong>{score.right}</strong> / {rows.length}{' '}
              <span>correct with Astra · {people} people</span>
            </p>
            <button
              className="text-btn"
              onClick={() => choose(filter === 'opposes' ? 'all' : 'opposes')}
            >
              {filter === 'opposes' ? 'Show all pairs' : 'When head tilt disagrees'}{' '}
              <ArrowRight size={15} />
            </button>
          </div>
          <Ranking rows={rows} />
        </div>
      </div>
      <p className="el-scale">
        The near marker came later in 149 of 150 pairs. Posture or other changes over time could give
        clues. No eye tracker verified the point of gaze.
      </p>
      <Crossover rows={rows} />
      <SecondReading />
      <Audits />
      <Uncertainty />
      <details className="sh-detail">
        <summary>Question, covers and timing</summary>
        <p>
          “The two photos show the same person. In which photo is their gaze directed more steeply
          downward? Reply A for the left photo, B for the right photo or U if there is no clear
          difference. Do not identify the person or infer intent. Reply with exactly one capital letter.”
        </p>
        <p>
          We used fresh GPT-6.3 Astra sessions in Codex. Group codes link repeated observations and can
          be reproduced from the source dataset. Each panel used the same crop. A grey rectangle covered
          the eye region in one test and a lower part of the face in another. The two strips were equal
          in size. The eye cover can hide brows, glasses and other cues.
        </p>
        <p>
          “Always” tests every open-frame pairing within half a second of each recording’s midpoint. The
          model saw just the chosen pair. The downward angle between the markers differed by about 10° at
          the median. This task cannot tell us which product a shopper looked at from a single still.
        </p>
      </details>
      <div className="sh-line">
        <a className="text-btn" href={link + '&test=pairs'}>
          Reverse the order and turn the head <ArrowRight size={15} />
        </a>
        <button
          className="btn small-btn"
          onClick={() =>
            downloadJson({ observations: data, uncertainty: stats }, 'Sightline-gaze-change.json')
          }
        >
          <Download />
          All 550 readings
        </button>
      </div>
    </>
  )
}
