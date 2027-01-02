import { useEffect, useState } from 'react'
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  History as Clock,
  Search,
  Trash2,
  Video,
} from 'lucide-react'
import { api, ApiError, explain } from '../api'
import { Dialog, Notice, Spinner } from '../kit'
import { seconds } from '../utils'
import {
  base,
  dateLabel,
  methodLabel,
  providers,
  route,
  running,
  status,
  videoPath,
  type Visit,
  type Records,
} from './data'

export function RemoveReport({
  visit,
  close,
  removed,
}: {
  visit: Visit
  close: () => void
  removed: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function discard() {
    setBusy(true)
    try {
      await api(base + '/' + visit.id, 'DELETE')
      removed()
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) return removed()
      setError(explain(err))
      setBusy(false)
    }
  }
  return (
    <Dialog
      title="Delete report?"
      close={() => {
        if (!busy) close()
      }}
    >
      <div className="dialog-body stack-gap">
        <p className="sl-wrap">
          Deleting <b>{visit.title}</b> removes both model results and the saved video if no other report
          uses it. Your original file stays intact.
        </p>
        {error && <Notice tone="error">{error}</Notice>}
      </div>
      <footer className="sl-dialog-actions">
        <button className="btn" disabled={busy} onClick={close}>
          Keep report
        </button>
        <button className="btn danger" disabled={busy} onClick={() => void discard()}>
          <Trash2 /> Delete report
        </button>
      </footer>
    </Dialog>
  )
}

function Row({ r, remove }: { r: Visit; remove?: () => void }) {
  const state = status(r)
  return (
    <div className="sl-record">
      <a href={route(r.id)}>
        <div className="sl-thumb">
          <img src={videoPath(r.media_id, 'frame.webp')} alt="" loading="lazy" />
          <span>{seconds(r.duration_ms)}</span>
        </div>
        <div className="sl-record-title">
          <strong>{r.title}</strong>
          <small>{dateLabel(r.created)}</small>
        </div>
        <div className="sl-methods">
          {providers
            .filter((k) => r.lanes[k])
            .map((k) => (
              <span key={k} data-model={k}>
                {methodLabel(r, k)}
              </span>
            ))}
        </div>
        <span className="sl-state" data-state={state}>
          {state}
        </span>
        <ChevronRight className="sl-arrow" />
      </a>
      {remove && (
        <button
          className="icon"
          aria-label={'Delete ' + r.title}
          title={running(r) ? 'Stop analysis first' : 'Delete report'}
          disabled={running(r)}
          onClick={remove}
        >
          <Trash2 />
        </button>
      )}
    </div>
  )
}

export function History({ recent = false }: { recent?: boolean }) {
  const [query, search] = useState('')
  const [offset, setOffset] = useState(0)
  const [list, setList] = useState<Records>()
  const [error, setError] = useState('')
  const [reload, refresh] = useState(0)
  const [target, setTarget] = useState<Visit>()
  const limit = recent ? 3 : 15
  useEffect(() => {
    const controller = new AbortController()
    const signal = controller.signal
    const id = window.setTimeout(() => void load(), query ? 200 : 0)
    let timer: number | undefined
    async function load() {
      try {
        const data = recent
          ? await api<Records>(base + '?limit=' + limit, 'GET', undefined, signal)
          : await api<Records>(base + '/search', 'POST', { search: query.trim(), offset, limit }, signal)
        if (signal.aborted) return
        if (offset > 0 && offset >= data.total) {
          setOffset(Math.max(0, offset - limit))
          return
        }
        setList(data)
        setError('')
        if (data.items.some(running)) timer = window.setTimeout(() => void load(), 1500)
      } catch (e) {
        if (!signal.aborted)
          setError(
            e instanceof ApiError && e.status === 404
              ? 'This tab is connected to an older server. Restart Sightline to open video reports.'
              : explain(e),
          )
      }
    }
    return () => {
      window.clearTimeout(id)
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [recent, query, offset, limit, reload])
  if (recent && !list?.total && !error) return null
  return (
    <section className={'sl-history' + (recent ? ' sl-recent' : '')}>
      {recent ? (
        <div className="sl-line">
          <h2>Recent reports</h2>
          <a className="text-btn" href="#/history">
            View history <ArrowRight />
          </a>
        </div>
      ) : (
        <div className="sl-line sl-title">
          <div>
            <h1>History</h1>
            <p>Reports and silent videos saved on this computer.</p>
          </div>
          <a href="#/analyze" className="btn primary">
            <Video />
            Analyze a video
          </a>
        </div>
      )}
      {!recent && (
        <div className="sl-search">
          <Search />
          <input
            aria-label="Search reports"
            type="search"
            maxLength={80}
            placeholder="Search by report name"
            value={query}
            onChange={(e) => {
              search(e.target.value)
              setOffset(0)
            }}
          />
        </div>
      )}
      {error ? (
        <Notice tone="error">
          {error}{' '}
          <button className="text-btn" onClick={() => refresh((x) => x + 1)}>
            Retry
          </button>
        </Notice>
      ) : !list ? (
        <Spinner />
      ) : list.items.length ? (
        <div className="sl-card sl-rows">
          {list.items.map((r) => (
            <Row key={r.id} r={r} remove={recent ? undefined : () => setTarget(r)} />
          ))}
        </div>
      ) : (
        <div className="sl-card sl-empty">
          <Clock size={32} />
          <h2>{query ? 'No matching reports' : 'No reports yet'}</h2>
          {query ? (
            <button className="text-btn" onClick={() => search('')}>
              Clear search
            </button>
          ) : (
            <p>Choose a shopper video in Analyze. Results appear here as they run.</p>
          )}
        </div>
      )}
      {!recent && list && list.total > limit && (
        <div className="sl-pages">
          <button className="btn" onClick={() => setOffset(offset - limit)} disabled={!offset}>
            <ChevronLeft />
            Previous
          </button>
          <small>
            {offset + 1}–{offset + list.items.length} of {list.total}
          </small>
          <button
            className="btn"
            onClick={() => setOffset(offset + limit)}
            disabled={offset + limit >= list.total}
          >
            Next
            <ChevronRight />
          </button>
        </div>
      )}
      {target && (
        <RemoveReport
          visit={target}
          close={() => setTarget(undefined)}
          removed={() => {
            setTarget(undefined)
            refresh((x) => x + 1)
          }}
        />
      )}
    </section>
  )
}
