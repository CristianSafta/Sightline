import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  Download,
  Eye,
  FileUp,
  Hand,
  Info,
  Layers3,
  MoveRight,
  Package,
  RotateCcw,
  X,
} from 'lucide-react'
import { Dialog, Notice } from './kit'
import { CountViews } from './CountViews'
import { CompareVisits } from './CompareVisits'
import study from '../docs/customer.json'
import { describe, episodeLink, endingInfo, type Episode } from './customer'
import { downloadJson } from './portable'
import { readerLabel, sourceLabel, toDownload, type Count, type VisitTable } from './visitReport'
import {
  codeVisit,
  countExamples,
  flowLayout,
  headings,
  included,
  parseCounts,
  pathHeight,
  possibleLinks,
  stages,
  type Band,
  type Filters,
  type PathNode,
} from './visitPaths'
import './visitExplorer.css'

function Ribbon({ bands, unit }: { bands: Band[]; unit: number }) {
  return (
    <svg
      className="vp-ribbon"
      aria-hidden="true"
      viewBox={'0 0 100 ' + pathHeight}
      preserveAspectRatio="none"
    >
      {bands.map((b) => {
        const a = b.y1,
          z = b.y2,
          h = unit * b.n
        return (
          <path
            key={b.code}
            data-active={b.active > 0}
            data-start={b.code[0]}
            d={`M0 ${a} C42 ${a} 58 ${z} 100 ${z} V${z + h} C58 ${z + h} 42 ${a + h} 0 ${a + h}Z`}
          />
        )
      })}
    </svg>
  )
}

function LinkRange({ counts }: { counts: Count[] }) {
  const p = possibleLinks(counts)
  const [trial, move] = useState<number | null>(null)
  if (!p)
    return (
      <p className="vp-caption">
        No visits have both a named first row and a named reach. The two-row comparison needs both.
      </p>
    )
  const x = trial === null ? p.observed : Math.min(p.hi, Math.max(p.lo, trial))
  const choice = p.make(x)
  return (
    <div className="vp-limits">
      <div>
        <div className="sh-kicker">
          Same totals · {p.n} resolved {p.n === 1 ? 'pair' : 'pairs'}
        </div>
        <h3>{p.lo === p.hi ? 'Only one pairing count fits.' : 'What did the heatmap leave out?'}</h3>
        <p>
          In the full report, {p.upperLooks} first {p.upperLooks === 1 ? 'look' : 'looks'} and{' '}
          {p.upperHands} {p.upperHands === 1 ? 'reach' : 'reaches'} went to the upper row among the {p.n}{' '}
          resolved pairs.{' '}
          <b>
            {p.same} {p.same === 1 ? 'pair matched' : 'pairs matched'}.
          </b>
        </p>
        {p.lo !== p.hi && (
          <p>
            Keep both row totals fixed. Under a random pairing, <b>{Number(p.shuffled.toFixed(2))}</b>{' '}
            matches are expected on average. Move the slider to try every feasible count.
          </p>
        )}
        <small>
          This comparison uses all visits with two named rows. It leaves out the item state and ignores
          the filters above.
        </small>
      </div>
      <div>
        <div className="vp-row">
          <b>
            {x === p.observed ? 'Recorded' : 'Hypothetical'} · {choice.same} / {p.n} same row
          </b>
          {p.lo !== p.hi && (
            <button className="text-btn" disabled={x === p.observed} onClick={() => move(null)}>
              <RotateCcw size={13} />
              Reset
            </button>
          )}
        </div>
        <table aria-label="Row pairs with the same totals">
          <thead>
            <tr>
              <th scope="col">First look</th>
              <th scope="col">Reach up</th>
              <th scope="col">Reach down</th>
            </tr>
          </thead>
          <tbody>
            {choice.table.map((row, i) => (
              <tr key={i}>
                <th scope="row">{i ? 'Lower' : 'Upper'}</th>
                {row.map((v, j) => (
                  <td key={j} data-on={i === j}>
                    {v}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {p.lo !== p.hi && (
          <label className="vp-slider">
            {p.make(p.lo).same}
            <input
              aria-label="Same-row matches with unchanged totals"
              type="range"
              min={p.make(p.lo).same}
              max={p.make(p.hi).same}
              step="2"
              value={choice.same}
              onChange={(e) => move(p.lo + (Number(e.target.value) - p.make(p.lo).same) / 2)}
            />
            {p.make(p.hi).same}
          </label>
        )}
      </div>
    </div>
  )
}

type Examples = { rows: Episode[]; method: 'split' | 'joint' }

function ObservationList({ subset, selection }: { subset: Examples; selection: Filters }) {
  const rows = subset.rows.filter((r) => included(codeVisit(r[subset.method]), selection))
  return (
    <div className="vp-details">
      <div className="vp-row">
        <h3>{rows.length === 1 ? 'Matching visit' : 'Matching visits'}</h3>
        <small>Open a row to see the original pictures and answers.</small>
      </div>
      <div className="vp-list">
        {rows.map((r) => {
          const code = r[subset.method]
          const [eye, hand, item] = describe(code)
          return (
            <a
              key={r.id}
              href={episodeLink(r, subset.method === 'joint' ? 'readings&reader=joint' : 'readings')}
            >
              <small>{String(study.episodes.indexOf(r) + 1).padStart(2, '0')}</small>
              <b>{eye}</b>
              <MoveRight size={15} />
              <b>{hand}</b>
              <span>{item}</span>
              <small>Script · {endingInfo(r)}</small>
              <ArrowRight size={15} />
            </a>
          )
        })}
      </div>
    </div>
  )
}

function VisitPaths({ counts, examples }: { counts: Count[]; examples?: Examples }) {
  const [selection, filter] = useState<Filters>({})
  const layout = flowLayout(counts, selection)
  const limited = Object.keys(selection).length > 0
  function toggle(node: PathNode) {
    const next = { ...selection }
    if (node.chosen) delete next[node.stage]
    else Object.assign(next, { [node.stage]: node.code })
    filter(next)
  }
  const icons = [Eye, Hand, Package]
  return (
    <CountViews counts={counts} split={examples?.method === 'split'}>
      <div className="vp-row">
        <div className="vp-matches" aria-live="polite">
          <strong>
            {layout.selected}
            <em> / {layout.total}</em>
          </strong>
          <span>
            {limited ? 'matching' : 'reviewed'} {layout.selected === 1 ? 'visit' : 'visits'}
          </span>
        </div>
        <button className="text-btn" disabled={!limited} onClick={() => filter({})}>
          <RotateCcw size={14} />
          Clear filters
        </button>
      </div>
      <div className="vp-graph" style={{ '--flow-height': pathHeight + 'px' } as React.CSSProperties}>
        {layout.columns.map((nodes, j) => {
          const Icon = icons[j]
          return (
            <div className="vp-part" key={stages[j]}>
              <div
                className="vp-column"
                role="group"
                aria-label={'Filter by ' + headings[stages[j]].toLowerCase()}
              >
                <h4>
                  <Icon size={15} />
                  {headings[stages[j]]}
                </h4>
                <div className="vp-nodes">
                  {nodes.map((node) => (
                    <button
                      key={node.code}
                      style={
                        {
                          top: node.y + 'px',
                          '--node-height': Math.max(39, node.n * layout.unit + 10) + 'px',
                        } as React.CSSProperties
                      }
                      aria-pressed={node.chosen}
                      disabled={!node.enabled}
                      data-side={node.stage === 'look' ? node.code : undefined}
                      onClick={() => toggle(node)}
                    >
                      <span>{node.name}</span>
                      <b>
                        {node.active}
                        {limited && <small> / {node.n}</small>}
                      </b>
                    </button>
                  ))}
                </div>
              </div>
              {j !== 2 && <Ribbon bands={layout.ribbons[j]} unit={layout.unit} />}
            </div>
          )
        })}
      </div>
      <p className="vp-caption">
        Choose a box in any column to follow those visits. Select it again to clear it.{' '}
        {limited
          ? 'Counts show matches out of the original total in each box.'
          : 'Only observed answers appear.'}{' '}
        An unclear answer stays separate.
      </p>
      {examples && <ObservationList subset={examples} selection={selection} />}
      <LinkRange counts={counts} />
    </CountViews>
  )
}

export function SavedPaths({ report }: { report: VisitTable }) {
  const [open, show] = useState(false)
  return (
    <>
      <button className="text-btn" onClick={() => show(true)}>
        <Layers3 size={15} />
        Explore these counts <ArrowRight size={15} />
      </button>
      {open && (
        <Dialog title="Visit paths" close={() => show(false)} wide className="vp-dialog">
          <div className="vp-panel">
            <small>
              {sourceLabel[report.source]} · {readerLabel[report.reader]} · Counts only
            </small>
            <VisitPaths counts={report.counts} />
          </div>
        </Dialog>
      )}
    </>
  )
}

const groups = ['All 14', 'Pair 1', 'Pair 2']
export function VisitExplorer() {
  const [i, group] = useState(0)
  const [method, pick] = useState<Examples['method']>('split')
  const [opened, set] = useState<VisitTable | null>(null)
  const [error, fail] = useState('')
  const [key, change] = useState(0)
  const run = useRef(0)
  const field = useRef<HTMLInputElement>(null)
  useEffect(
    () => () => {
      run.current++
    },
    [],
  )
  function load(data: VisitTable | null) {
    run.current++
    change((k) => k + 1)
    fail('')
    set(data)
  }
  async function open(file: File) {
    const id = ++run.current
    try {
      if (!file.size || file.size > 32768) throw Error()
      const result = parseCounts(await file.text())
      if (id === run.current) load(result)
    } catch {
      if (id === run.current)
        fail(
          'The file did not pass the count checks. Choose an unchanged Counts JSON from a visit report. The current view is unchanged.',
        )
    }
  }
  const rows = study.episodes.filter(
    (e) => i === 0 || (e.reference[2] === 'R' && (e.reference[0] === e.reference[1]) === (i === 1)),
  )
  const examples = { rows, method }
  const data: VisitTable = opened ?? {
    source: 'sample',
    reader: 'import',
    counts: countExamples(rows, method),
  }
  return (
    <div className="vp-page">
      <section className="sh-sheet vp-panel">
        <div className="vp-row">
          {!opened ? (
            <>
              <div className="sh-choices" aria-label="Group of examples">
                {groups.map((g, k) => (
                  <button key={g} onClick={() => group(k)} aria-pressed={k === i}>
                    {g}
                  </button>
                ))}
              </div>
              <select
                aria-label="Recorded reading procedure"
                value={method}
                onChange={(e) => pick(e.target.value as Examples['method'])}
              >
                <option value="split">Separate readings</option>
                <option value="joint">All five together</option>
              </select>
            </>
          ) : (
            <div className="vp-row">
              <b>
                Opened counts · {sourceLabel[opened.source]} · {readerLabel[opened.reader]}
              </b>
              <button className="text-btn" onClick={() => load(null)}>
                <X size={14} />
                Close file
              </button>
            </div>
          )}
          <div className="vp-row">
            <input
              ref={field}
              type="file"
              aria-label="Visit counts file"
              accept=".json,application/json"
              hidden
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) void open(file)
              }}
            />
            <CompareVisits initial={opened} />
            <button className="btn small-btn" onClick={() => field.current?.click()}>
              <FileUp />
              Open counts
            </button>
            <button
              className="btn small-btn"
              onClick={() => downloadJson(toDownload(data), 'Sightline-visit-counts.json')}
            >
              <Download />
              Counts JSON
            </button>
          </div>
        </div>
        {error && <Notice tone="warn">{error}</Notice>}
        <div className="vp-explain">
          <Info size={16} />
          <p>
            {opened
              ? 'This file stays in the tab. The aggregate counts contain no pictures. The app can check the format and totals, but cannot verify who made the observations.'
              : method === 'split'
                ? 'Recorded Astra answers from two opening pictures and seven endings. These are combinations of shared animation segments. Each visit contributes one path.'
                : 'In three sessions the last picture was opened twice. We kept their replies for inspection and counted those visits as unclear.'}
          </p>
        </div>
        <VisitPaths
          counts={data.counts}
          examples={opened ? undefined : examples}
          key={opened ? 'file' + key : method + i}
        />
      </section>
      <a className="text-btn" href="#/shopper?view=try">
        Count a new visit <ArrowRight size={15} />
      </a>
    </div>
  )
}
