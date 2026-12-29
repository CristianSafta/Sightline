import { useState } from 'react'
import { ArrowLeft, Download, ChevronRight } from 'lucide-react'
import { PairScores, ScoreDetail } from './PairScores'
import { atLevel, scorePairs, type JointCount, type Resolution } from './pairPolicy'
import { downloadJson } from './portable'
import { zones } from './utils'
import archive from '../docs/confirmation.json'
import './agreement.css'

const grid = { rows: 2, cols: 3 }
const names = ['All 156', 'Camera 0', 'Camera 1']
const regions = (level: Resolution) => [...new Set(zones(2, 3).map((id) => atLevel(id, level)))]
const title = (id: string) =>
  (
    ({
      A: 'Upper row',
      B: 'Lower row',
      bay: 'In the bay',
      off: 'Outside',
      unknown: 'Unknown',
    }) as Record<string, string>
  )[id] ?? id
const percentage = (x: number) => (100 * x).toFixed(1)

/** Only shelf assignments for which both readers independently returned this location. */
export function shelfAgreement(joint: readonly JointCount[], level: Resolution) {
  const cells = regions(level).map((id) => ({
    id,
    right: 0,
    wrong: 0,
    origins: new Map<string, number>(),
  }))
  let withheld = 0,
    different = 0
  for (const item of joint) {
    const { count } = item
    const g = atLevel(item.local, level)
    const cell = cells.find((c) => c.id === g)
    if (!cell) continue
    const a = atLevel(item.manual, level)
    if (a === 'unknown') withheld += count
    else if (a !== g) different += count
    else {
      const t = atLevel(item.target, level)
      if (t === g) cell.right += count
      else cell.wrong += count
      cell.origins.set(t, (cell.origins.get(t) ?? 0) + count)
    }
  }
  const kept = cells.reduce((n, c) => n + c.right + c.wrong, 0)
  const mostErrors = cells.reduce((a, b) => (b.wrong > a.wrong ? b : a))
  return { cells, kept, withheld, different, mostErrors }
}

type Cell = ReturnType<typeof shelfAgreement>['cells'][number]
function Marks({ cell }: { cell: Cell }) {
  const { right, wrong } = cell
  const total = right + wrong
  return (
    <div className="agree-marks" aria-hidden="true">
      {total ? (
        Array.from({ length: total }, (_, i) => <i key={i} className={i < right ? '' : 'miss'} />)
      ) : (
        <em />
      )}
    </div>
  )
}

function SharedCalls({ level, joint }: { level: Resolution; joint: JointCount[] }) {
  const { cells, kept, withheld, different, mostErrors } = shelfAgreement(joint, level)
  const [selected, pick] = useState(mostErrors.id)
  const cell = cells.find((c) => c.id === selected) ?? mostErrors
  const total = cell.right + cell.wrong
  const all = kept + withheld + different
  const origins = [...cell.origins].sort(([a, n], [b, m]) => m - n || a.localeCompare(b))
  return (
    <section className="panel check-map" aria-label="Matching shelf calls">
      <div className="section-top wrap">
        <h2>Where did both readers agree?</h2>
        <span className="badge">
          {kept} of {all} shelf calls
        </span>
      </div>
      <p>
        Gaze-LLE named a shelf location {all} times. Astra agreed on {kept}, chose differently on{' '}
        {different} and withheld on {withheld}.
      </p>
      <div className="agree-legend" aria-hidden="true">
        <span>Right</span>
        <span>Wrong</span>
        <span>Each mark is one agreement</span>
      </div>
      <div className={'agree-cells by-' + level} role="group" aria-label="Agreements by shelf position">
        {cells.map((c) => (
          <button
            type="button"
            key={c.id}
            aria-pressed={cell.id === c.id}
            aria-label={title(c.id) + ' · ' + c.right + ' right, ' + c.wrong + ' wrong'}
            onClick={() => pick(c.id)}
          >
            <span>
              <b>{title(c.id)}</b>
              <strong>{c.right + c.wrong}</strong>
            </span>
            <Marks cell={c} />
            <small>
              {c.right + c.wrong ? c.right + ' right · ' + c.wrong + ' wrong' : 'No agreement'}
            </small>
          </button>
        ))}
      </div>
      <div className="agree-detail" aria-live="polite">
        <div className="section-top wrap">
          <h3>{title(cell.id)} · Instructed targets</h3>
          {total > 0 && (
            <b>
              {cell.right} of {total} matched
            </b>
          )}
        </div>
        {total ? (
          <ul>
            {origins.map(([id, n]) => (
              <li key={id}>
                <span>{title(id)}</span>
                <div aria-hidden="true">
                  <i
                    style={{ width: (100 * n) / total + '%' }}
                    className={id === cell.id ? '' : 'miss'}
                  />
                </div>
                <b>{n}</b>
              </li>
            ))}
          </ul>
        ) : (
          <p>The readers never agreed here. That leaves accuracy for this location untested.</p>
        )}
      </div>
      <small>
        Choose a location to see where those targets actually were. A shared shelf error means both
        readers named the same wrong location, including when the target was outside.
      </small>
    </section>
  )
}

type Props = { query: URLSearchParams; replaceView: (value: string) => void }
export function ConfirmationStudy({ query, replaceView }: Props) {
  const camera = query.get('camera')
  const view = camera === '0' ? 1 : camera === '1' ? 2 : 0
  const detail = query.get('level')
  const level: Resolution = detail === 'row' || detail === 'bay' ? detail : 'cell'
  const params = new URLSearchParams(query)
  function select(next: number, scale: Resolution) {
    if (next) params.set('camera', String(next - 1))
    else params.delete('camera')
    if (scale === 'cell') params.delete('level')
    else params.set('level', scale)
    replaceView(params.toString())
  }
  const reports = (view ? [archive.cameras[view - 1]] : archive.cameras).map((c) => c.report)
  const selected = reports.reduce((n, c) => n + c.selected, 0)
  const selectedOutside = reports.reduce((n, c) => n + c.selected_by_target.off, 0)
  const joint = reports.flatMap((c) => c.joint)
  const choose = (scale: Resolution) => select(view, scale)
  const { completed } = scorePairs(grid, joint, level)
  const back = new URLSearchParams({ study: 'camera' })
  if (query.get('photo')) back.set('photo', query.get('photo')!)
  return (
    <main className="page agreement">
      <a className="text-btn agree-back" href={'#/photos/sample?' + back}>
        <ArrowLeft />
        Back to the 78-photo check
      </a>
      <div className="workspace-top wrap">
        <div>
          <h1>A second opinion on shelf calls</h1>
          <p>
            GPT-6.3 Astra in Codex and Gaze-LLE · {selected} staged GOO-Real photos ·{' '}
            {selected - completed} skipped by the detector
          </p>
        </div>
        <button
          type="button"
          className="btn"
          onClick={() => downloadJson(archive, 'sightline-confirmation.json')}
        >
          <Download /> All 156 · Study JSON
        </button>
      </div>
      <div className="agree-filters">
        <div className="switcher" role="group" aria-label="Camera view">
          {names.map((name, i) => (
            <button key={name} type="button" aria-pressed={i === view} onClick={() => select(i, level)}>
              {name}
            </button>
          ))}
        </div>
        <ScoreDetail {...grid} level={level} choose={choose} />
      </div>
      <div className="agreement-panels">
        <SharedCalls key={view + level} joint={joint} level={level} />
        <section className="panel" aria-label="Compare rules">
          <PairScores
            {...grid}
            selected={selected}
            selectedOutside={selectedOutside}
            reader="Astra"
            level={level}
            choose={choose}
            joint={joint}
          />
        </section>
      </div>
      <section className="panel agree-method">
        <h2>What changes when the question gets broader?</h2>
        <p>
          Across both cameras, checking exact cells withheld <b>34 mistakes and 15 correct answers</b>{' '}
          compared with filling gaps. At whole-bay level it withheld 17 mistakes and 26 correct answers.
          Choose the detail your decision needs before testing. A withheld mistake still leaves a missing
          observation.
        </p>
        <details>
          <summary>Study design and uncertainty</summary>
          <p>
            These are 156 different images of the same 20 participants in the earlier two-row study. We
            froze the sample and rules before scoring. A local detector supplied one head box on 147
            photos. Eight had several candidates and one had none. The installed app kept all nine in the
            selection.
          </p>
          <p>
            Each eligible photo went to a separate Astra reader and the local model with the same marks.
            The six-cell targets stayed out of the requests. The targets come from staged instructions
            and cannot verify actual fixation or preference. Grouping by row or bay uses those same
            answers. It differs from asking for rows directly.
          </p>
          <p>
            Both cameras · Original six cells · Change per 100 selected photos, with 95% intervals from
            10,000 participant resamples.
          </p>
          <ul>
            {(['wrongRemoved', 'correctLost'] as const).map((key) => {
              const result = archive.paired[key]
              return (
                <li key={key}>
                  {key === 'wrongRemoved' ? 'Mistakes withheld' : 'Correct answers lost'} ·{' '}
                  {percentage(result.per_selected)} ({result.interval.map(percentage).join(' to ')})
                </li>
              )
            })}
          </ul>
          <p>
            There is no fixed exchange rate between a wrong answer, a lost correct one and another
            reading. These intervals describe this group. An independent store needs its own checks.
          </p>
          <a className="text-btn" href="#/photos/rows">
            Compare prompts on 60 photos <ChevronRight />
          </a>
        </details>
      </section>
    </main>
  )
}
