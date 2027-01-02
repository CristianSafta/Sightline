import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { explain } from '../api'
import { downloadJson } from '../portable'
import { seconds, zones } from '../utils'
import scanner from '../../spatial/markers/version.json'
import { verbs, type Finding, type Reading, type Visit } from './data'
import {
  demoCamera,
  estimateCamera,
  demoFor,
  matchesDemo,
  observations,
  scanShelf,
  tagged,
} from './shelf'
import { ShelfPreview } from './ShelfSetup'

type Props = {
  r: Visit
  map: Reading
  reading: Reading
  moving: boolean
  jump: (event: Finding) => void
}
type PoseRecord = Awaited<ReturnType<typeof estimateCamera>>

export function ShelfReport({ r, map, reading, moving, jump }: Props) {
  const [shelf, setShelf] = useState(r.shelf)
  const [error, setError] = useState('')
  const [camera, setCamera] = useState<PoseRecord>()
  const demo = shelf?.source === 'frame' && matchesDemo(r, shelf.corners) ? demoFor(r) : undefined
  useEffect(() => {
    if (!tagged(r) || moving) return
    const controller = new AbortController()
    const { signal } = controller
    void scanShelf(r.media_id, r, signal)
      .then((corners) => {
        if (signal.aborted) return
        const measured = demoFor(r) && matchesDemo(r, corners)
        setShelf({ source: 'frame', corners, rows: 2, cols: 2, camera: measured ? demoCamera : null })
      })
      .catch((e) => {
        if (!signal.aborted) setError(explain(e))
      })
    return () => controller.abort()
  }, [r, moving])
  useEffect(() => {
    if (!shelf || moving) return
    let active = true
    void estimateCamera(shelf, r, !!demo)
      .then((result) => {
        if (active) setCamera(result)
      })
      .catch((e) => {
        if (active) {
          setCamera(null)
          setError(explain(e))
        }
      })
    return () => {
      active = false
    }
  }, [r, shelf, moving, demo])
  if (moving || !shelf)
    return (
      <p className="sl-qr-warning" role="status">
        Auki shelf map ·{' '}
        {moving
          ? 'Camera movement detected. Shelf projections are disabled.'
          : error || 'Reading QR cards…'}
      </p>
    )
  const result = observations(shelf, map, reading)
  const gaze = result.gaze.filter((s) => s.projection)
  const events = result.actions?.filter((e) => e.projection)
  const pose = camera?.camera_to_shelf
  const note =
    'Image points projected onto a fixed shelf plane. A projection cannot establish depth, contact or product identity.'
  const handoff = {
    schema: 'sightline-shelf-observations/1',
    synthetic_clip: demo?.file ?? null,
    frame_px: [r.width, r.height],
    duration_ms: r.duration_ms,
    time_origin: 'clip start, milliseconds',
    registration: {
      name: 'Auki QR Lab',
      revision: scanner.qr_lab_revision,
      source: shelf.source,
      corner_order: ['TL', 'TR', 'BR', 'BL'],
      corners_normalized: shelf.corners,
    },
    shelf: {
      reference: demo ? 'demo-drinks-01' : null,
      rows: shelf.rows,
      cols: shelf.cols,
      width_m: shelf.camera?.width_m ?? null,
      height_m: shelf.camera?.height_m ?? null,
      uv: 'top left, right and down, fractions',
      point_m: 'bottom left, right and up, z toward aisle',
      grid: 'A1 at top left, letters down, numbers right',
    },
    camera: camera ?? null,
    caveat: note,
    ...result,
  }
  return (
    <details className="sl-qr-report">
      <summary>
        Auki shelf map{' '}
        <span>
          4 QR cards · {gaze.length}/{result.gaze.length} gaze points
          {events && ' · ' + events.length + '/' + result.actions!.length + ' actions'} inside the grid
        </span>
      </summary>
      <div className="sl-qr-pair">
        <ShelfPreview id={r.media_id} shelf={shelf} />
        <div>
          <div className="sl-qr-tools">
            {zones(shelf.rows, shelf.cols).map((name) => {
              const count = gaze.filter((g) => g.projection?.cell === name).length
              const n = events?.filter((e) => e.projection?.cell === name).length
              return (
                <span className="sl-chip" key={name}>
                  {name} · {count} gaze{n !== undefined && ' · ' + n + ' action' + (n === 1 ? '' : 's')}
                </span>
              )
            })}
          </div>
          {!!events?.length && (
            <div className="sl-qr-tools">
              {reading.events?.map((event, i) => {
                const target = result.actions?.[i]?.projection
                return (
                  target && (
                    <button key={i} className="text-btn" onClick={() => jump(event)}>
                      {target.cell} · {verbs[event.kind]} · {seconds(event.ms)}
                    </button>
                  )
                )
              })}
            </div>
          )}
          <p>
            Auki QR Lab · {shelf.source === 'photo' ? 'Setup photo' : 'First frame'}
            {pose && (
              <>
                {' '}
                · Auki PnP Lab estimated the camera {pose.position_m[2].toFixed(2)} m in front of the
                shelf ({pose.reprojection_rms_px.toFixed(2)} px fit error).
              </>
            )}
          </p>
          {error && <p role="alert">{error}</p>}
          {demo && (
            <p>
              <b>Scripted action</b> · {demo.script}
            </p>
          )}
          <p>
            {note} The local export needs a shelf-to-domain transform before it can be placed in an Auki
            map.
          </p>
          <button
            className="text-btn"
            disabled={camera === undefined}
            onClick={() =>
              downloadJson(handoff, 'sightline-shelf' + (demo ? '-' + demo.file : '') + '.json')
            }
          >
            <Download size={15} /> Export shelf JSON
          </button>
        </div>
      </div>
    </details>
  )
}
