import { useEffect, useState } from 'react'
import { Check, ChevronRight, Download, FileChartColumn, Save, Trash2 } from 'lucide-react'
import { api, apiResponse, ApiError, explain, studyUrl } from './api'
import { useReportSave } from './useReportSave'
import { Confirm, Dialog, Notice, Spinner } from './kit'
import { downloadJson, portable } from './portable'
import { percent, seconds, when } from './utils'
import { Ranking } from './Ranking'
import './shelf-reports.css'

type Summary = {
  schema_version: 1
  source: 'gaze' | 'astra' | 'codex' | 'manual'
  model: string
  version: string
  synthetic: boolean
  rows: number
  cols: number
  clips: number
  windows: number
  duration_ms: number
  on_shelf_ms: number
  off_ms: number
  unknown_ms: number
  zones: { id: string; name: string; duration_ms: number; clips: number; scored_ms?: number }[]
  scorable_ms?: number
  unscored_shelf_ms?: number
  scored: number
  answered: number
  correct: number
}
type Packet = {
  report: Summary
  options: { id: string; title: string; created: number; duration_ms: number }[]
  duplicate_count: number
}
type Saved = { id: string; title: string; created: number; report: Summary }
function snapshot(report: Summary, headers: Headers) {
  const reviewed = headers.get('X-Sightline-Preview')
  if (!portable && !reviewed)
    throw Error('The server could not verify this preview. Restart the local app and reopen the report.')
  return { report, reviewed }
}
const count = (n: number) => n + ' ' + (n === 1 ? 'clip' : 'clips')

function SummaryView({ report: r }: { report: Summary }) {
  const parts = [
    ['On shelf', r.on_shelf_ms],
    ['Off shelf', r.off_ms],
    ['Unknown', r.unknown_ms],
  ] as const
  return (
    <>
      <div className="section-top wrap">
        <div>
          <h3>{r.model}</h3>
          <p>
            {count(r.clips)} · {seconds(r.duration_ms, 2)} · {r.windows} samples · {r.rows} × {r.cols}{' '}
            grid
          </p>
        </div>
        <span className="badge">{r.synthetic ? 'Synthetic footage' : 'Local footage'}</span>
      </div>
      {r.source === 'manual' && (
        <Notice tone="warn">
          These imported answers have no verified provider or record of frame coverage.
        </Notice>
      )}
      <div className="totals-breakout">
        {parts.map(([label, value]) => (
          <div key={label}>
            <span>{label}</span>
            <strong>{seconds(value, 2)}</strong>
            <small>{percent(value / r.duration_ms, 1)} of time</small>
          </div>
        ))}
      </div>
      <div className="totals-meter" aria-hidden="true">
        {parts.map(([label, value]) => (
          <span key={label} style={{ width: percent(value / r.duration_ms, 4) }} />
        ))}
      </div>
      <Ranking
        zones={r.zones.map((z) => ({ id: z.id, name: z.name, value: z.duration_ms }))}
        unknown={r.unknown_ms}
        unit="ms"
      />
      {!!r.scorable_ms && !!r.unscored_shelf_ms && (
        <details className="shelf-support">
          <summary>{seconds(r.unscored_shelf_ms, 2)} of shelf time falls outside scoring</summary>
          <p>
            {seconds(r.scorable_ms, 2)} of footage has a clear target label. The last column counts
            estimates from unclear or unlabelled intervals. These affect shelf totals even if every
            scored answer is correct.
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Zone</th>
                  <th>Scored</th>
                  <th>Unscored</th>
                </tr>
              </thead>
              <tbody>
                {r.zones
                  .filter((z) => z.duration_ms > 0 && z.scored_ms !== undefined)
                  .map((z) => (
                    <tr key={z.id}>
                      <td>
                        {z.id} {z.name}
                      </td>
                      <td>{seconds(z.scored_ms!, 2)}</td>
                      <td>{seconds(z.duration_ms - z.scored_ms!, 2)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      <div className="table-wrap totals-table">
        <table>
          <thead>
            <tr>
              <th>Shelf zone</th>
              <th>Looking time</th>
              <th>Share of time</th>
              <th>Clips with a look</th>
            </tr>
          </thead>
          <tbody>
            {r.zones.map((z) => (
              <tr key={z.id}>
                <td>
                  <b>{z.id}</b> {z.name}
                </td>
                <td>
                  {seconds(z.duration_ms, 2)}
                  <small>{percent(z.duration_ms / r.duration_ms, 1)}</small>
                </td>
                <td>{percent(z.duration_ms / r.duration_ms, 1)}</td>
                <td>
                  {z.clips} / {r.clips}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div>
        {r.unknown_ms === r.duration_ms && (
          <Notice tone="warn">
            No target could be resolved. Zero assigned time cannot establish that nobody looked at a
            product.
          </Notice>
        )}
        <p>
          Time shares use the full length of every clip. Unknown time stays unassigned. Longer clips
          contribute more time. A clip may contain looks at several zones.
        </p>
        {r.scored > 0 ? (
          <p>
            {r.answered} of {r.scored} scorable samples answered, {r.correct} correct. Estimates cannot
            establish purchase intent.
          </p>
        ) : (
          <p>No scorable labels. Accuracy is unmeasured.</p>
        )}
      </div>
    </>
  )
}

function download(summary: Summary) {
  downloadJson(summary, 'sightline-shelf.json')
}

export function ShelfReportDialog({ sid, rid, close }: { sid: string; rid: string; close: () => void }) {
  const [packet, setPacket] = useState<Packet>()
  const [preview, setPreview] = useState<ReturnType<typeof snapshot>>()
  const [stale, setStale] = useState(false)
  const [refreshed, setRefreshed] = useState(false)
  const persist = useReportSave<Saved>('/api/reports')
  const [other, include] = useState<string[]>([])
  const [attest, confirm] = useState(false)
  const [title, name] = useState('')
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    apiResponse<Packet>(studyUrl(sid) + '/summary/' + rid, 'GET', undefined, controller.signal)
      .then(({ data, headers }) => {
        if (!controller.signal.aborted) {
          setPreview(snapshot(data.report, headers))
          setPacket(data)
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(explain(e))
      })
    return () => controller.abort()
  }, [sid, rid])
  const locked = busy || stale || !preview || (!!other.length && !attest)
  const refresh = async (next: string[]) => {
    if (busy || !packet) return
    include(next)
    setBusy(true)
    setError('')
    setRefreshed(false)
    confirm(false)
    try {
      const { data, headers } = await apiResponse<Summary>('/api/reports/preview', 'POST', {
        runs: [rid, ...next],
      })
      setPreview(snapshot(data, headers))
      setRefreshed(stale)
      setStale(false)
    } catch (e) {
      include(other)
      setError(explain(e))
    } finally {
      setBusy(false)
    }
  }
  const toggle = (id: string) =>
    refresh(other.includes(id) ? other.filter((k) => k !== id) : [...other, id])
  const save = async () => {
    if (locked || saved || !title.trim() || !preview?.reviewed) return
    setBusy(true)
    setError('')
    setRefreshed(false)
    try {
      const record = await persist({
        title: title.trim(),
        runs: [rid, ...other],
        reviewed: preview.reviewed,
      })
      setPreview({ ...preview, report: record.report })
      setSaved(true)
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setStale(true)
      setError(
        e instanceof TypeError
          ? 'Save unconfirmed. Retry with the same name and clips to check for an existing report.'
          : explain(e),
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog
      title="Shelf report"
      className="shelf-report"
      close={() => {
        if (!busy) close()
      }}
    >
      <div className="dialog-body stack-gap">
        {!packet && !error && <Spinner label="Checking compatible studies…" />}
        {packet && !portable && !saved && !packet.report.synthetic && (
          <div className="extra-studies">
            {!packet.options.length ? (
              <p>
                The current clip is the only match. Use “Reuse shelf grid” on another recording from this
                camera and run the same model to combine results.
              </p>
            ) : (
              <>
                <h3>Include other recordings</h3>
                <p>
                  The current clip is included. These studies have the same calibration, zone names and
                  analysis method. The most recent compatible run is shown per recording.
                </p>
                <div className="extra-list">
                  {packet.options.map((s) => (
                    <label className="check" key={s.id}>
                      <input
                        type="checkbox"
                        disabled={busy || (!other.includes(s.id) && other.length >= 99)}
                        checked={other.includes(s.id)}
                        onChange={() => toggle(s.id)}
                      />
                      <span>{s.title}</span>
                      <small>
                        {when(s.created)} · {seconds(s.duration_ms)}
                      </small>
                    </label>
                  ))}
                </div>
                {!!other.length && (
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={attest}
                      disabled={busy}
                      onChange={(e) => confirm(e.target.checked)}
                    />
                    I checked that the clips cover different time periods with this camera, shelf and
                    layout unchanged.
                  </label>
                )}
              </>
            )}
            {packet.duplicate_count > 0 && (
              <p className="tiny">
                Duplicate recordings are excluded. Re-encoded or overlapping footage still needs manual
                review.
              </p>
            )}
          </div>
        )}
        {refreshed && (
          <Notice bringIntoView>Totals refreshed. Check the updated scores before saving.</Notice>
        )}
        {preview && <SummaryView report={preview.report} />}
        {!portable && packet && !saved && (
          <>
            <label>
              Report name
              <input
                type="text"
                placeholder="e.g. Breakfast shelf · Week 2"
                maxLength={80}
                value={title}
                disabled={busy}
                onChange={(e) => name(e.target.value)}
              />
            </label>
            <p>
              Saving keeps the name, zone names, method and totals in this library even if you delete the
              studies. Use names without personal details. The source clips remain until you remove their
              studies.
            </p>
          </>
        )}
        {saved && (
          <Notice tone="good">
            Saved to{' '}
            <a href="#/library" className="text-btn">
              Library
            </a>
            . You can remove the original studies separately.
          </Notice>
        )}
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
            {stale && (
              <>
                {' '}
                <button className="text-btn" disabled={busy} onClick={() => refresh(other)}>
                  Refresh totals
                </button>
              </>
            )}
          </Notice>
        )}
      </div>
      <div className="dialog-footer">
        {saved && (
          <button className="btn" onClick={close}>
            <Check />
            Done
          </button>
        )}
        {preview && (
          <button className="btn" disabled={locked} onClick={() => download(preview.report)}>
            <Download />
            Totals JSON
          </button>
        )}
        {!portable && !saved && (
          <button className="btn primary" disabled={locked || !title.trim()} onClick={save}>
            {busy ? <Spinner /> : <Save />}Save report
          </button>
        )}
      </div>
    </Dialog>
  )
}

export function SavedReports({ query }: { query: string }) {
  const [records, setRecords] = useState<Saved[]>([])
  const [error, setError] = useState('')
  const [open, inspect] = useState<Saved | null>(null)
  const [remove, request] = useState(false)
  useEffect(() => {
    api<Saved[]>('/api/reports')
      .then(setRecords)
      .catch((e) => setError(explain(e)))
  }, [])
  const shown = records.filter((r) => r.title.toLowerCase().includes(query.trim().toLowerCase()))
  if (error)
    return (
      <Notice tone="error" bringIntoView>
        {error}
      </Notice>
    )
  if (!shown.length) return null
  return (
    <section className="library-reports">
      <h2>Saved shelf reports</h2>
      <div>
        {shown.map((r) => (
          <button key={r.id} className="panel saved-row" onClick={() => inspect(r)}>
            <FileChartColumn />
            <span>
              <b>{r.title}</b>
              <small>
                {r.report.model} · {count(r.report.clips)} · {when(r.created)}
              </small>
            </span>
            {r.report.synthetic && <span className="badge">Synthetic</span>}
            <ChevronRight />
          </button>
        ))}
      </div>
      {open && !remove && (
        <Dialog className="shelf-report" title={open.title} close={() => inspect(null)}>
          <div className="dialog-body stack-gap">
            <SummaryView report={open.report} />
          </div>
          <div className="dialog-footer">
            <button className="btn" onClick={() => request(true)}>
              <Trash2 />
              Delete report
            </button>
            <button className="btn primary" onClick={() => download(open.report)}>
              <Download />
              Totals JSON
            </button>
          </div>
        </Dialog>
      )}
      {open && remove && (
        <Confirm
          title="Delete this shelf report?"
          explain="This permanently removes the saved totals. Studies, clips and other reports stay in the library."
          action="Delete report"
          onClose={() => request(false)}
          onAccept={async () => {
            await api('/api/reports/' + open.id, 'DELETE')
            setRecords(records.filter((r) => r.id !== open.id))
            inspect(null)
          }}
        />
      )}
    </section>
  )
}
