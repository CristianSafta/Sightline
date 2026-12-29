import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ArrowLeftRight, Download, FileUp, FolderOpen, GitCompareArrows, RotateCcw } from 'lucide-react'
import study from '../docs/customer.json'
import { Dialog, Notice } from './kit'
import { downloadJson, portable } from './portable'
import { when } from './utils'
import { readerLabel, sourceLabel, type SavedTable, type VisitTable } from './visitReport'
import { countExamples, parseCounts } from './visitPaths'
import {
  compare,
  choices,
  comparisonFile,
  profile,
  questions,
  type Comparison,
  type Profile,
  type Question,
} from './visitCompare'
import { describeDifference, eligibility, possibleRate, reviews } from './compareWords'
import { CompareHistory } from './CompareHistory'
import './visitComparison.css'

type Side = 'A' | 'B'
type Input = { name: string; data: VisitTable; saved?: string }
type Reports = Record<Side, Input | null>
const sides = ['A', 'B'] as const

function example(name: string, method: 'split' | 'joint', match?: boolean): Input {
  const source =
    match === undefined
      ? study.episodes
      : study.episodes.filter(
          (e) => e.reference[2] === 'R' && (e.reference[0] === e.reference[1]) === match,
        )
  return { name, data: { source: 'sample', reader: 'import', counts: countExamples(source, method) } }
}
const heatmap: Reports = { A: example('Pair 1', 'split', true), B: example('Pair 2', 'split', false) }
const repeat: Reports = {
  A: example('Separate readings', 'split'),
  B: example('All five together', 'joint'),
}

function statistics(value: Profile) {
  return [
    ['Yes', value.yes, 'yes'],
    ['No', value.no, 'no'],
    ['Open', value.open, 'open'],
    ['Outside', value.outside, 'outside'],
  ] as const
}

function RateCard({
  side,
  input,
  value,
  choose,
  browse,
  pending,
}: {
  side: Side
  input: Input | null
  value: Profile | null
  choose: (f: File) => void
  browse: (opener: HTMLButtonElement) => void
  pending: boolean
}) {
  const field = useRef<HTMLInputElement>(null)
  const groups = value ? statistics(value) : []
  const rate = value ? possibleRate(value) : ''
  return (
    <section className="vc-side" data-side={side} aria-label={'Report ' + side} aria-busy={pending}>
      <div className="vc-source">
        <span className="vc-letter">{side}</span>
        <div>
          <h3>
            <bdi>{input?.name ?? 'Choose a second report'}</bdi>
          </h3>
          <small>
            {input && value
              ? sourceLabel[input.data.source] +
                ' · ' +
                readerLabel[input.data.reader] +
                ' · ' +
                reviews(value.total)
              : 'Open a Counts JSON' + (portable ? '' : ' or a saved report')}
          </small>
        </div>
      </div>
      {value && (
        <>
          <div className="vc-rate">
            <strong data-length={rate.length > 8 ? 'long' : rate.length > 6 ? 'medium' : 'short'}>
              {rate}
            </strong>
            <span>
              {value.total === value.outside
                ? 'No eligible visits'
                : !value.required
                  ? 'If any qualify'
                  : value.open
                    ? 'Possible share'
                    : 'Recorded share'}
            </span>
          </div>
          <div className="vc-bar" aria-hidden="true">
            {groups.map(([, n, key]) => (
              <i key={key} data-outcome={key} style={{ width: (100 * n) / value.total + '%' }} />
            ))}
          </div>
          <dl>
            {groups.map(([label, n, key]) => (
              <div key={key}>
                <dt>
                  <i data-outcome={key} />
                  {label}
                </dt>
                <dd>{n}</dd>
              </div>
            ))}
          </dl>
          <small className="vc-base">{eligibility(value)} eligible before corrections</small>
        </>
      )}
      <div className="vc-actions">
        <input
          ref={field}
          hidden
          type="file"
          aria-label={'Counts file for ' + side}
          accept=".json,application/json"
          onChange={(e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (file) choose(file)
          }}
        />
        <button
          className="text-btn"
          aria-label={'Open counts for ' + side}
          onClick={() => field.current?.click()}
        >
          <FileUp size={15} />
          {pending ? 'Checking…' : 'Open counts'}
        </button>
        {!portable && (
          <button
            className="text-btn"
            aria-label={'Browse saved reports for ' + side}
            onClick={(e) => browse(e.currentTarget)}
          >
            <FolderOpen size={15} />
            Saved reports
          </button>
        )}
      </div>
    </section>
  )
}

function Result({ data, set }: { data: Comparison; set: (count: number) => void }) {
  const { a, b, range, budget, eraseAt, emptyAt } = data
  const words = describeDifference(data)
  const total = a.total + b.total
  const left = range ? 50 + (50 * range.min.difference) / range.min.scale : 50
  const right = range ? 50 + (50 * range.max.difference) / range.max.scale : 50
  return (
    <>
      <div className="vc-verdict">
        <div aria-live="polite" aria-atomic="true">
          <h3>{words.title}</h3>
          <p>{words.text}</p>
        </div>
        {range && (
          <div className="vc-visual" aria-hidden="true">
            <div className="vc-track">
              <i style={{ left: left + '%', width: right - left + '%' }} />
            </div>
            <div className="vc-axis">
              <span>A higher</span>
              <span>Equal</span>
              <span>B higher</span>
            </div>
          </div>
        )}
      </div>
      {data.base && (
        <>
          <div className="vc-budget">
            <div className="vc-question">
              <b>What if a reading was wrong?</b>
              <span>
                {budget === 0
                  ? 'Only resolve unclear fields'
                  : 'Allow up to ' + reviews(budget) + ' to change'}
              </span>
            </div>
            <div className="vc-slider">
              <input
                aria-label="Visits that can change across both reports"
                type="range"
                min="0"
                max={total}
                step="1"
                value={budget}
                onChange={(e) => set(Number(e.target.value))}
              />
              <output>
                {budget} / {total}
              </output>
            </div>
            <div className="vc-presets">
              <button className="text-btn" onClick={() => set(0)} disabled={budget === 0}>
                <RotateCcw size={14} />
                Reset changes
              </button>
              <button className="text-btn" onClick={() => set(1)} disabled={budget === 1}>
                Change one visit
              </button>
              {eraseAt !== null && eraseAt > 1 && (
                <button className="text-btn" onClick={() => set(eraseAt)}>
                  Try {reviews(eraseAt)}
                </button>
              )}
            </div>
            <p>
              {eraseAt !== null && (
                <>
                  {eraseAt === 1 ? 'One changed visit can' : 'Changing ' + reviews(eraseAt) + ' can'}{' '}
                  erase the original lead with both groups still present.{' '}
                </>
              )}
              {emptyAt !== null && emptyAt <= budget && (
                <>The question could also apply to no visits in a report. </>
              )}
              The allowance covers both reports together. Only the difference below the cards changes.
            </p>
          </div>
          {range && (
            <details className="vc-details">
              <summary>Show the counts at each end of the range</summary>
              <table aria-label="Possible shares at both extremes">
                <thead>
                  <tr>
                    <th scope="col">B minus A</th>
                    <th scope="col">Report A</th>
                    <th scope="col">Report B</th>
                    <th scope="col">Changes</th>
                  </tr>
                </thead>
                <tbody>
                  {[range.min, range.max].map(({ a, b }, i) => (
                    <tr key={i}>
                      <th scope="row">{i === 0 ? 'Lowest' : 'Highest'}</th>
                      <td>
                        {a.n} / {a.d}
                      </td>
                      <td>
                        {b.n} / {b.d}
                      </td>
                      <td>{a.changes + b.changes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p>
                Each line is one possible outcome. Resolving unclear fields can change both who qualifies
                and how many qualify with a yes. The two ends can use different numbers of visits. Some
                values between them may be impossible.
              </p>
            </details>
          )}
        </>
      )}
    </>
  )
}

function saved(r: SavedTable): Input {
  return { name: 'Saved · ' + when(r.created), saved: r.id, data: r }
}
function Caution({ reports, style }: { reports: Reports; style: 'pairs' | 'readings' | 'own' }) {
  const { A, B } = reports
  if (!A || !B) return <p>Open the second report to check the difference. Files stay in this tab.</p>
  if (style === 'pairs')
    return (
      <p>
        Each animated pair has one look and one reach per row. Compare{' '}
        <b>Reach follows the first look</b> with <b>Item out and back</b>.
      </p>
    )
  if (style === 'readings')
    return (
      <p>
        Same 14 scripted visits, two reading procedures. Three repeated picture views left three visits
        unclear in the combined procedure. Check how this affects the comparison.
      </p>
    )
  if (A.saved && A.saved === B.saved)
    return <p>Both sides show the same saved report. Choose another to compare distinct reports.</p>
  const warnings = []
  if (A.data.source !== B.data.source)
    warnings.push('One report uses examples and one uses local clips.')
  if (A.data.reader !== B.data.reader) warnings.push('The reading methods differ.')
  return (
    <p>
      {warnings.join(' ')} Check that both reports cover comparable shelves, clips and time windows.
      Counts alone cannot show if the visits overlap.
    </p>
  )
}

function ComparisonPanel({ start, close }: { start: Input | null; close: () => void }) {
  const [reports, assign] = useState<Reports>(start ? { A: start, B: null } : heatmap)
  const [style, exampleMode] = useState<'pairs' | 'readings' | 'own'>(start ? 'own' : 'pairs')
  const [question, ask] = useState<Question>('same')
  const [budget, set] = useState(0)
  const [browse, show] = useState<Side | null>(null)
  const [errors, message] = useState({ A: '', B: '' })
  const [pending, wait] = useState({ A: false, B: false })
  const historyButton = useRef<HTMLButtonElement | null>(null)
  function finishBrowsing() {
    show(null)
    const opener = historyButton.current
    if (opener)
      requestAnimationFrame(() => {
        if (!opener.isConnected) return
        opener.focus({ preventScroll: true })
        opener.scrollIntoView({ block: 'center' })
      })
  }
  const run = useRef({ A: 0, B: 0 })
  useEffect(() => {
    const state = run.current
    return () => {
      state.A++
      state.B++
    }
  }, [])
  const { A, B } = reports
  const outcome = A && B ? compare(A.data.counts, B.data.counts, question, budget) : null
  function useBoth(data: Reports, mode: typeof style) {
    for (const side of sides) run.current[side]++
    show(null)
    wait({ A: false, B: false })
    message({ A: '', B: '' })
    assign(data)
    exampleMode(mode)
    set(0)
  }
  function accept(side: Side, next: Input) {
    run.current[side]++
    wait((p) => ({ ...p, [side]: false }))
    message((p) => ({ ...p, [side]: '' }))
    // Keep concurrent successful reads on opposite sides.
    assign((previous) => ({ ...previous, [side]: next }))
    exampleMode('own')
    set(0)
  }
  async function choose(side: Side, file: File) {
    show(null)
    const id = ++run.current[side]
    message((p) => ({ ...p, [side]: '' }))
    wait((p) => ({ ...p, [side]: true }))
    try {
      if (!file.size || file.size > 32768) throw Error()
      const data = parseCounts(await file.text())
      if (run.current[side] === id) accept(side, { name: file.name, data })
    } catch {
      if (run.current[side] === id) {
        wait((p) => ({ ...p, [side]: false }))
        message((p) => ({
          ...p,
          [side]:
            'Report ' + side + ' did not change. Choose a valid visit Counts JSON of at most 32 KiB.',
        }))
      }
    }
  }
  return (
    <Dialog title="Compare two reports" close={close} wide className="vc-dialog">
      <div className="dialog-body vc-body">
        <div className="vc-tools">
          <div className="sh-choices" role="group" aria-label="Comparison examples">
            <button
              aria-pressed={style === 'pairs'}
              onClick={() => {
                useBoth(heatmap, 'pairs')
                ask('same')
              }}
            >
              Same heatmap
            </button>
            <button
              aria-pressed={style === 'readings'}
              onClick={() => {
                useBoth(repeat, 'readings')
                ask('return')
              }}
            >
              Same visits
            </button>
          </div>
          {start && (
            <button className="text-btn" onClick={() => useBoth({ A: start, B: null }, 'own')}>
              Use starting report
            </button>
          )}
          <button
            className="text-btn"
            disabled={!A || !B}
            onClick={() => useBoth({ A: B, B: A }, style)}
          >
            <ArrowLeftRight size={15} />
            Swap reports
          </button>
        </div>
        <label className="vc-ask">
          Compare
          <select
            value={question}
            onChange={(e) => {
              ask(e.target.value as Question)
              set(0)
            }}
          >
            {choices.map((q) => (
              <option value={q} key={q}>
                {questions[q][0]}
              </option>
            ))}
          </select>
        </label>
        <p>{questions[question][1]}</p>
        <div className="vc-row">
          {sides.map((side) => {
            const current = reports[side]
            return (
              <RateCard
                key={side}
                side={side}
                input={current}
                value={current ? profile(current.data.counts, question) : null}
                choose={(f) => void choose(side, f)}
                browse={(opener) => {
                  historyButton.current = opener
                  run.current[side]++
                  wait((p) => ({ ...p, [side]: false }))
                  show(side)
                }}
                pending={pending[side]}
              />
            )
          })}
        </div>
        {sides.map(
          (side) =>
            errors[side] && (
              <Notice tone="warn" key={side}>
                {errors[side]}
              </Notice>
            ),
        )}
        {browse && (
          <CompareHistory
            key={browse}
            side={browse}
            pick={(row) => {
              accept(browse, saved(row))
              finishBrowsing()
            }}
            cancel={finishBrowsing}
          />
        )}
        <Caution reports={reports} style={style} />
        {outcome && <Result data={outcome} set={set} />}
        <details className="vc-details">
          <summary>Which visits count?</summary>
          <p>
            Yes and No are decided visits. Each bar counts all visits. Percentages show how the share of
            yes answers could vary among eligible visits. Outside means the question does not apply. Open
            means an unclear field could change the answer or eligibility. An unclear first look does not
            affect a question about the item alone.
          </p>
          <p>
            The difference allows every way of completing the unclear fields. One additional correction
            can change any or all observations in one visit. The app tests how to divide these changes
            between the two reports. It treats each entry independently, even if two readings use the
            same footage.
          </p>
          <p>
            These are possible outcomes for the selected clips. The range cannot account for missing
            visits, selection bias or camera coverage. A difference does not establish a purchase, a
            cause or a stable effect. These are not confidence intervals.
          </p>
        </details>
        {A && B && (
          <div className="vc-download">
            <span>
              Includes both count tables and the current calculation. No file names or footage.
            </span>
            <button
              disabled={pending.A || pending.B}
              className="btn small-btn"
              onClick={() =>
                downloadJson(
                  comparisonFile(A.data, B.data, question, budget),
                  'Sightline-comparison.json',
                )
              }
            >
              <Download />
              Comparison JSON
            </button>
          </div>
        )}
      </div>
    </Dialog>
  )
}

export function CompareVisits({ initial }: { initial?: VisitTable | null }) {
  const [open, show] = useState(false)
  const start = initial
    ? 'id' in initial && 'created' in initial
      ? saved(initial as SavedTable)
      : { name: 'Opened file', data: initial }
    : null
  return (
    <>
      <button className="btn small-btn" aria-haspopup="dialog" onClick={() => show(true)}>
        <GitCompareArrows />
        Compare reports
      </button>
      {open && createPortal(<ComparisonPanel start={start} close={() => show(false)} />, document.body)}
    </>
  )
}
