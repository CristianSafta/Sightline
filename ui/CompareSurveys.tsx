import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, Download, Repeat2, Search, Shuffle, X } from 'lucide-react'
import { api, explain } from './api'
import type { Comparable, Delta, Counts, View } from './comparison'
import { change, differences, ordered, mismatch, pp, productMatch, productMoves } from './comparison'
import { Notice, Spinner } from './kit'
import { CountPicker, useSavedCounts } from './Period'
import { FindVisits } from './FindVisits'
import { VisitStudy, VisitTrail, type Trace } from './VisitStudy'
import { ProductSteps } from './ProductSteps'
import { selectionSummary } from './photo'
import { percent, zones } from './utils'
import { downloadJson, portable } from './portable'
import './comparison.css'

type ControlArm = {
  a: number[]
  b: number[]
  max_cell_gap: number
  examples: { a: number[]; b: number[] }[]
  swaps: {
    whole_bay: {
      discordant_pairs: number
      assignments: number
      bins: { gap: number; ways: number; draws: number }[]
    }
    draws: number
    different: number
    same: number
    tied: number
    empty: number
    median_max_gap: number
    p95_max_gap: number
  }
}
type ViewControl = {
  camera: number
  people: number
  pairs: number
  reference: number[]
  models: { astra: ControlArm; gaze: ControlArm }
}
type Control = { cameras: ViewControl[] }
type Sources = [Comparable | undefined, Comparable | undefined]

const add = (ns: number[]) => ns.reduce((a, b) => a + b, 0)
function demoCounts(arr: number[]): Counts {
  return {
    photos: add(arr),
    on_shelf: add(arr.slice(0, 6)),
    off: arr[6],
    unknown: arr[7],
    zones: zones(2, 3).map((id, i) => ({ id, name: '', count: arr[i] })),
  }
}
const share = (n: number) => percent(n, 1)
const range = (d: Delta) => pp(d.low) + ' to ' + pp(d.high)
const stamp = (s: string) => s.replace('T', ' ')
function leaders(counts: number[]) {
  const cells = counts.slice(0, 6)
  const largest = Math.max(...cells)
  if (!largest) return 'no shelf calls'
  const ids = zones(2, 3).filter((_, i) => cells[i] === largest)
  return (ids.length > 1 ? 'tie · ' : '') + ids.join(' / ') + ' (' + largest + ')'
}

function gapSummary(gap: number, arm: ControlArm) {
  const d = arm.swaps.whole_bay
  const tail = d.bins.filter((b) => b.gap >= gap)
  return {
    gap,
    equal_or_larger: add(tail.map((b) => b.ways)) / d.assignments,
    draws_equal_or_larger: add(tail.map((b) => b.draws)),
  }
}

function likelihood(p: number) {
  if (p > 0 && p < 0.0001) return '<0.01%'
  return percent(p, p < 0.01 ? 2 : 1)
}

function GapDistribution({ a, b, arm }: { a: Counts; b: Counts; arm: ControlArm }) {
  const d = arm.swaps.whole_bay
  const {
    gap,
    equal_or_larger: share,
    draws_equal_or_larger: count,
  } = gapSummary(Math.abs(b.on_shelf - a.on_shelf), arm)
  const peak = Math.max(...d.bins.map((bin) => bin.ways))
  return (
    <section className="bay-distribution" aria-label="Whole-bay change under matched swaps">
      <div>
        <h3>How unusual is this whole-bay gap?</h3>
        <p aria-live="polite" aria-atomic="true">
          A gap of{' '}
          <b>
            {gap} {gap === 1 ? 'photo' : 'photos'}
          </b>{' '}
          or more occurs in <b>{likelihood(share)}</b> of all possible pair swaps.{' '}
          {count.toLocaleString('en-US')} of {arm.swaps.draws.toLocaleString('en-US')} simulated splits
          reached it.
        </p>
        <small>
          This retrospective check describes these pairs. It gives no decision threshold for a store.
        </small>
      </div>
      <div>
        <div className="bay-bins" aria-hidden="true">
          {d.bins.map((bin) => (
            <div
              key={bin.gap}
              data-active={bin.gap === gap}
              title={bin.gap + ' photos · ' + likelihood(bin.ways / d.assignments)}
            >
              <span>
                <i style={{ height: percent(bin.ways / peak, 4) }} />
              </span>
              <small>{bin.gap}</small>
            </div>
          ))}
        </div>
        <div className="bin-caption">Absolute gap in photos · Blue marks this split</div>
        <details>
          <summary>Exact distribution and method</summary>
          <p>
            {d.discordant_pairs} pairs have a shelf estimate on just one side. All others contribute zero
            to the difference. Each pair can go either way independently. We count all{' '}
            {d.assignments.toLocaleString('en-US')} assignments of those {d.discordant_pairs} pairs,
            treating each as equally likely.
          </p>
          <table>
            <caption>Whole-bay count gap</caption>
            <thead>
              <tr>
                <th scope="col">Gap</th>
                <th scope="col">Assignments</th>
                <th scope="col">Share</th>
                <th scope="col">Draws</th>
              </tr>
            </thead>
            <tbody>
              {d.bins.map((bin) => (
                <tr key={bin.gap} data-active={bin.gap === gap}>
                  <th scope="row">{bin.gap}</th>
                  <td>{bin.ways.toLocaleString('en-US')}</td>
                  <td>{likelihood(bin.ways / d.assignments)}</td>
                  <td>{bin.draws.toLocaleString('en-US')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </div>
    </section>
  )
}
function countSummary(a: Counts, b: Counts) {
  const shelf = change(a, b, 'shelf', 'On shelf', a.on_shelf, b.on_shelf)
  const off = change(a, b, 'off', 'Outside bay', a.off, b.off)
  const unresolved = change(a, b, 'unknown', 'Unknown', a.unknown, b.unknown)
  return { shelf, off, unresolved }
}
function Total({ d }: { d: Delta }) {
  return (
    <div>
      <div>
        <span>{d.label}</span>
        <b>{pp(d.change)} pp</b>
      </div>
      <strong>
        {share(d.beforeShare)} → {share(d.afterShare)}
      </strong>
      <small>
        {d.before} → {d.after} photos
      </small>
    </div>
  )
}

function Detail({ row }: { row: Delta }) {
  const flat = row.low === row.high
  return (
    <div className="delta-detail" aria-live="polite">
      <b>
        {row.id === 'shelf' ? 'On shelf' : row.id}
        {row.label && row.id !== 'shelf' ? ' · ' + row.label : ''}
      </b>
      <p>
        {flat ? (
          'No analyzed photo was marked unknown. The observed change is ' +
          pp(row.change) +
          ' percentage points.'
        ) : (
          <>
            Assigning every unknown to this target in just one set gives a possible change of{' '}
            <b>{range(row)} points</b>.
            {row.change === 0
              ? ' The observed tie could break.'
              : row.low <= 0 && row.high >= 0
                ? ' The observed direction could disappear or reverse.'
                : ' This direction holds for every allocation of unknowns.'}
          </>
        )}{' '}
        Existing estimates stay fixed. Skipped photos are excluded. Sampling and mistaken estimates can
        also affect the result.
      </p>
    </div>
  )
}

function Comparison({
  a,
  b,
  source,
  info,
  control,
  real,
  trace,
}: {
  a: Counts
  b: Counts
  source: string
  info: string
  control?: {
    view: ViewControl
    arm: ControlArm
    draw: number
    maxGap: number
    select: (i: number) => void
  }
  real?: [Comparable, Comparable]
  trace?: Trace
}) {
  const [mode, set] = useState<View>(trace ? 'product' : 'zone')
  const [index, view] = useState(trace ? a.zones.findIndex((z) => z.name === 'Blood orange') : -1)
  const products = productMatch(a, b)
  const group = mode === 'product' && products ? 'product' : 'zone'
  const rows = differences(a, b, group)
  const moves = group === 'product' ? productMoves(a, b) : []
  const move = moves[index]
  const max = Math.max(...rows.map((z) => Math.abs(z.change)), 0.001)
  const total = countSummary(a, b)
  const selected = rows[index] ?? total.shelf
  function download() {
    const comparison = {
      schema: 'sightline-difference/1',
      unit: 'fraction of analyzed photos, including outside and unknown',
      method: source,
      group_by: group,
      basis: control
        ? 'Matched benchmark groups with identical target mix'
        : trace
          ? 'Synthetic photos, repeated animation, fictional periods. No independent visits.'
          : 'User-supplied periods and counts. Origin unverified.',
      ...(moves.length
        ? {
            position_basis:
              'Move each name on the earlier counts, then compare visits at its destination. Differences are fractions of analyzed photos. No causal interpretation.',
            product_moves: moves,
          }
        : {}),
      assumptions:
        'Accepted estimates fixed. Bounds vary unknowns only. Skipped photos excluded. Selection counts are client supplied. No causal claim.',
      sets: [a, b].map((r, i) => ({
        photos: r.photos,
        on_shelf: r.on_shelf,
        off: r.off,
        unknown: r.unknown,
        ...(real ? { selection: real[i].selection ?? null } : {}),
      })),
      ...(real
        ? {
            periods: real.map((r) => ({
              view: r.period.view,
              display: r.period.display,
              start: r.period.start,
              end: r.period.end,
            })),
          }
        : {}),
      ...(control
        ? {
            camera: control.view.camera,
            split: control.draw === 0 ? 'initial' : 'reshuffle',
            draw: control.draw,
            whole_bay: gapSummary(Math.abs(a.on_shelf - b.on_shelf), control.arm),
            largest_zone_gap: control.maxGap,
            reference_each: control.view.reference,
            swaps: control.arm.swaps,
          }
        : {}),
      totals: { on_shelf: total.shelf, outside: total.off, unknown_delta: total.unresolved.change },
      regions: rows,
    }
    downloadJson(
      comparison,
      control
        ? 'sightline-matched-groups.json'
        : trace
          ? 'sightline-synthetic-change.json'
          : 'sightline-survey-change.json',
    )
  }
  return (
    <>
      <section className="panel delta-panel">
        <div className="section-top wrap">
          <div>
            <h2>{real ? 'Earlier → Later' : 'Group A → Group B'}</h2>
            <p>{info}</p>
          </div>
          <div className="delta-actions">
            {control && (
              <>
                <button
                  className="btn"
                  onClick={() => control.select((control.draw % control.arm.examples.length) + 1)}
                >
                  <Shuffle /> Reshuffle pairs
                </button>
                <button className="text-btn" disabled={!control.draw} onClick={() => control.select(0)}>
                  Reset split
                </button>
              </>
            )}
            <button className="text-btn" onClick={download}>
              <Download />
              Export comparison
            </button>
          </div>
        </div>
        {control && (
          <p className="delta-split" role="status">
            {control.draw
              ? 'Reshuffle ' + control.draw + ' of ' + control.arm.examples.length
              : 'Original split'}
            {' · '}
            {a.on_shelf} → {b.on_shelf} on shelf · Largest zone gap {control.maxGap}{' '}
            {control.maxGap === 1 ? 'photo' : 'photos'}
          </p>
        )}
        <div className="delta-summary">
          <Total d={total.shelf} />
          <Total d={total.off} />
          <Total d={total.unresolved} />
        </div>
        {control && <GapDistribution a={a} b={b} arm={control.arm} />}
        <div className="section-top wrap">
          <h3>Share of analyzed photos</h3>
          {products && (
            <div className="switcher" role="group" aria-label="Group the surveys">
              <button aria-pressed={group === 'zone'} onClick={() => set('zone')}>
                By position
              </button>
              <button aria-pressed={group === 'product'} onClick={() => set('product')}>
                By product
              </button>
            </div>
          )}
        </div>
        {control && (
          <p className="delta-leaders">
            Leading zones · A {leaders(a.zones.map((z) => z.count))} · B{' '}
            {leaders(b.zones.map((z) => z.count))} · Targets {leaders(control.view.reference)}
          </p>
        )}
        <div className="delta-chart">
          <div className="delta-labels">
            <span>{group === 'zone' ? 'Position' : 'Product'}</span>
            <span>{real ? 'Earlier' : 'A'}</span>
            <span>{real ? 'Later' : 'B'}</span>
            <span>
              ← Smaller<span> Larger →</span>
            </span>
            <span>Change</span>
          </div>
          {rows.map((d, i) => (
            <button key={i} aria-pressed={index === i} onClick={() => view(index === i ? -1 : i)}>
              <span>
                {group === 'product' ? d.label : d.id}
                {(group === 'product' || d.label) && (
                  <small>{group === 'product' ? d.id : d.label}</small>
                )}
              </span>
              <span>
                {d.before}
                <small>{share(d.beforeShare)}</small>
              </span>
              <span>
                {d.after}
                <small>{share(d.afterShare)}</small>
              </span>
              <span className="delta-track" aria-hidden="true">
                <i
                  style={{ width: percent((0.5 * Math.abs(d.change)) / max, 4) }}
                  className={d.change < 0 ? 'neg' : 'pos'}
                />
              </span>
              <b>{pp(d.change)} pp</b>
            </button>
          ))}
        </div>
        <p className="tiny">
          Each share includes outside and unknown estimates. Changes are percentage points (pp). Pick a
          row to inspect its unknowns
          {group === 'product' ? ' and follow the product across positions' : ''}.
        </p>
        {move && <ProductSteps move={move} before={a.photos} after={b.photos} />}
        {move && trace && <VisitTrail trace={trace} move={move} />}
        <Detail row={selected} />
        {index >= 0 && (
          <button className="text-btn" onClick={() => view(-1)}>
            Check the whole bay
          </button>
        )}
        {!products && real && (
          <p>
            To follow a product, use a unique name for every position and the same set of names in both
            layouts. These counts can be compared by position.
          </p>
        )}
      </section>
      {control && <ControlExplanation {...control} />}
      {real && !trace && (
        <p className="tiny">
          {source}. These are observed differences between photo sets. Neither camera stability nor
          independence is verified. Different sampling or traffic can change the mix.
        </p>
      )}
    </>
  )
}

function ControlExplanation({
  view,
  arm,
  maxGap,
}: {
  view: ViewControl
  arm: ControlArm
  maxGap: number
}) {
  const { swaps: s } = arm
  return (
    <section className="panel delta-explanation">
      <h2>How often did the leading zone change?</h2>
      <p>
        Each pair has the same camera, participant and instructed zone, including looks away. The
        pictures differ. We randomly exchanged the two photos in each pair over{' '}
        {s.draws.toLocaleString('en-US')} repetitions. Reference counts stay fixed. Reshuffle pairs shows
        the first {arm.examples.length} saved draws in order.
      </p>
      <div className="delta-support">
        <div>
          <b>{s.median_max_gap} photos</b>
          <span>Median largest cell gap</span>
        </div>
        <div>
          <b>{s.p95_max_gap} photos</b>
          <span>95th percentile of that gap</span>
        </div>
        <div>
          <b>{share(s.different / s.draws)}</b>
          <span>Different leaders</span>
        </div>
      </div>
      <p>
        In this split the largest gap was {maxGap} {maxGap === 1 ? 'photo' : 'photos'}. Across all
        reshuffles the same zone led both groups {s.same.toLocaleString('en-US')} times and different
        zones led {s.different.toLocaleString('en-US')} times. {s.tied.toLocaleString('en-US')} had at
        least one tie.{' '}
        {s.empty > 0 && (
          <>{s.empty.toLocaleString('en-US')} lacked a shelf estimate in one or both groups. </>
        )}
        Each camera and model uses its own draws. This check describes these {view.pairs} pairs and does
        not predict another store.
      </p>
      <details>
        <summary>Identical references in both groups</summary>
        <div className="delta-refs">
          {[...zones(2, 3), 'Outside'].map((k, i) => (
            <div key={k}>
              <small>{k}</small>
              <strong>{view.reference[i]}</strong>
            </div>
          ))}
        </div>
      </details>
    </section>
  )
}

function ControlDemo() {
  const [data, set] = useState<Control>()
  const [error, fail] = useState('')
  const [camera, choose] = useState(1)
  const [method, change] = useState<'astra' | 'gaze'>('astra')
  const [draw, select] = useState(0)
  useEffect(() => {
    const ctrl = new AbortController()
    api<Control>('/api/comparison-control', 'GET', undefined, ctrl.signal)
      .then(set)
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(explain(e))
      })
    return () => ctrl.abort()
  }, [])
  if (error) return <Notice tone="error">{error}</Notice>
  if (!data) return <Spinner label="Checking the matched pairs…" />
  const view = data.cameras[camera]
  const arm = view.models[method]
  const { a, b } = draw === 0 ? arm : arm.examples[draw - 1]
  const maxGap = Math.max(...a.slice(0, 6).map((n, i) => Math.abs(n - b[i])))
  const source = method === 'astra' ? 'Astra · Codex' : 'Gaze-LLE'
  const count = add(view.reference.slice(0, 6))
  return (
    <>
      <div className="delta-intro">
        <div>
          <h2>Same targets, different photos</h2>
          <p>
            Both groups have{' '}
            <b>
              {count} shelf targets in {view.pairs} staged photos
            </b>
            . Each zone also has the same target count in both groups. Any difference below comes from
            the estimates. No display changed.
          </p>
        </div>
        <div className="delta-choices">
          <div className="switcher" role="group" aria-label="Matched camera">
            {[0, 1].map((i) => (
              <button
                key={i}
                aria-pressed={camera === i}
                onClick={() => {
                  if (camera !== i) select(0)
                  choose(i)
                }}
              >
                Camera {i}
              </button>
            ))}
          </div>
          <div className="switcher" role="group" aria-label="Matched model">
            <button
              aria-pressed={method === 'astra'}
              onClick={() => {
                if (method !== 'astra') select(0)
                change('astra')
              }}
            >
              Astra · Codex
            </button>
            <button
              aria-pressed={method === 'gaze'}
              onClick={() => {
                if (method !== 'gaze') select(0)
                change('gaze')
              }}
            >
              Gaze-LLE
            </button>
          </div>
        </div>
      </div>
      <Comparison
        key={method + camera}
        a={demoCounts(a)}
        b={demoCounts(b)}
        source={source}
        control={{ view, arm, draw, select, maxGap }}
        info={
          view.pairs +
          ' photos per group · ' +
          view.people +
          ' participants · Camera ' +
          camera +
          ' · ' +
          source +
          ' · GOO-Real'
        }
      />
    </>
  )
}

function Custom({ initial, active }: { initial?: string; active: boolean }) {
  const saved = useSavedCounts(active, 'recent', initial)
  const [search, find] = useState(false)
  const started = useRef(false)
  const [pair, set] = useState<Sources>([undefined, undefined])
  const [ok, confirm] = useState(false)
  const slots = useRef<HTMLDivElement>(null)
  const changed = useRef<number | undefined>(undefined)
  useLayoutEffect(() => {
    const i = changed.current
    if (i === undefined) return
    const slot = slots.current?.children[i]
    slot?.querySelector<HTMLElement>(pair[i] ? '[role="status"]' : 'select,button.text-btn')?.focus()
    changed.current = undefined
  }, [pair])
  useEffect(() => {
    const first = saved.reports.find((r) => r.id === initial)?.report
    if (first?.period && !started.current) {
      started.current = true
      set((prev) => (prev[0] ? prev : [first as Comparable, prev[1]]))
    }
  }, [saved.reports, initial])
  const issue = pair[0] && pair[1] ? mismatch(pair[0], pair[1]) : ''
  const values = pair[0] && pair[1] && !issue ? ordered(pair[0], pair[1]) : null
  function pick(index: number, r?: Comparable) {
    started.current = true
    confirm(false)
    changed.current = index
    set((prev) => (index === 0 ? [r, prev[1]] : [prev[0], r]))
  }
  return (
    <>
      {saved.problem && <Notice tone="error">{saved.problem}</Notice>}
      <section className="panel comparison-inputs">
        <div className="section-top wrap">
          <h2>Choose two surveys of one fixed view</h2>
          {!portable && (
            <button className="btn" onClick={() => find(true)}>
              <Search /> Find saved surveys
            </button>
          )}
        </div>
        {search && active && !portable && (
          <FindVisits
            pair={pair}
            close={() => find(false)}
            usePair={(next) => {
              started.current = true
              changed.current = 0
              set(next)
              confirm(false)
              find(false)
            }}
          />
        )}
        <p>
          Under Review counts, include shelf setup and times. On your next visit, choose Reuse a survey
          grid during calibration.{' '}
          {portable
            ? 'Open two Counts JSON files here.'
            : 'Choose from recent saves below, search all dated surveys or open Counts JSON files.'}{' '}
          This check runs in the browser.
        </p>
        <div className="periods" ref={slots}>
          {pair.map((r, i) => (
            <div key={i}>
              <div className="section-top">
                <h3>Survey {i + 1}</h3>
                {r && (
                  <button
                    aria-label={'Remove survey ' + (i + 1)}
                    className="icon"
                    onClick={() => pick(i)}
                  >
                    <X />
                  </button>
                )}
              </div>
              {r ? (
                <div role="status" tabIndex={-1}>
                  <b>
                    {r.period.view} · {r.period.display}
                  </b>
                  <p>
                    {stamp(r.period.start)} to {stamp(r.period.end)}
                  </p>
                  <small>{selectionSummary(r)}</small>
                  <small>
                    {r.model} · {r.version}
                  </small>
                </div>
              ) : (
                <CountPicker
                  saved={saved.reports}
                  label={'Survey ' + (i + 1)}
                  accept={(r) => pick(i, r)}
                />
              )}
            </div>
          ))}
        </div>
        {issue && <Notice tone="warn">{issue}</Notice>}
        {values && (
          <>
            {values.some((r) => !r.selection || r.selection.selected !== r.photos) && (
              <Notice tone="warn">
                {values.some((r) => !r.selection)
                  ? 'At least one report lacks the original selection size.'
                  : 'Some files were skipped.'}{' '}
                Skipped photos are outside the comparison and its bounds. Different exclusions can change
                the result.
              </Notice>
            )}
            <label className="check">
              <input type="checkbox" checked={ok} onChange={(e) => confirm(e.target.checked)} />I checked
              the framing, label meanings, model, collection method and local times. These sets contain
              no overlapping events.
            </label>
            <small>
              Dates, camera names and selection counts are supplied by the operator. JSON can be edited.
              The app cannot verify the origin of a file or detect shared pictures from totals.
            </small>
            {values[0].method === 'manual' && (
              <Notice tone="warn">
                The model behind imported answers is unverified. Compare only answers you know came from
                the same method.
              </Notice>
            )}
          </>
        )}
      </section>
      {values && ok && (
        <Comparison
          a={values[0]}
          b={values[1]}
          real={values}
          source={
            values[0].model +
            ' · ' +
            values[0].version +
            (values[0].method === 'manual' ? ' · Imported answers, origin unverified' : '')
          }
          info={
            values[0].period.view +
            ' · ' +
            values.map((r) => r.period.display + ' (' + r.photos + ')').join(' → ')
          }
        />
      )}
    </>
  )
}

type SurveyTrace = { mapDay?: string; mapReader?: string }
function MovedProducts({ mapDay, mapReader }: SurveyTrace) {
  return (
    <VisitStudy mapDay={mapDay} mapReader={mapReader}>
      {(trace) => {
        const [a, b] = trace.pair.map((r) => r.report)
        const source = a.method === 'manual' ? 'Astra in Codex · Unverified import' : 'Gaze-LLE · Local'
        return (
          <Comparison
            a={a}
            b={b}
            real={[a, b]}
            source={source + ' · ' + a.version}
            info={'Demo drinks · 8 photos per layout · ' + source}
            trace={trace}
          />
        )
      }}
    </VisitStudy>
  )
}

export function CompareSurveys({
  initial,
  example,
  moves,
  mapDay,
  mapReader,
}: SurveyTrace & {
  initial?: string
  example?: string
  moves: boolean
}) {
  const [source, switchTo] = useState(initial ? 'own' : moves && example === 'move' ? 'move' : 'control')
  const own = source === 'own'
  return (
    <main className="page compare-surveys">
      <header className="workspace-top wrap">
        <div>
          <a href="#/photos" className="text-btn">
            <ArrowLeft />
            Photo surveys
          </a>
          <h1>Compare photo counts</h1>
        </div>
        <div className="switcher" role="group" aria-label="Comparison source">
          <button aria-pressed={source === 'control'} onClick={() => switchTo('control')}>
            <Repeat2 />
            Matched example
          </button>
          {moves && (
            <button aria-pressed={source === 'move'} onClick={() => switchTo('move')}>
              Moved products
            </button>
          )}
          <button aria-pressed={own} onClick={() => switchTo('own')}>
            My surveys
          </button>
        </div>
      </header>
      <div className="delta-flow">
        {source === 'control' && <ControlDemo />}
        {source === 'move' && <MovedProducts {...{ mapDay, mapReader }} />}
        <div hidden={!own}>
          <Custom initial={initial} active={own} />
        </div>
      </div>
    </main>
  )
}
