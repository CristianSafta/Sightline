import { useState } from 'react'
import { Download, ExternalLink, Shuffle } from 'lucide-react'
import study from '../docs/mogaze.json'
import refresh from '../docs/gaze-refresh.json'
import { downloadJson } from './portable'
import './measuredLink.css'

const number = (value: number) => value.toLocaleString('en-US')
const participants = Object.entries(study.participants)

function TimingCheck() {
  const { eligible, mild } = refresh.total
  const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)
  // Rows describe current readings and columns describe earlier readings.
  const matches = (table: number[][]) => [sum(table[0]), sum(table.map((row) => row[0]))]
  const answered = eligible.table.slice(0, 2).map((row) => row.slice(0, 2))
  const [current, earlier] = matches(eligible.table)
  return (
    <p className="se-note">
      <b>Separate timing check · All six participants</b>
      <br />
      We compared gaze 750 to 250 ms before motion with readings from the preceding half-second. Both
      used the same head poses, object positions and usable frames. Current readings matched{' '}
      <b>
        {current} of {number(eligible.events)}
      </b>{' '}
      moves. Older readings matched {earlier}. Most of the gap came from the replay giving no answer.
      When both answered, the counts were {matches(answered).join(' vs ')} out of {sum(answered.flat())}.
      Only {mild.events} moves met the 10 cm and 10° head motion limits throughout (
      {matches(mild.table).join(' vs ')}), too few to tell what happens with a still head.{' '}
      <button className="text-btn" onClick={() => downloadJson(refresh, 'Sightline-gaze-refresh.json')}>
        <Download /> Replay counts
      </button>
    </p>
  )
}

export function compareMoves(row: typeof study.total, clearOnly: boolean) {
  const { gaze, nearest, events, expected } = row
  const n = clearOnly ? gaze.called : events
  // Every reassignment keeps the same unclear slots. They can never add a match.
  // The nearest-object control can, so it must use the paired subset.
  const nearby = clearOnly ? nearest.matches_on_gaze_calls : nearest.matches
  return {
    n,
    nearby,
    expected,
    gain: ((gaze.matches - expected) * 100) / n,
    different: gaze.called - gaze.matches,
    unclear: events - gaze.called,
  }
}

export function MeasuredLink() {
  const [person, choose] = useState('all')
  const [clearOnly, setClearOnly] = useState(false)
  const row = participants.find(([id]) => id === person)?.[1] ?? study.total
  const { n, nearby, expected, gain, different, unclear } = compareMoves(row, clearOnly)
  const bars = [
    ['Measured gaze', row.gaze.matches],
    ['Nearest object', nearby],
    ['Shuffled average', expected],
  ] as const

  return (
    <section className="se-block ml-study" aria-label="MoGaze">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">MoGaze &nbsp; • &nbsp; Wearable eye tracking</div>
          <h2>Did gaze point to the object that moved next?</h2>
          <p>
            Six people moved tableware between shelves and a table. We knew when each move began and
            checked gaze against ten tracked objects, stopping 250 ms before motion. No Astra predictions
            were used.
          </p>
        </div>
        <button className="btn small-btn" onClick={() => downloadJson(study, 'Sightline-MoGaze.json')}>
          <Download /> Study counts
        </button>
      </div>
      <article className="sh-sheet se-article">
        <div className="se-controls">
          <div className="sh-choices" role="group" aria-label="Moves to score">
            <button aria-pressed={!clearOnly} onClick={() => setClearOnly(false)}>
              All moves
            </button>
            <button aria-pressed={clearOnly} onClick={() => setClearOnly(true)}>
              Clear gaze only
            </button>
          </div>
          <div className="ml-people">
            Participant
            <div className="sh-choices" role="group" aria-label="MoGaze participant">
              <button aria-pressed={person === 'all'} onClick={() => choose('all')}>
                All
              </button>
              {participants.map(([id]) => (
                <button
                  key={id}
                  aria-label={'Participant ' + id.slice(1)}
                  aria-pressed={person === id}
                  onClick={() => choose(id)}
                >
                  {id.slice(1)}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="ml-compare" aria-live="polite">
          <div className="ml-plot">
            <h3>Exact matches across {number(n)} moves</h3>
            {bars.map(([label, count], i) => {
              const rate = (100 * count) / n
              return (
                <div className="ml-bar" key={label}>
                  <span>{label}</span>
                  <i aria-hidden="true">
                    <b style={{ width: rate + '%' }} />
                  </i>
                  <span>{i === 2 ? count.toFixed(1) : count}</span>
                  <strong>{rate.toFixed(1)}%</strong>
                </div>
              )
            })}
            <p className="ml-account">
              Gaze pointed elsewhere on {different} moves.{' '}
              <b>
                {number(unclear)} moves with unclear gaze {clearOnly ? 'excluded' : 'included'}.
              </b>
            </p>
          </div>
          <div className="ml-shuffle">
            <div className="sh-kicker">
              <Shuffle size={15} /> Above the shuffled average
            </div>
            <div className="ml-gap">
              <strong>+{gain.toFixed(1)}</strong> percentage points
            </div>
            <p>
              For each instruction, we tried every way to pair looks with moves. Each object keeps the
              same number of looks and moves.
            </p>
            <p>
              {person === 'all'
                ? `The middle 95% of shuffles give ${study.shuffle.central_95.join('–')} matches.`
                : 'All six participants individually beat their shuffled averages.'}
            </p>
          </div>
        </div>
        <details className="sh-detail">
          <summary>How we scored gaze and moves</summary>
          <p>
            At least 30 of 60 samples in half a second had to be usable. One target had to win more than
            half of the usable samples. Its centre had to be within 6° of gaze and at least 2° closer
            than the next candidate. The nearest object rule uses distance to the headset.
          </p>
          <p>
            Of {number(unclear)} moves with unclear gaze, {row.gaze.overlap} overlapped earlier motion,{' '}
            {row.gaze.insufficient} had too few readings, {row.gaze.no_votes} had no clear target,{' '}
            {row.gaze.tie} tied and {row.gaze.no_majority} lacked a majority.
          </p>
          <p>
            We shuffle all moves within each instruction before scoring the selected subset. The range
            across shuffles cannot predict the result for new people. Participant 3 had no eye data for{' '}
            {study.missing_gaze_events} moves. These tasks cannot tell how often a look leads to a
            pickup.
          </p>
          <TimingCheck />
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
            <a className="text-btn" href={study.source} target="_blank" rel="noreferrer">
              Original dataset <ExternalLink />
            </a>
          </p>
        </details>
      </article>
    </section>
  )
}
