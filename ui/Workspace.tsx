import { useState, useEffect } from 'react'
import {
  Activity,
  ArrowDownToLine,
  Camera,
  Images,
  Check,
  ChevronDown,
  CirclePlay,
  CopyPlus,
  Cpu,
  Download,
  Ellipsis,
  FileJson,
  FileSpreadsheet,
  Film,
  Grid2X2,
  Eye,
  Layers,
  ListChecks,
  Plus,
  Printer,
  ScanLine,
  Trash2,
  X,
} from 'lucide-react'
import {
  api,
  type Catalog,
  explain,
  isActive,
  runName,
  isFrameReview,
  isVideoReview,
  type Run,
  type Study,
  studyUrl,
} from './api'
import { EyeStudy } from './EyeStudy'
import { Box } from 'lucide-react'
import { Spatial } from './SpatialDialog'
import { Attention, Timeline, Quality } from './Attention'
import { Confirm, Menu, Notice, Spinner } from './kit'
import { Player, usePlayer } from './Player'
import { QualityDialog, Review } from './Review'
import { RunDialog } from './RunDialog'
import { ShelfReportDialog } from './ShelfReports'
import { PrintReport } from './Report'
import { asset, portable } from './portable'
import { firstInZone, focusWindow, runTitle, seconds } from './utils'
type Panel =
  'spatial' | 'eyes' | 'run' | 'remove' | 'review' | 'quality' | 'deleteRun' | 'summary' | null
type WorkspaceProps = {
  study: Study
  catalog: Catalog
  reload: () => Promise<void>
  setStudy: (s: Study) => void
  copy: () => void
  removed: () => void
  initialTime: number
  initialRun: string | null
  initialTracking: boolean
  openRun: boolean
  reset: () => void
  pick: (id: string) => void
}

export function Workspace({
  study,
  catalog,
  reload,
  setStudy,
  copy,
  removed,
  openRun,
  reset,
  pick,
  initialTime,
  initialRun,
  initialTracking,
}: WorkspaceProps) {
  const [panel, setPanel] = useState<Panel>(openRun ? 'run' : null)
  const [wanted, choose] = useState<string | null>(initialRun)
  const [comparison, chooseComparison] = useState('reference')
  const [active, setActive] = useState<string | null>(null)
  const [hover, onHover] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [removeId, setRemoveId] = useState('')
  const [reportId, pinReport] = useState('')
  const controls = usePlayer(
    study,
    Number.isSafeInteger(initialTime) && initialTime > 0 && initialTime < study.media.duration_ms
      ? initialTime
      : 0,
  )
  const done = study.runs.filter((r) => r.status === 'done')
  const run = done.find((r) => r.id === wanted) ?? done[0]
  const urls = studyUrl(study.id)
  const warnings = run
    ? (['cleanup_warning', 'coverage_warning']
        .map((k) => run.result?.metadata[k])
        .filter((x) => typeof x === 'string') as string[])
    : []
  const remaining = study.runs.filter((r) => r.status !== 'done')
  const activeRun = remaining.some(isActive)
  const [hide, setHide] = useState<string[]>([])
  const open = (p: Panel) => {
    controls.video.current?.pause()
    setPanel(p)
  }
  useEffect(() => {
    if (openRun) reset()
  }, [openRun, reset])
  useEffect(() => {
    setActive(null)
    onHover(null)
  }, [run?.id])
  function onSelect(id: string) {
    if (!run) return
    if (active === id) {
      setActive(null)
      return
    }
    setActive(id)
    const time = firstInZone(study, run, id)
    if (time >= 0) {
      controls.seek(time)
      requestAnimationFrame(() =>
        controls.video.current?.closest('.player')?.scrollIntoView({ block: 'nearest' }),
      )
    }
  }
  const select = { active, hover, onSelect, onHover }
  const show = (r: Run) => {
    choose(r.id)
    chooseComparison('reference')
  }
  const close = () => setPanel(null)
  const jumpTo = (r: Run, i: number) => {
    show(r)
    controls.jump(i)
    close()
    requestAnimationFrame(() =>
      controls.video.current?.closest('.player')?.scrollIntoView({ block: 'nearest' }),
    )
  }
  const act = async (path: string, method: string) => {
    try {
      await api(path, method)
      await reload()
    } catch (e) {
      setError(explain(e))
    }
  }
  const task = (r: Run) => (
    <div key={r.id} className={'job ' + r.status}>
      {isActive(r) ? <Spinner /> : <Activity />}
      <div>
        <strong>
          {runName(r)} · {r.status === 'running' ? r.progress + '%' : r.status}
        </strong>
        {r.error && <span>{r.error}</span>}
        {isActive(r) && <progress max="100" value={r.progress} />}
      </div>
      {isActive(r) ? (
        <button
          className="btn small-btn"
          disabled={r.status === 'cancelling'}
          onClick={() => act('/api/runs/' + r.id + '/cancel', 'POST')}
        >
          Stop
        </button>
      ) : (
        <button className="icon" aria-label="Dismiss run" onClick={() => setHide([...hide, r.id])}>
          <X />
        </button>
      )}
    </div>
  )

  return (
    <main className="page workspace">
      {run && <PrintReport study={study} run={run} />}
      <header className="workspace-top">
        <div className="study-heading">
          <div className="title-line">
            <Menu
              text="Select study"
              style="study-menu"
              iconOnly
              label={
                <>
                  <h1>{study.title}</h1>
                  <ChevronDown />
                </>
              }
            >
              <small>Recent studies</small>
              {catalog.studies.slice(0, 6).map((s) => (
                <button
                  key={s.id}
                  className={s.id === study.id ? 'selected' : ''}
                  onClick={() => pick(s.id)}
                >
                  <Film />
                  <span>{s.title}</span>
                  {s.id === study.id && <Check />}
                </button>
              ))}
              <a href="#/library">Open library</a>
            </Menu>
            {study.media.demo === 1 && (
              <span className="badge" title="Original 3D animation with timed targets">
                Synthetic demo
              </span>
            )}
          </div>
          <div className="meta">
            <span>
              <Film />
              {seconds(study.media.duration_ms)} clip
            </span>
            <span>
              <Grid2X2 />
              {Object.keys(study.polygons).length} zones
            </span>
            <span>
              <Activity />
              {study.windows.length} samples
            </span>
            {run && (isFrameReview(run) || isVideoReview(run)) && (
              <span>Saved Codex review · 4 fps</span>
            )}
            {study.id === 'demo' && study.media.demo === 1 && catalog.photo_study && (
              <a className="text-btn" href="#/photos/blind">
                <Camera />
                Try one photo
              </a>
            )}
            {run && (
              <button className="text-btn" onClick={() => open('spatial')}>
                <Box />
                3D shelf
              </button>
            )}
            {study.media.demo === 1 &&
              catalog.photo_study &&
              catalog.studies.some((s) => s.id === 'subtle') &&
              (study.id === 'subtle' ? (
                run && (
                  <button className="text-btn" onClick={() => open('eyes')}>
                    <Eye />
                    Inspect eye movement
                  </button>
                )
              ) : (
                <a className="text-btn" href="#/study/subtle">
                  <Eye />
                  Try the steady-head test
                </a>
              ))}
          </div>
        </div>
        <div className="actions">
          {study.id === 'demo' && study.media.demo === 1 && catalog.photo_study && (
            <a className="btn photo-entry" href="#/photos/sample">
              <Images />
              Explore 8 photos
            </a>
          )}
          {run && (
            <Menu
              text="Choose analysis"
              style="run-menu"
              label={
                <>
                  <Cpu />
                  <span>{runName(run)}</span>
                </>
              }
            >
              <small>Completed runs</small>
              {done.map((r) => (
                <button key={r.id} className={run.id === r.id ? 'selected' : ''} onClick={() => show(r)}>
                  <span>{runTitle(r)}</span>
                  {run.id === r.id && <Check />}
                </button>
              ))}
              <button onClick={() => open('quality')}>
                <Layers />
                Compare runs
              </button>
            </Menu>
          )}
          {portable ? (
            <button className="btn" onClick={() => open('quality')}>
              <Layers />
              Compare
            </button>
          ) : (
            <button className={'btn ' + (run ? '' : 'primary')} onClick={() => open('run')}>
              <CirclePlay />
              Run model
            </button>
          )}
          {run && (
            <Menu
              text="Export analysis"
              style="export"
              label={
                <>
                  <Download />
                  Export
                </>
              }
            >
              <small>Selected analysis</small>
              <button
                onClick={() => {
                  pinReport(run.id)
                  open('summary')
                }}
              >
                <Grid2X2 />
                Shelf report
              </button>
              <a
                href={asset(urls + '/export/' + run.id + '.csv')}
                download={'sightline-' + run.id.slice(0, 12) + '.csv'}
              >
                <FileSpreadsheet />
                Sample CSV
              </a>
              <a
                href={asset(urls + '/export/' + run.id + '.json')}
                download={'sightline-' + run.id.slice(0, 12) + '.json'}
              >
                <FileJson />
                Complete JSON
              </a>
              <button
                onClick={() => {
                  controls.video.current?.pause()
                  window.print()
                }}
              >
                <Printer />
                Print report
              </button>
              <a href={asset(urls + '/guide.png')} download="shelf-guide.png">
                <ArrowDownToLine />
                Shelf guide
              </a>
            </Menu>
          )}
          <Menu text="Study options" iconOnly label={<Ellipsis />}>
            <button onClick={() => open('review')}>
              <ListChecks />
              {study.reference_kind === 'scripted' ? 'Inspect targets' : 'Review labels'}
            </button>
            {!portable && (
              <button
                onClick={() => {
                  controls.video.current?.pause()
                  copy()
                }}
              >
                <CopyPlus />
                Copy layout
              </button>
            )}
            {run && !run.bundled && (
              <button
                className="red"
                onClick={() => {
                  setRemoveId(run.id)
                  open('deleteRun')
                }}
              >
                <Trash2 />
                Delete selected run
              </button>
            )}
            {study.reference_kind !== 'scripted' && (
              <button className="red" onClick={() => open('remove')}>
                <Trash2 />
                Delete study
              </button>
            )}
          </Menu>
        </div>
      </header>
      {error && <Notice tone="error">{error}</Notice>}
      {remaining
        .filter((r) => !hide.includes(r.id))
        .slice(0, 5)
        .map(task)}
      {warnings.map((w) => (
        <Notice key={w} tone="warn">
          {w}
        </Notice>
      ))}
      {run?.method === 'manual' && !isFrameReview(run) && !isVideoReview(run) && (
        <Notice tone="warn">Manual import · The model identity and viewed frames are unverified.</Notice>
      )}
      <div className="workspace-grid">
        <Player
          study={study}
          run={run}
          controls={controls}
          select={run ? select : undefined}
          initialTracking={initialTracking}
        />
        {run ? (
          <>
            <Attention {...{ study, run, controls, select }} />
            <Timeline
              {...{ study, run, controls, select, comparison, chooseComparison }}
              review={() => open('review')}
            />
            <Quality
              study={study}
              run={run}
              open={() => open('quality')}
              review={() => open('review')}
            />
          </>
        ) : (
          <section className="panel get-started">
            <ScanLine />
            <h2>{activeRun ? 'Processing clip' : 'Shelf ready'}</h2>
            <p>
              {activeRun
                ? 'You can review the clip while the model runs. Results appear here automatically.'
                : 'Run a model to see estimated looking time across your shelf, or add reference labels first.'}
            </p>
            {!activeRun && (
              <button className="btn primary" onClick={() => open('run')}>
                <Plus />
                Choose model
              </button>
            )}
            <button className="btn" onClick={() => open('review')}>
              <ListChecks />
              Review labels
            </button>
          </section>
        )}
      </div>
      {run && (
        <footer className="study-footer">
          <span>
            Estimates of apparent attention. Looking direction alone cannot establish purchase intent.
          </span>
          <button className="text-btn" onClick={() => open('quality')}>
            Run details
          </button>
        </footer>
      )}
      {panel === 'run' && (
        <RunDialog
          study={study}
          catalog={catalog}
          close={close}
          review={() => open('review')}
          started={async (id) => {
            close()
            choose(id)
            chooseComparison('reference')
            try {
              await reload()
            } catch (e) {
              setError(explain(e))
            }
          }}
        />
      )}
      {panel === 'summary' && reportId && (
        <ShelfReportDialog key={reportId} sid={study.id} rid={reportId} close={close} />
      )}
      {panel === 'review' && (
        <Review
          study={study}
          initial={focusWindow(study, controls.time)}
          close={close}
          update={setStudy}
        />
      )}
      {panel === 'eyes' && run && (
        <EyeStudy study={study} run={run} close={close} jump={(i) => jumpTo(run, i)} />
      )}
      {panel === 'spatial' && run && <Spatial study={study} run={run} close={close} />}
      {panel === 'quality' && run && (
        <QualityDialog study={study} run={run} close={close} go={jumpTo} review={() => open('review')} />
      )}
      {panel === 'remove' && (
        <Confirm
          title="Delete this study?"
          explain="This permanently removes the runs and labels. The silent video will be removed when no other study uses it. Saved shelf reports stay in the library."
          action="Delete study"
          onClose={close}
          onAccept={async () => {
            await api(urls, 'DELETE')
            removed()
          }}
        />
      )}
      {panel === 'deleteRun' && (
        <Confirm
          title="Delete this run?"
          explain="The stored estimates for this run will be removed. Your clip, layout, labels and other runs stay in the library."
          action="Delete run"
          onClose={close}
          onAccept={async () => {
            await api('/api/runs/' + removeId, 'DELETE')
            await reload()
            choose(null)
          }}
        />
      )}
    </main>
  )
}
