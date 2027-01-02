import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ChevronDown,
  ChevronUp,
  Download,
  Eye,
  FileUp,
  Hand,
  Layers3,
  MoveRight,
  Package,
  RotateCcw,
  X,
} from 'lucide-react'
import { Dialog, Notice } from './kit'
import { CountViews } from './CountViews'
import study from '../docs/customer.json'
import { describe, episodeLink, endingInfo, type Episode } from './customer'
import { downloadJson } from './portable'
import {
  readerLabel,
  sourceLabel,
  toDownload,
  visitSummary,
  type Count,
  type VisitTable,
} from './visitReport'
import {
  codeVisit,
  countExamples,
  flowLayout,
  headings,
  included,
  parseCounts,
  pathHeight,
  stages,
  type Band,
  type Filters,
  type PathNode,
} from './visitPaths'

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

const scripted = visitSummary(countExamples(study.episodes, 'reference'))
const separate = visitSummary(countExamples(study.episodes, 'split'))
const together = visitSummary(countExamples(study.episodes, 'joint'))

function ExperimentTotals() {
  const outcomes = [
    ['Same row', 'same'],
    ['Other row', 'crossed'],
    ['No reach', 'noReach'],
    ['Unclear', 'unknown'],
  ] as const
  return (
    <div className="vp-summary">
      <div className="vp-finding">
        <div className="sh-kicker">{scripted.total} scripted visits</div>
        <h2>
          <strong>
            {scripted.crossed} of {scripted.paired}
          </strong>{' '}
          reaches went to a different row than the one the shopper looked at first.
        </h2>
        <p>In {scripted.noReach} visits, the shopper didn’t reach at all.</p>
      </div>
      <div>
        <table className="vp-totals" aria-label="Astra readings of the same scripted visits">
          <thead>
            <tr>
              <th scope="col">Reach</th>
              <th scope="col">Look and hand separately</th>
              <th scope="col">All five pictures together</th>
            </tr>
          </thead>
          <tbody>
            {outcomes.map(([name, key]) => (
              <tr key={key}>
                <th scope="row">{name}</th>
                <td>{separate[key]}</td>
                <td>{together[key]}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Total visits</th>
              <td>{separate.total}</td>
              <td>{together.total}</td>
            </tr>
          </tfoot>
        </table>
        <p className="vp-note">
          Astra’s answers matched all {scripted.total} scripts both ways. We marked {together.unknown}{' '}
          visits as unclear because Astra viewed the last picture twice.
        </p>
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
  const [details, expand] = useState(false)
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
  const data: VisitTable = opened ?? {
    source: 'sample',
    reader: 'import',
    counts: countExamples(rows, method),
  }
  return (
    <div className="vp-page">
      <section className="sh-sheet vp-panel">
        {!opened && <ExperimentTotals />}
        <div className="vp-row vp-tools">
          {opened ? (
            <div className="vp-row">
              <b>
                Opened counts · {sourceLabel[opened.source]} · {readerLabel[opened.reader]}
              </b>
              <button className="text-btn" onClick={() => load(null)}>
                <X size={14} />
                Close file
              </button>
            </div>
          ) : (
            <button className="text-btn" aria-expanded={details} onClick={() => expand(!details)}>
              {details ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              Visit details
            </button>
          )}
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
          <button className="text-btn" onClick={() => field.current?.click()}>
            <FileUp size={15} />
            Open counts
          </button>
        </div>
        {error && <Notice tone="warn">{error}</Notice>}
        {(opened || details) && (
          <>
            <div className="vp-row">
              {opened ? (
                <small>
                  This file stays in this tab. It contains counts only. Sightline cannot verify the
                  observations.
                </small>
              ) : (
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
              )}
              <button
                className="btn small-btn"
                onClick={() => downloadJson(toDownload(data), 'Sightline-visit-counts.json')}
              >
                <Download />
                Counts JSON
              </button>
            </div>
            <VisitPaths
              counts={data.counts}
              examples={opened ? undefined : { rows, method }}
              key={opened ? 'file' + key : method + i}
            />
          </>
        )}
      </section>
    </div>
  )
}
