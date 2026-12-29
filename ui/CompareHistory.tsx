import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { api, explain } from './api'
import { Spinner, Notice } from './kit'
import { reviews } from './compareWords'
import { when } from './utils'
import { readerLabel, reportPath, sourceLabel, type SavedTable } from './visitReport'

const limit = 6

export function CompareHistory({
  side,
  pick,
  cancel,
}: {
  side: 'A' | 'B'
  pick: (r: SavedTable) => void
  cancel: () => void
}) {
  const title = useRef<HTMLHeadingElement>(null)
  const [page, turn] = useState(0)
  const [retry, again] = useState(0)
  const [result, set] = useState<{ page: number; retry: number; rows: SavedTable[]; error?: string }>()
  useLayoutEffect(() => {
    const h = title.current
    if (!h) return
    h.focus({ preventScroll: true })
    h.scrollIntoView({ block: 'center' })
  }, [page, retry])
  useEffect(() => {
    const c = new AbortController()
    api<SavedTable[]>(
      reportPath + '?limit=' + (limit + 1) + '&offset=' + page * limit,
      'GET',
      undefined,
      c.signal,
    )
      .then((rows) => {
        if (c.signal.aborted) return
        if (!rows.length && page) turn(page - 1)
        else set({ page, retry, rows })
      })
      .catch((e) => {
        if (!c.signal.aborted) set({ page, retry, rows: [], error: explain(e) })
      })
    return () => c.abort()
  }, [page, retry])
  const loaded = result?.page === page && result?.retry === retry ? result : null
  return (
    <div className="vc-history">
      <div className="sh-line">
        <h3 tabIndex={-1} ref={title}>
          Pick a saved report for {side} · Page {page + 1}
        </h3>
        <button type="button" className="text-btn" onClick={cancel}>
          Keep previous choice
        </button>
      </div>
      {!loaded ? (
        <Spinner label="Reading saved reports…" />
      ) : loaded.error ? (
        <Notice tone="error">
          {loaded.error}{' '}
          <button className="text-btn" onClick={() => again(retry + 1)}>
            Try again
          </button>
        </Notice>
      ) : !loaded.rows.length ? (
        <p>There are no saved visit reports here. You can open a Counts JSON file instead.</p>
      ) : (
        <div className="vc-list">
          {loaded.rows.slice(0, limit).map((row, i) => (
            <button key={row.id} onClick={() => pick(row)}>
              <b>
                {page * limit + i + 1}. {sourceLabel[row.source]} · {reviews(row.total)}
              </b>
              <span>
                {readerLabel[row.reader]} · {when(row.created)}
              </span>
              <ChevronRight size={16} />
            </button>
          ))}
          {(page > 0 || loaded.rows.length > limit) && (
            <div className="inline">
              <button
                className="icon"
                disabled={!page}
                onClick={() => turn(page - 1)}
                aria-label="Earlier page of saved reports"
              >
                <ChevronLeft />
              </button>
              <span aria-hidden="true">{page + 1}</span>
              <button
                className="icon"
                disabled={loaded.rows.length <= limit}
                onClick={() => turn(page + 1)}
                aria-label="Next page of saved reports"
              >
                <ChevronRight />
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
