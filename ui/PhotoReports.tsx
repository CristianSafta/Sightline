import { useEffect, useState } from 'react'
import { Box, ChevronRight, Download, Images, Trash2 } from 'lucide-react'
import { PhotoSpatial, type PhotoSpatialProps } from './SpatialDialog'
import type { PhotoShelfSource } from './photoShelf'
import { api, explain } from './api'
import { Confirm, Dialog, Notice } from './kit'
import { downloadJson } from './portable'
import { percent, when } from './utils'
import { Ranking } from './Ranking'
import { shelfHeat } from './shelfHeat'
import { selectionSummary, type PhotoReport, type SavedPhotoReport } from './photo'

export const photoCount = (n: number) => n + (n === 1 ? ' photo' : ' photos')
export const photosURL = '/api/photos/reports'

export function downloadTotals(r: PhotoReport) {
  downloadJson(r, 'sightline-photos.json')
}

export function PhotoTotals({
  report: r,
  showPeriod = true,
  onInspect,
  source = 'file',
  frame,
  alternate,
}: {
  report: PhotoReport
  showPeriod?: boolean
  onInspect?: (key: string) => void
  source?: PhotoShelfSource
  frame?: PhotoSpatialProps['frame']
  alternate?: PhotoSpatialProps['alternate']
}) {
  const [showShelf, openShelf] = useState(false)
  const totals = [
    ['On shelf', r.on_shelf, 'shelf'],
    ['Outside bay', r.off, 'off'],
    ['Unknown', r.unknown, 'unknown'],
  ] as const
  const link = (label: string, count: number, id: string) =>
    onInspect &&
    count > 0 && (
      <button
        className="count-trace"
        onClick={() => onInspect(id)}
        title={'Inspect ' + photoCount(count) + ' · ' + label}
        aria-label={'Inspect ' + label + ' · ' + photoCount(count)}
      >
        <ChevronRight />
      </button>
    )
  return (
    <>
      <div className="section-top wrap">
        <div>
          <h3>{r.model}</h3>
          <p>
            {photoCount(r.photos)} · {r.rows} × {r.cols} grid · {r.version}
          </p>
        </div>
        <span className="badge">Photo survey</span>
      </div>
      {r.selection && r.selection.selected > r.photos && (
        <Notice tone="warn">
          Only {selectionSummary(r)}. Skipped files are excluded from all shares.
        </Notice>
      )}
      {r.method === 'manual' && <Notice tone="warn">Imported answers have no verified provider.</Notice>}
      {showPeriod && r.period && (
        <p>
          {r.period.view} · {r.period.display}
          <br />
          {r.period.start.replace('T', ' ')} to {r.period.end.replace('T', ' ')} · {r.period.width} ×{' '}
          {r.period.height}
        </p>
      )}
      {r.unknown === r.photos && (
        <Notice tone="warn">
          No target could be resolved. These photos cannot establish which products received attention.
        </Notice>
      )}
      <div className="totals-breakout">
        {totals.map(([label, count, id]) => (
          <div key={label}>
            <span>{label}</span>
            <strong>{count}</strong>
            <small>{percent(count / r.photos, 1)}</small>
            {link(label, count, id)}
          </div>
        ))}
      </div>
      <div className="totals-meter" aria-hidden="true">
        {totals.map(([label, count]) => (
          <span key={label} style={{ width: percent(count / r.photos, 4) }} />
        ))}
      </div>
      <Ranking
        zones={r.zones.map((z) => ({ id: z.id, name: z.name, value: z.count }))}
        unknown={r.unknown}
        unit="photos"
      />
      <div className="photo-map" style={{ gridTemplateColumns: 'repeat(' + r.cols + ',minmax(0,1fr))' }}>
        {r.zones.map((z) => {
          const share = z.count / r.photos
          return (
            <div key={z.id} style={shelfHeat(share)}>
              <span>
                {z.id}
                {z.name && ' · ' + z.name}
              </span>
              <b>{z.count}</b>
              <span>{percent(share, 1)}</span>
              {link(z.id + (z.name ? ' · ' + z.name : ''), z.count, z.id)}
            </div>
          )
        })}
      </div>
      {onInspect && (
        <small className="count-hint">
          Select any nonzero count to inspect the photos. Saved counts have no pictures.
        </small>
      )}
      <button className="text-btn photo-shelf-link" onClick={() => openShelf(true)}>
        <Box /> View counts in 3D
      </button>
      {showShelf && (
        <PhotoSpatial
          report={r}
          source={source}
          frame={frame}
          alternate={alternate}
          close={() => openShelf(false)}
        />
      )}
      <p>
        Each analyzed photo contributes one observation. Shares include unknowns. A photo can suggest a
        direction of attention. It cannot tell us how long someone looked or whether they intended to
        buy.
      </p>
    </>
  )
}

export function SavedPhotos({ query }: { query: string }) {
  const [all, list] = useState<SavedPhotoReport[]>([])
  const [current, set] = useState<SavedPhotoReport>()
  const [deleting, ask] = useState(false)
  const [error, fail] = useState('')
  useEffect(() => {
    const ctrl = new AbortController()
    api<SavedPhotoReport[]>(photosURL, 'GET', undefined, ctrl.signal)
      .then(list)
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(explain(e))
      })
    return () => ctrl.abort()
  }, [])
  if (error) return <Notice tone="error">{error}</Notice>
  const filtered = all.filter((r) => r.title.toLowerCase().includes(query.trim().toLowerCase()))
  if (!filtered.length) return null
  return (
    <section className="library-reports">
      <h2>Photo surveys</h2>
      <div>
        {filtered.map((r) => (
          <button key={r.id} className="panel saved-row" onClick={() => set(r)}>
            <Images />
            <span>
              <b>{r.title}</b>
              <small>
                {r.report.model} · {photoCount(r.report.photos)} · {when(r.created)}
              </small>
            </span>
            <ChevronRight />
          </button>
        ))}
      </div>
      {current && !deleting && (
        <Dialog className="shelf-report" title={current.title} close={() => set(undefined)}>
          <div className="dialog-body stack-gap">
            {current.report.period && (
              <a className="text-btn" href={'#/photos/compare?from=' + current.id}>
                Compare surveys <ChevronRight />
              </a>
            )}
            <PhotoTotals report={current.report} source="survey" />
          </div>
          <div className="dialog-footer">
            <button className="btn" onClick={() => ask(true)}>
              <Trash2 />
              Delete survey
            </button>
            <button className="btn primary" onClick={() => downloadTotals(current.report)}>
              <Download />
              Counts JSON
            </button>
          </div>
        </Dialog>
      )}
      {current && deleting && (
        <Confirm
          title="Delete this photo survey?"
          explain="This permanently removes these saved photo counts from the library. Existing downloads stay on disk."
          action="Delete survey"
          onClose={() => ask(false)}
          onAccept={async () => {
            await api(photosURL + '/' + current.id, 'DELETE')
            list(all.filter((r) => r.id !== current.id))
            set(undefined)
            ask(false)
          }}
        />
      )}
    </section>
  )
}
