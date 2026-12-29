import { useEffect, useRef, useState } from 'react'
import { Check, ChevronLeft, ChevronRight, Plus, Search, X } from 'lucide-react'
import { api, explain, methodName } from './api'
import { type Comparable, mismatch, validateCounts } from './comparison'
import { Dialog, Notice, Spinner } from './kit'
import type { SavedPhotoReport } from './photo'
import './findVisits.css'

type Estimator = Pick<Comparable, 'method' | 'model' | 'version'>
type Filters = { view: string; estimator?: Estimator; start: string; end: string }
type Query = { filters: Filters; offset: number }
type History = {
  dated: number
  undated: number
  matched: number
  views: string[]
  estimators: Estimator[]
  items: SavedPhotoReport[]
}
type Picked = { id?: string; title?: string; report: Comparable }
type Results = Omit<History, 'items'> & { items: { id: string; title: string; report: Comparable }[] }
const limit = 6
const empty: Filters = { view: '', start: '', end: '' }
const initial = { filters: empty, offset: 0 }
const key = (e?: Estimator) => (e ? JSON.stringify([e.method, e.model, e.version]) : '')
const label = (e: Estimator) =>
  (e.model.startsWith(methodName[e.method]) ? e.model : methodName[e.method] + ' · ' + e.model) +
  ' · ' +
  e.version

function windowLabel({ period: { start, end } }: Comparable) {
  return (
    start.replace('T', ' ') +
    ' – ' +
    (start.slice(0, 10) === end.slice(0, 10) ? end.slice(11) : end.replace('T', ' '))
  )
}

function useVisitPage() {
  const [query, submit] = useState<Query>(initial)
  const [options, setOptions] = useState<Pick<History, 'views' | 'estimators'>>({
    views: [],
    estimators: [],
  })
  const [result, setResult] = useState<{ query: Query; page?: Results; error?: string }>()
  useEffect(() => {
    const ctrl = new AbortController()
    const { view, start, end, estimator } = query.filters
    api<History>(
      '/api/photos/history',
      'POST',
      {
        view: view || undefined,
        start: start || undefined,
        end: end || undefined,
        method: estimator?.method,
        model: estimator?.model,
        version: estimator?.version,
        limit,
        offset: query.offset,
      },
      ctrl.signal,
    )
      .then((page) => {
        if (ctrl.signal.aborted) return
        setOptions({ views: page.views, estimators: page.estimators })
        // Another tab may have removed the last item on this page.
        if (query.offset && query.offset >= page.matched) {
          const offset = Math.floor(Math.max(0, page.matched - 1) / limit) * limit
          submit((active) => (active === query ? { ...query, offset } : active))
          return
        }
        const items = page.items.map(({ id, title, report }) => ({
          id,
          title,
          report: validateCounts(report),
        }))
        setResult({ query, page: { ...page, items } })
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setResult({ query, error: explain(e) })
      })
    return () => ctrl.abort()
  }, [query])

  return { query, submit, options, current: result?.query === query ? result : undefined }
}

export function FindVisits({
  pair,
  close,
  usePair,
}: {
  pair: [Comparable | undefined, Comparable | undefined]
  close: () => void
  usePair: (next: [Comparable, Comparable]) => void
}) {
  // A Library link can finish loading its first survey after this dialog opens.
  // Once the operator edits the pair, keep that draft until they use or cancel it.
  const [draft, setPicked] = useState<(Picked | undefined)[]>()
  const picked: (Picked | undefined)[] = draft ?? pair.map((report) => report && { report })
  const [filters, edit] = useState(empty)
  const { query, submit, options, current } = useVisitPage()
  const changed = filters !== query.filters
  const status = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (current && query !== initial && !changed) status.current?.focus()
  }, [current, query, changed])

  const [first, second] = picked
  const issue = first && second ? mismatch(first.report, second.report) : ''
  const invalid = filters.start && filters.end && filters.start >= filters.end
  const page = current?.page
  const views = [...options.views]
  const estimators = [...options.estimators]
  // Preserve an active filter even if a refresh no longer sees that value in the library.
  if (filters.view && !views.includes(filters.view)) views.push(filters.view)
  if (filters.estimator && !estimators.some((e) => key(e) === key(filters.estimator)))
    estimators.push(filters.estimator)

  function pick(slot: number, row?: Picked) {
    setPicked(picked.map((item, i) => (i === slot ? row : item)))
  }
  return (
    <Dialog title="Find saved surveys" className="find-visits" close={close} wide>
      <div className="dialog-body">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (!invalid) submit({ filters, offset: 0 })
          }}
          onReset={() => {
            edit(empty)
            submit({ filters: empty, offset: 0 })
          }}
        >
          <div className="visit-filters">
            <label>
              Shelf and camera
              <select value={filters.view} onChange={(e) => edit({ ...filters, view: e.target.value })}>
                <option value="">All views</option>
                {views.map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Estimator
              <select
                value={key(filters.estimator)}
                onChange={(e) =>
                  edit({
                    ...filters,
                    estimator: estimators.find((m) => key(m) === e.target.value),
                  })
                }
              >
                <option value="">All versions</option>
                {estimators.map((e) => (
                  <option key={key(e)} value={key(e)}>
                    {label(e)}
                  </option>
                ))}
              </select>
            </label>
            {(['start', 'end'] as const).map((field) => (
              <label key={field}>
                {field === 'start' ? 'Start time' : 'End time'}
                <input
                  type="datetime-local"
                  value={filters[field]}
                  max="9999-12-31T23:59"
                  onChange={(e) => edit({ ...filters, [field]: e.target.value })}
                />
              </label>
            ))}
          </div>
          <div className="visit-tools">
            <small>
              Times are optional. The entire survey must fit within the range in store-local time.
            </small>
            <button className="text-btn" type="reset">
              Reset
            </button>
            <button className="btn" disabled={!!invalid} type="submit">
              <Search /> Search
            </button>
          </div>
        </form>
        <div ref={status} className="visit-status" tabIndex={-1} role="status">
          {invalid ? (
            'Set the end after the start.'
          ) : changed ? (
            'Filters changed. Search to update the list.'
          ) : !current ? (
            <Spinner label="Searching saved surveys…" />
          ) : !page ? (
            <Notice tone="error">{current.error} Try searching again.</Notice>
          ) : (
            <>
              <b>
                {page.matched} of {page.dated} dated surveys
              </b>
              <small>{page.undated} undated excluded</small>
              {page.matched > 0 && (
                <small className="visit-page">
                  {query.offset + 1}–{query.offset + page.items.length} · Newest first
                </small>
              )}
            </>
          )}
        </div>
        {page &&
          !changed &&
          (page.items.length ? (
            <>
              <div className="visit-results" role="group" aria-label="Matching surveys">
                {page.items.map(({ id, title, report }) => {
                  const selected = picked.findIndex((item) =>
                    item?.id
                      ? item.id === id
                      : item && JSON.stringify(item.report) === JSON.stringify(report),
                  )
                  const full = !!(first && second)
                  return (
                    <button
                      key={id}
                      aria-pressed={selected >= 0}
                      disabled={full && selected < 0}
                      onClick={() =>
                        selected >= 0 ? pick(selected) : pick(first ? 1 : 0, { id, title, report })
                      }
                    >
                      {selected >= 0 ? <Check /> : <Plus />}
                      <span>
                        <b>{title}</b>
                        <small>
                          {report.period.view} · {report.period.display}
                        </small>
                      </span>
                      <span>
                        {windowLabel(report)}
                        <small>
                          {report.photos} {report.photos === 1 ? 'photo' : 'photos'} · {report.unknown}{' '}
                          unknown
                        </small>
                      </span>
                      <small>{label(report)}</small>
                    </button>
                  )
                })}
              </div>
              {page.matched > limit && (
                <div className="visit-pager">
                  <button
                    className="btn small-btn"
                    disabled={!query.offset}
                    onClick={() => submit({ filters, offset: query.offset - limit })}
                  >
                    <ChevronLeft /> Previous
                  </button>
                  <button
                    className="btn small-btn"
                    disabled={query.offset + limit >= page.matched}
                    onClick={() => submit({ filters, offset: query.offset + limit })}
                  >
                    Next <ChevronRight />
                  </button>
                </div>
              )}
            </>
          ) : (
            <p>
              {page.dated
                ? 'No surveys match. Try a wider time range or reset the filters.'
                : 'Save a photo survey with shelf setup and times to find it here.'}
            </p>
          ))}
      </div>
      <footer className="dialog-footer">
        <div className="visit-picks">
          {picked.map((row, i) => (
            <div key={i}>
              {row ? (
                <>
                  <span>
                    <b>{row.title ?? row.report.period.view + ' · ' + row.report.period.display}</b>
                    <small>{windowLabel(row.report)}</small>
                  </span>
                  <button
                    className="icon"
                    aria-label={'Remove pick ' + (i + 1)}
                    onClick={() => {
                      pick(i)
                      status.current?.focus()
                    }}
                  >
                    <X />
                  </button>
                </>
              ) : (
                <small>Choose survey {i + 1}</small>
              )}
            </div>
          ))}
        </div>
        <button
          className="btn primary"
          disabled={!!issue || !first || !second}
          onClick={() => first && second && !issue && usePair([first.report, second.report])}
        >
          Use 2 surveys
        </button>
        <small role="status" className={issue ? 'visit-issue' : ''}>
          {issue ||
            (first && second
              ? 'Remove a pick to replace it.'
              : 'Choose two surveys from the same view. Your picks stay when you search.')}
        </small>
      </footer>
    </Dialog>
  )
}
