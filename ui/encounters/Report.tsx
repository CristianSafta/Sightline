import { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  Camera,
  Check,
  ChevronRight,
  CircleStop,
  Cpu,
  Download,
  Ellipsis,
  History,
  Play,
  Plus,
  Printer,
  RotateCw,
  Repeat2,
  ScanEye,
  Trash2,
} from 'lucide-react'
import { api, explain } from '../api'
import recordedPage from '../../docs/encounter-page.json'
import { Confirm, Menu, Notice, Spinner } from '../kit'
import { downloadJson, portable } from '../portable'
import { seconds } from '../utils'
import {
  base,
  dateLabel,
  densities,
  methodLabel,
  modelName,
  pending,
  providers,
  report,
  sampleReport,
  sampleRoute,
  running,
  status,
  usesVideo,
  videoPath,
  type Finding,
  type Film,
  type AstraMode,
  type Provider,
  type Reading,
  type Visit,
} from './data'
import { Insights, Legend, Strip, Timeline } from './Findings'
import { RemoveReport } from './History'
import { Player, type Control } from './Player'
import { ShelfReport } from './ShelfReport'
import { tagged } from './shelf'
import { checkMovement } from './camera'

const icons = { astra: ScanEye, local: Cpu }
function Progress({ r, refresh }: { r: Visit; refresh: () => void }) {
  const [confirm, stop] = useState(false)
  const active = running(r)
  const stopping = status(r) === 'Stopping'
  return (
    <div className="sl-card sl-progress">
      <img src={videoPath(r.media_id, 'frame.webp')} alt="" />
      <section>
        <div className="sl-line">
          <h2>
            {active ? (stopping ? 'Stopping analysis' : 'Analyzing your video') : 'Analysis stopped'}
          </h2>
          {active && !stopping && (
            <button className="text-btn" onClick={() => stop(true)}>
              <CircleStop />
              Stop
            </button>
          )}
        </div>
        {providers.map((p) => {
          const lane = r.lanes[p]
          if (!lane) return null
          const Icon = icons[p]
          return (
            <div key={p} className="sl-job">
              <div className="sl-line">
                <h3>
                  <Icon />
                  {methodLabel(r, p)}
                </h3>
                <span>
                  {lane.status === 'done' ? <Check /> : pending(lane) ? lane.progress + '%' : lane.stage}
                </span>
              </div>
              <progress aria-label={modelName(r, p)} max="100" value={lane.progress} />
              <p>{lane.error ?? lane.stage}</p>
            </div>
          )
        })}
        {active && (
          <p>
            You can leave this page. Follow the run in <a href="#/history">History</a>.
          </p>
        )}
        {!active && (
          <a href={'#/analyze?from=' + r.id} className="btn">
            <RotateCw />
            Review and run again
          </a>
        )}
      </section>
      {confirm && (
        <Confirm
          title="Stop this analysis?"
          action="Stop analysis"
          explain="Completed results stay in History. A request already sent to OpenAI can still finish and incur charges."
          onClose={() => stop(false)}
          onAccept={async () => {
            await api(base + '/' + r.id + '/cancel', 'POST')
            stop(false)
            refresh()
          }}
        />
      )}
    </div>
  )
}

function Viewer({ r, initialSample, page }: { r: Visit; initialSample: number; page?: Reading }) {
  const [choice, setChoice] = useState<Provider | 'page'>()
  const [focus, setFocus] = useState<Finding>()
  const [showLocalMap, setLocalMap] = useState(false)
  const [shiftedMedia, setShiftedMedia] = useState<string>()
  const flagged = Object.values(r.lanes).some((l) => l.result?.camera_moved === true)
  const { media_id, duration_ms } = r
  useEffect(() => {
    if (flagged) return checkMovement(media_id, duration_ms, () => setShiftedMedia(media_id))
  }, [flagged, media_id, duration_ms])
  const controls = useRef<Control>(null)
  const selected = choice ?? (r.lanes.astra?.result ? 'astra' : 'local')
  const p = selected === 'page' ? 'local' : selected
  const reading = selected === 'page' ? page : r.lanes[p]?.result
  if (!reading) return null
  const local = r.lanes.local
  const localName = selected === 'page' ? 'PaGE' : modelName(r, 'local')
  const offerLocalMap = p === 'astra' && !r.lanes.astra?.mapped && local?.result && local.mapped > 0
  const combined = Boolean(offerLocalMap && showLocalMap)
  const map = combined && local?.result ? local.result : reading
  const jump = (item: Finding, ms = item.ms) => {
    setFocus(item)
    controls.current?.show(item, ms)
  }
  return (
    <>
      <div className="sl-line sl-toggle-bar">
        <div role="group" className="sl-provider-tabs" aria-label="Report model">
          {(page ? [...providers, 'page' as const] : providers).map((provider) => {
            const Icon = provider === 'page' ? Cpu : icons[provider]
            const ready = provider === 'page' || !!r.lanes[provider]?.result
            const label = provider === 'page' ? 'PaGE' : modelName(r, provider)
            return (
              <button
                key={provider}
                aria-pressed={provider === selected}
                disabled={!ready}
                title={!ready ? label + ' was unavailable for this run' : undefined}
                onClick={() => {
                  if (selected !== provider) {
                    if (focus) controls.current?.restoreMap()
                    setChoice(provider)
                    setFocus(undefined)
                    setLocalMap(false)
                  }
                }}
              >
                <Icon />
                {label}
              </button>
            )
          })}
        </div>
        <span>
          {p === 'local'
            ? r.local_every_frame
              ? localName + ' · Every frame at 12 fps'
              : localName + ' · 12 samples'
            : r.source === 'codex'
              ? 'Recorded Astra readings in Codex'
              : r.source === 'reference'
                ? 'Scripted reference'
                : usesVideo(r)
                  ? 'Astra API · Native video · ' +
                    (r.astra_every_frame
                      ? '12 fps requested'
                      : r.astra_density && r.astra_density !== 'every'
                        ? densities[r.astra_density]
                        : 'Adaptive')
                  : 'Astra API · Selected stills'}{' '}
          · {seconds(r.duration_ms)} · {r.width} × {r.height}
        </span>
      </div>
      {flagged && shiftedMedia === media_id && (
        <Notice tone="warn">
          <Camera /> The scene shifts under the heatmap. Use Moment to check a point against its frame.
        </Notice>
      )}
      {offerLocalMap && (
        <div className="sl-map-choice sl-line">
          <span>
            {combined
              ? `Showing attention from ${localName} with actions from Astra.`
              : `Astra placed no gaze points on the picture. ${localName} placed ${local.mapped}.`}
          </span>
          <button
            type="button"
            className="text-btn"
            onClick={() => {
              setLocalMap(!showLocalMap)
              setFocus(undefined)
              controls.current?.restoreMap()
            }}
          >
            {combined ? 'Show Astra only' : `Use ${localName} for attention`}
          </button>
        </div>
      )}
      {providers
        .filter((name) => r.lanes[name]?.error)
        .map((name) => (
          <Notice key={name} tone="warn">
            {modelName(r, name)} · {r.lanes[name]?.error}
          </Notice>
        ))}
      {reading.warnings
        .filter(
          (text) =>
            // The camera notice above and the methodology below cover these notes.
            !text.startsWith('The camera appears to move.') &&
            !(
              p === 'local' &&
              (text.startsWith(localName + ' can use head pose') ||
                text.startsWith('The local model can use head pose'))
            ),
        )
        .map((text, i) => (
          <Notice key={i} tone={p === 'local' ? 'info' : 'warn'}>
            {text}
          </Notice>
        ))}
      <div className="sl-report-grid">
        <Player
          reading={map}
          combined={combined}
          visit={r}
          initialSample={initialSample}
          ref={controls}
          selected={focus}
          jump={jump}
          clear={() => setFocus(undefined)}
        />
        <Timeline
          key={p}
          localName={localName}
          events={reading.events}
          provider={p}
          jump={jump}
          selected={focus}
        />
      </div>
      <Strip localName={localName} reading={reading} map={map} />
      <Insights events={reading.events} jump={jump} />
      {(r.shelf || tagged(r)) && (
        <ShelfReport key={r.id} r={r} map={map} reading={reading} moving={flagged} jump={jump} />
      )}
      <Legend
        localName={localName}
        reading={reading}
        everyFrame={!!r.local_every_frame && (p === 'local' || combined)}
        astraEveryFrame={!!r.astra_every_frame}
        duration={r.duration_ms}
        provider={p}
        example={r.source}
        combined={combined}
      />
    </>
  )
}

export function Report({
  id,
  film,
  input,
  initialSample = 0,
}: {
  id: string
  film: Film
  input: AstraMode
  initialSample?: number
}) {
  const [visit, set] = useState<Visit>()
  const [error, showError] = useState('')
  const [reload, update] = useState(0)
  const [removing, remove] = useState(false)
  const example = id === 'example'
  const page =
    example && (film === 'A' || film === 'B')
      ? (recordedPage.films[film].predictions as Reading)
      : undefined
  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    const load = async () => {
      try {
        const data = example
          ? await sampleReport(film, input, controller.signal)
          : await report(id, controller.signal)
        if (controller.signal.aborted) return
        set(data)
        showError('')
        if (running(data)) timer = window.setTimeout(() => void load(), 900)
      } catch (e) {
        if (!controller.signal.aborted) showError(explain(e))
      }
    }
    void load()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [id, reload, example, film, input])
  const refresh = () => update((x) => x + 1)
  if (error)
    return (
      <div className="sl-empty sl-card">
        <AlertTriangle size={28} />
        <h2>Could not open this report</h2>
        <p>{error}</p>
        <button className="btn" onClick={refresh}>
          Retry
        </button>
        <a className="text-btn" href={portable ? '#/experiments' : '#/history'}>
          Go back
        </a>
      </div>
    )
  if (!visit)
    return (
      <div className="sl-empty">
        <Spinner label="Opening report…" />
      </div>
    )
  const ready = Object.values(visit.lanes).some((l) => l.result)
  const active = running(visit)
  return (
    <div className="sl-report">
      <div className="sl-line sl-report-head">
        <div>
          <div className="sl-crumb">
            {example ? (
              <>
                <a href="#/experiments">
                  <ArrowLeft /> All studies
                </a>
                <span className="sl-chip">3D example {film}</span>
                <span>Recorded report</span>
              </>
            ) : (
              <>
                <a href="#/history">
                  <ArrowLeft /> History
                </a>
                <ChevronRight />
                <span>{dateLabel(visit.created)}</span>
              </>
            )}
          </div>
          <h1>{visit.title}</h1>
        </div>
        <div className="sl-report-buttons">
          {example && (
            <a
              className="text-btn"
              href={sampleRoute(film, input === 'video' ? 'stills' : 'video', initialSample)}
            >
              <Repeat2 />
              {input === 'video' ? 'See stills report' : 'See video report'}
            </a>
          )}
          {!portable && example && (
            <a className="btn" href={'#/analyze?from=' + visit.media_id}>
              <Play />
              Run this video
            </a>
          )}
          {!portable && !example && (
            <a className="btn" href="#/analyze">
              <Plus />
              New video
            </a>
          )}
          <Menu text="Report options" iconOnly label={<Ellipsis />}>
            {!portable && !active && !example && (
              <a href={'#/analyze?from=' + visit.id}>
                <RotateCw />
                Analyze again
              </a>
            )}
            {ready && !active && (
              <>
                <button
                  onClick={() =>
                    downloadJson(
                      {
                        schema: 'sightline-encounter/1',
                        ...visit,
                        ...(page ? { additional_readings: { page } } : {}),
                      },
                      'sightline-' + (example ? film + '-' + input : id.slice(0, 10)) + '.json',
                    )
                  }
                >
                  <Download />
                  Export results as JSON
                </button>
                <button onClick={() => window.print()}>
                  <Printer />
                  Print this view
                </button>
              </>
            )}
            {!portable && !example && !active && (
              <button className="red" onClick={() => remove(true)}>
                <Trash2 />
                Delete report
              </button>
            )}
            {active && (
              <a href="#/history">
                <History />
                View in History
              </a>
            )}
          </Menu>
        </div>
      </div>
      {active || !ready ? (
        <Progress r={visit} refresh={refresh} />
      ) : (
        <Viewer r={visit} initialSample={initialSample} page={page} />
      )}
      {removing && (
        <RemoveReport
          visit={visit}
          close={() => remove(false)}
          removed={() => {
            window.location.hash = '#/history'
          }}
        />
      )}
    </div>
  )
}
