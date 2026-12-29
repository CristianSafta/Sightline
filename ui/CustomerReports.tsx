import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, Trash2 } from 'lucide-react'
import { api, explain } from './api'
import { SavedPaths } from './VisitExplorer'
import { CompareVisits } from './CompareVisits'
import { vulnerability } from './CountViews'
import { reviewLooks } from './lookReview'
import { Confirm, Notice, Spinner } from './kit'
import { when } from './utils'
import { downloadJson } from './portable'
import {
  items,
  looks,
  reaches,
  readerLabel,
  reportPath,
  sourceLabel,
  toDownload,
  visitSummary,
  type SavedTable,
  type VisitTable,
} from './visitReport'

const pageSize = 10

export function downloadVisitCounts(report: VisitTable) {
  downloadJson(toDownload(report), 'Sightline-visit-counts.json')
}
export function VisitTotals({ report }: { report: VisitTable }) {
  const s = visitSummary(report.counts)
  return (
    <div className="vw-counts">
      <div className="sh-line">
        <h3>
          {s.total} {s.total === 1 ? 'visit' : 'visits'} · {sourceLabel[report.source]}
        </h3>
        <span className="badge">{readerLabel[report.reader]}</span>
      </div>
      <div className="vw-summary">
        <div>
          <strong>
            {s.same}
            <span> / {s.paired}</span>
          </strong>
          <p>same row among resolved look and reach pairs</p>
        </div>
        <div>
          <strong>
            {s.noLink}
            <span> / {s.total}</span>
          </strong>
          <p>without two named shelf rows</p>
        </div>
        <div>
          <strong>
            {s.returns}
            <span> / {s.total}</span>
          </strong>
          <p>item seen out and back</p>
        </div>
      </div>
      <table className="vw-matrix" aria-label="Look by subsequent reach">
        <thead>
          <tr>
            <th scope="col">First look</th>
            <th scope="col">Reach up</th>
            <th scope="col">Reach down</th>
          </tr>
        </thead>
        <tbody>
          {s.matrix.map((line, i) => (
            <tr key={i}>
              <th scope="row">{i ? 'Lower' : 'Upper'}</th>
              {line.map((n, j) => (
                <td key={j} className={i === j ? 'vw-agree' : ''}>
                  {n}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        {s.crossed} crossed rows · {s.noReach} without a visible reach · {s.unknown} with at least one
        unclear field. Counts can overlap.
      </p>
      <p>
        {s.held} held out without a visible return · {s.noLift} without a visible lift · {s.noItemCall}{' '}
        unclear item outcomes.
      </p>
      <p className="lr-hint">{vulnerability(reviewLooks(report.counts))}</p>
      <SavedPaths report={report} />
      <details className="vw-more">
        <summary>All recorded combinations</summary>
        <div className="vw-scroll">
          <table aria-label="All visit counts">
            <thead>
              <tr>
                {['First look', 'Reach', 'Item', 'Count'].map((t) => (
                  <th scope="col" key={t}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {report.counts.map((c) => (
                <tr key={c.look + c.reach + c.item}>
                  <td>{looks[c.look]}</td>
                  <td>{reaches[c.reach]}</td>
                  <td>{items[c.item]}</td>
                  <td>{c.n}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}

export function SavedVisits({ query = '' }: { query?: string }) {
  const [page, change] = useState(0)
  const [rows, setRows] = useState<SavedTable[] | null>(null)
  const [retry, bump] = useState(0)
  const [error, fail] = useState('')
  const [remove, ask] = useState<SavedTable | null>(null)
  useEffect(() => {
    const c = new AbortController()
    fail('')
    setRows(null)
    api<SavedTable[]>(
      reportPath + '?limit=' + (pageSize + 1) + '&offset=' + pageSize * page,
      'GET',
      undefined,
      c.signal,
    )
      .then((data) => {
        if (c.signal.aborted) return
        if (!data.length && page > 0) change(page - 1)
        else setRows(data)
      })
      .catch((e) => {
        if (!c.signal.aborted) fail(explain(e))
      })
    return () => c.abort()
  }, [page, retry])
  const title = 'Shopper visit counts'
  if (query && !title.toLowerCase().includes(query.trim().toLowerCase())) return null
  if (error)
    return (
      <Notice tone="error">
        {error}{' '}
        <button className="text-btn" onClick={() => bump((v) => v + 1)}>
          Retry visit counts
        </button>
      </Notice>
    )
  if (!rows) return <Spinner label="Checking saved visits…" />
  if (!rows.length) return null
  return (
    <section className="sh-sheet vw-saved">
      <div className="sh-line">
        <h2>{title}</h2>
        {(page > 0 || rows.length > pageSize) && (
          <div className="inline">
            <button
              className="icon"
              aria-label="Previous visit reports"
              disabled={!page}
              onClick={() => change(page - 1)}
            >
              <ChevronLeft />
            </button>
            <span>Page {page + 1}</span>
            <button
              className="icon"
              aria-label="Next visit reports"
              disabled={rows.length <= pageSize}
              onClick={() => change(page + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        )}
      </div>
      {rows.slice(0, pageSize).map((r, i) => (
        <details className="vw-saved-row" key={r.id}>
          <summary>
            {page * pageSize + i + 1}. {sourceLabel[r.source]} · {r.total}{' '}
            {r.total === 1 ? 'visit' : 'visits'} · {when(r.created)}
          </summary>
          <VisitTotals report={r} />
          <div className="inline wrap">
            <CompareVisits initial={r} />
            <button className="btn small-btn" onClick={() => downloadVisitCounts(r)}>
              <Download /> Counts JSON
            </button>
            <button className="text-btn red" onClick={() => ask(r)}>
              <Trash2 /> Delete visit report
            </button>
          </div>
        </details>
      ))}
      {remove && (
        <Confirm
          title="Delete visit report?"
          explain={
            'The ' +
            remove.total +
            ' saved observations from ' +
            when(remove.created) +
            ' will be removed from this computer. Downloaded copies are unaffected.'
          }
          action="Delete report"
          onClose={() => ask(null)}
          onAccept={async () => {
            await api(reportPath + '/' + remove.id, 'DELETE')
            bump((v) => v + 1)
          }}
        />
      )}
    </section>
  )
}
