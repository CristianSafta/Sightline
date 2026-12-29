import { ArrowRight } from 'lucide-react'
import { scorePairs, type JointCount, type Resolution } from './pairPolicy'
import './pairScores.css'

type Props = {
  rows: number
  cols: number
  joint: readonly JointCount[]
  selected: number
  selectedOutside: number
  reader: 'Astra' | 'Imported'
  inspect?: (kind: 'removed' | 'lost' | 'shared', resolution: Resolution) => void
  level: Resolution
  choose: (value: Resolution) => void
}

const units = { cell: 'Cells', row: 'Rows', bay: 'Whole bay' }
const rules = ['local', 'fill', 'check', 'manual'] as const

export function ScoreDetail({
  level,
  choose,
  rows,
  cols,
}: Pick<Props, 'level' | 'choose' | 'rows' | 'cols'>) {
  const choices: Resolution[] = ['cell']
  if (cols > 1 && rows > 1) choices.push('row')
  if (cols * rows > 1) choices.push('bay')
  if (choices.length < 2) return null
  return (
    <div className="switcher" role="group" aria-label="Scoring detail">
      {choices.map((key) => (
        <button type="button" key={key} aria-pressed={key === level} onClick={() => choose(key)}>
          {units[key]}
        </button>
      ))}
    </div>
  )
}

/** Apply the same four rules to the operator's pairs and the published check. */
export function PairScores({
  rows,
  cols,
  joint,
  selected,
  selectedOutside,
  reader,
  inspect,
  level,
  choose,
}: Props) {
  const { scorable, completed, unscorable, outside, policies, diagnostics } = scorePairs(
    { rows, cols },
    joint,
    level,
  )
  const { wrongRemoved, correctLost, sharedWrong, sharedWrongShelf, extraConsultations } = diagnostics
  const names = { local: 'Local', fill: 'Fill gaps', check: 'Check shelf', manual: reader }
  const marks = [
    ['removed', wrongRemoved, wrongRemoved === 1 ? 'mistake withheld' : 'mistakes withheld'],
    ['lost', correctLost, correctLost === 1 ? 'correct answer lost' : 'correct answers lost'],
    ['shared', sharedWrongShelf, sharedWrongShelf === 1 ? 'shared shelf error' : 'shared shelf errors'],
  ] as const
  return (
    <div className="pair-scores">
      <div className="section-top wrap">
        <h3>What does agreement cost?</h3>
        {reader === 'Imported' && <ScoreDetail {...{ level, choose, rows, cols }} />}
      </div>
      {level !== 'cell' && (
        <p>
          Targets and both estimates are grouped by {level === 'row' ? 'row' : 'bay'} before checking
          agreement. The original answers stay fixed.
        </p>
      )}
      <p>
        <b>Fill gaps</b> uses {reader === 'Astra' ? 'Astra' : 'the import'} only when Gaze-LLE withholds.{' '}
        <b>Check shelf</b> also withholds local shelf calls unless both readings agree. Both keep local
        outside calls.
      </p>
      <div aria-live="polite">
        <p className="pair-delta">
          {scorable ? (
            <>
              Checking the shelf adds <b>{extraConsultations}</b> second{' '}
              {extraConsultations === 1 ? 'reading' : 'readings'} over filling gaps.
            </>
          ) : (
            'No matching pair has a known target yet.'
          )}
        </p>
        <div className="pair-impact">
          {marks.map(([kind, count, label]) =>
            inspect && count ? (
              <button key={kind} type="button" onClick={() => inspect(kind, level)}>
                <b>
                  {count} <ArrowRight />
                </b>
                {label}
              </button>
            ) : (
              <span key={kind}>
                <b>{count}</b>
                {label}
              </span>
            ),
          )}
        </div>
      </div>
      <p>
        {completed} of {selected} photos have both readings.
        {!!unscorable && (
          <>
            {' '}
            {scorable} have a known target. The other {unscorable} count only toward reader workload.
          </>
        )}
        {sharedWrong > sharedWrongShelf && (
          <>
            {' '}
            Both also said outside incorrectly on {sharedWrong - sharedWrongShelf}{' '}
            {sharedWrong - sharedWrongShelf === 1 ? 'photo' : 'photos'}.
          </>
        )}
      </p>
      <table aria-label="Paired results by rule">
        <thead>
          <tr>
            <th scope="col">Rule</th>
            <th scope="col">Right</th>
            <th scope="col">Wrong</th>
            <th scope="col">Held</th>
            <th scope="col">Reads</th>
          </tr>
        </thead>
        <tbody>
          {rules.map((key) => {
            const p = policies[key]
            return (
              <tr key={key}>
                <th scope="row">{names[key]}</th>
                <td>{p.correct}</td>
                <td>{p.wrong}</td>
                <td>{p.withheld}</td>
                <td>{p.consulted}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <small>
        Held means unknown. The Reads column counts how often each rule would use the second reader. This
        replay uses existing pairs. No new calls.
      </small>
      <details>
        <summary>Where did the mistakes occur?</summary>
        <p>
          {outside ? (
            <>
              Outside targets · {outside} paired of {selectedOutside} selected. False shelf calls use
              both denominators below.
            </>
          ) : (
            <>
              False shelf calls are untested. None of the {selectedOutside} outside targets have a pair.
            </>
          )}
        </p>
        <table aria-label="Paired mistakes by rule">
          <thead>
            <tr>
              <th scope="col">Rule</th>
              <th scope="col">Wrong {level === 'bay' ? 'zone' : level}</th>
              <th scope="col">Missed shelf</th>
              <th scope="col">False / paired</th>
              <th scope="col">False / selected</th>
            </tr>
          </thead>
          <tbody>
            {rules.map((key) => {
              const { wrongCell, missedShelf, falseShelf } = policies[key]
              return (
                <tr key={key}>
                  <th scope="row">{names[key]}</th>
                  <td>{wrongCell}</td>
                  <td>{missedShelf}</td>
                  <td>{outside ? falseShelf + ' / ' + outside : '—'}</td>
                  <td>{outside ? falseShelf + ' / ' + selectedOutside : '—'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <small>
          A missed shelf is a shelf target assigned outside. A false call is an outside target assigned
          to the shelf. Missing pairs and withheld answers count as neither.
        </small>
      </details>
    </div>
  )
}
