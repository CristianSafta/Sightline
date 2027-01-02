import './styles'
import { lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ViewBoundary } from './ViewBoundary'
import { createRoot } from 'react-dom/client'
import {
  History as HistoryIcon,
  Columns2,
  ChevronRight,
  CircleHelp,
  Video,
  FlaskConical,
  Hand,
  Images,
  LayoutDashboard,
  LibraryBig,
  Plus,
  ScanEye,
} from 'lucide-react'
import {
  api,
  type Capabilities,
  type Catalog,
  explain,
  isActive,
  type RunProgress,
  type Study,
  studyUrl,
} from './api'
import { Dialog, Menu, Notice, Spinner } from './kit'
import { DraftGuard, routePosition, type HashGuard } from './useDraftGuard'
import { ConnectionDialog, OpenAIButton, OpenAISettings } from './OpenAISettings'
import { asset, hosted, portable } from './portable'
import { Analyze } from './encounters/Analyze'
import { History } from './encounters/History'
import { Report } from './encounters/Report'
import { filmFrom } from './encounters/data'

const Library = lazy(() => import('./Library').then((m) => ({ default: m.Library })))
const Empty = lazy(() => import('./Library').then((m) => ({ default: m.Empty })))
const Setup = lazy(() => import('./Setup').then((m) => ({ default: m.Setup })))
const PhotoStudy = lazy(() => import('./PhotoStudy').then((m) => ({ default: m.PhotoStudy })))
const PhotoReplay = lazy(() => import('./PhotoReplay').then((m) => ({ default: m.PhotoReplay })))
const SurveyReport = lazy(() => import('./SurveyReport').then((m) => ({ default: m.SurveyReport })))
const RowsStudy = lazy(() => import('./RowsStudy').then((m) => ({ default: m.RowsStudy })))
const CompareSurveys = lazy(() =>
  import('./CompareSurveys').then((m) => ({ default: m.CompareSurveys })),
)
const Workspace = lazy(() => import('./Workspace').then((m) => ({ default: m.Workspace })))
const Benchmark = lazy(() => import('./Benchmark').then((m) => ({ default: m.Benchmark })))
const Swap = lazy(() => import('./Swap').then((m) => ({ default: m.Swap })))
const Actions = lazy(() => import('./Actions').then((m) => ({ default: m.Actions })))
const Shopper = lazy(() => import('./Shopper').then((m) => ({ default: m.Shopper })))
const Experiments = lazy(() =>
  import('./encounters/Experiments').then((m) => ({ default: m.Experiments })),
)

function Help({ close }: { close: () => void }) {
  return (
    <Dialog title="How Sightline works" close={close}>
      <div className="dialog-body stack-gap">
        <div>
          <h3>One video, two independent readings</h3>
          <p>
            Use a short, steady shot of one shopper. The app makes a silent 12 fps copy. Choose Gaze-LLE
            or PaGE for local gaze estimation. Astra can run alongside either model or on its own.
          </p>
        </div>
        <div>
          <h3>The attention heatmap</h3>
          <p>
            Local models check 12 moments by default. In Astra’s Native video mode, Standard, Detailed
            and High density check gaze about once, twice or four times per second, with at least 12
            checks. Choose Every frame on either model to request all 12 frames per second. Unclear and
            offscreen readings stay off the map.
          </p>
        </div>
        <div>
          <h3>What the shopper did</h3>
          <p>
            Look under <strong>Product paths</strong> for pickups, inspections and returns. A pickup
            alone cannot confirm a purchase. Under <strong>Access issues &amp; dropped items</strong>,
            look for reaches that fall short, physical obstacles and items that fall.
          </p>
          <p>
            Select an observation to replay its evidence. “None seen” applies to the frames Astra
            reviewed. A dash means the field was unassessed.
          </p>
        </div>
        <div>
          <h3>Privacy and usage</h3>
          <p>
            Use footage you have permission to analyze. The installed app stores silent videos and
            results on this computer until you delete them. Anyone with access to this workspace may see
            them. Keep it private.
          </p>
          <p>
            Native video uploads one silent copy to OpenAI. Every frame uses two paid requests for clips
            over 18 seconds. Other video runs use one. Each allows up to eight video reads. Sightline
            requests a one-hour expiry and deletion after analysis. Selected stills sends up to 60
            pictures in up to three paid requests. Both modes may show faces. Your key stays in server
            memory for this session. Disconnecting stops new requests. In-flight requests can finish.
          </p>
        </div>
        {portable && (
          <>
            <Notice>
              This is a read-only preview of the video report. Open Start Sightline.cmd in the project
              folder to analyze new videos.
            </Notice>
            <a className="text-btn" href={asset('/notices.txt')} download="Sightline-notices.txt">
              Third-party notices
            </a>
          </>
        )}
        <a className="text-btn" href="#/experiments" onClick={close}>
          <FlaskConical /> See the experiments
        </a>
        <p className="tiny">
          Independent engineering project by Cristian Safta with Codex · Unaffiliated with Auki Labs
        </p>
      </div>
    </Dialog>
  )
}
function App() {
  const [hash, setHash] = useState(window.location.hash)
  const [readingFile, setReadingFile] = useState(
    () => portable && !hosted && document.readyState === 'loading',
  )
  const [loaded, setCatalog] = useState<(Catalog & { full: boolean }) | null>(null)
  const [study, setStudy] = useState<Study | null>(null)
  const [help, setHelp] = useState(false)
  const [connection, configure] = useState(
    () =>
      !portable && new URLSearchParams(window.location.hash.split('?')[1]).get('connect') === 'openai',
  )
  const updateConnection = useCallback((connected: boolean) => {
    setCatalog((c) =>
      c && c.astra !== connected ? { ...c, astra: connected, visit_astra: connected } : c,
    )
  }, [])
  useEffect(() => {
    if (portable) return
    const refresh = () => {
      void api<{ source: string }>('/api/openai/connection')
        .then((s) => updateConnection(s.source !== 'none'))
        .catch(() => {})
    }
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [updateConnection])
  const [setup, setSetup] = useState<'new' | 'copy' | 'photos' | null>(null)
  const [launch, setLaunch] = useState('')
  const [error, setError] = useState('')
  const loadToken = useRef(0)
  const draftGuard = useRef<HashGuard | null>(null)
  const comparing = hash.split('?')[0] === '#/photos/compare'
  const comparingRows = hash.split('?')[0] === '#/photos/rows'
  const replay = hash.split('?')[0] === '#/photos/sample'
  const path = hash.split('?')[0]
  const shopper = path === '#/shopper'
  const reportId =
    path.match(/^#\/report\/(example|[0-9a-f]{32})$/)?.[1] ??
    (portable && (!path || path === '#/') ? 'example' : null)
  const primary = reportId
    ? 'report'
    : path === '#/history' && !portable
      ? 'history'
      : path === '#/experiments'
        ? 'experiments'
        : ['', '#/', '#/analyze'].includes(path)
          ? 'analyze'
          : null
  const survey = hash.split('?')[0] === '#/photos'
  const needLibrary = !primary || portable
  const catalog = needLibrary && !loaded?.full ? null : loaded
  const page =
    primary ??
    (shopper
      ? 'shopper'
      : comparing ||
          comparingRows ||
          replay ||
          survey ||
          ['#/photos/examples', '#/photos/blind'].includes(hash)
        ? 'photos'
        : hash.split('?')[0] === '#/actions'
          ? 'actions'
          : hash === '#/library'
            ? 'library'
            : hash === '#/benchmark'
              ? 'benchmark'
              : hash === '#/swap'
                ? 'swap'
                : 'study')
  const sid = hash.split('?')[0].match(/^#\/study\/([a-z0-9-]+)$/)?.[1]
  const query = new URLSearchParams(hash.split('?')[1] ?? '')
  // The example report and first pair ship before the offline module runs.
  const film = filmFrom(query.get('film'))
  const waitingForMedia =
    readingFile &&
    !(reportId === 'example' && film === 'A') &&
    !(shopper && (query.get('view') ?? 'pair') === 'pair')
  const preferredId = sid ?? study?.id
  const displayId = preferredId ?? catalog?.studies[0]?.id
  const pick = (id: string) => {
    window.location.hash = '/study/' + id
  }
  const load = useCallback(async () => {
    const serial = ++loadToken.current
    try {
      const c: Catalog = needLibrary
        ? await api<Catalog>('/api/catalog')
        : { ...(await api<Capabilities>('/api/capabilities')), studies: [] }
      const id =
        sid ??
        c.studies.find((s) => s.id === preferredId)?.id ??
        c.studies.find((s) => s.id === 'demo')?.id ??
        c.studies[0]?.id
      let data = null
      if (id && page === 'study' && c.studies.some((s) => s.id === id))
        data = await api<Study>(studyUrl(id))
      if (serial !== loadToken.current) return
      setCatalog({ ...c, full: needLibrary })
      if (page === 'study') {
        setStudy(data)
        if (!data && sid) window.location.hash = '/library'
      }
      setError('')
    } catch (e) {
      if (serial === loadToken.current) throw e
    }
  }, [sid, page, preferredId, needLibrary])
  useEffect(() => {
    let current = routePosition()
    const listener = (event: HashChangeEvent) => {
      if (event.newURL !== window.location.href) return
      const next = routePosition(current.index + 1)
      if (draftGuard.current)
        return draftGuard.current(current.index < 0 ? 0 : next.index - current.index)
      current = next
      setHash(window.location.hash)
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', listener)
    // Catch navigation between the first render and attaching the listener.
    setHash(window.location.hash)
    return () => window.removeEventListener('hashchange', listener)
  }, [])
  useEffect(() => {
    if (!readingFile) return
    const ready = () => setReadingFile(false)
    if (document.readyState !== 'loading') return ready()
    document.addEventListener('DOMContentLoaded', ready, { once: true })
    return () => document.removeEventListener('DOMContentLoaded', ready)
  }, [readingFile])
  useEffect(() => {
    setError('')
    void load().catch((e) => setError(explain(e)))
    // Hash aliases and in-page controls can leave the data request unchanged.
    // Invalidate it only when this view stops using it.
    return () => {
      loadToken.current++
    }
  }, [load])
  const running = useMemo(
    () => catalog?.studies.flatMap((s) => s.runs.filter(isActive).map((r) => r.id)) ?? [],
    [catalog],
  )
  const active = needLibrary && running.length > 0
  useEffect(() => {
    if (!active) return
    let stopped = false
    const poll = async () => {
      const serial = loadToken.current
      try {
        const rows = await api<RunProgress[]>('/api/runs/active')
        if (!stopped && serial === loadToken.current) {
          const progress = new Map(rows.map((row) => [row.id, row]))
          if (progress.size !== running.length || running.some((id) => !progress.has(id))) {
            // New or finished work changes the result set. Fetch it once.
            await load()
          } else {
            const patch = <T extends RunProgress>(run: T): T =>
              progress.has(run.id) ? { ...run, ...progress.get(run.id) } : run
            setCatalog(
              (c) =>
                c && {
                  ...c,
                  studies: c.studies.map((s) =>
                    s.runs.some(isActive) ? { ...s, runs: s.runs.map(patch) } : s,
                  ),
                },
            )
            setStudy((s) => s && { ...s, runs: s.runs.map(patch) })
            setError('')
          }
        }
      } catch (e) {
        if (!stopped) setError(explain(e))
      }
      if (!stopped) handle = window.setTimeout(poll, 1250)
    }
    let handle = window.setTimeout(poll, 1250)
    return () => {
      stopped = true
      window.clearTimeout(handle)
    }
  }, [active, running, load])
  const create = () => {
    setSetup('new')
  }
  const nav = [
    ['shopper', ScanEye, 'Shopper', '#/shopper'],
    ['study', LayoutDashboard, 'Workspace', displayId ? '#/study/' + displayId : '#/'],
    ['photos', Images, 'Photos', '#/photos'],
    ['actions', Hand, 'Actions', '#/actions'],
    ['swap', Columns2, 'Shelf swap', '#/swap'],
    ['benchmark', FlaskConical, 'Benchmark', '#/benchmark'],
    ['library', LibraryBig, 'Library', '#/library'],
  ] as const
  return (
    <DraftGuard value={draftGuard}>
      <OpenAISettings value={() => configure(true)}>
        <header className={'app-header sl-header' + (primary ? '' : ' sl-lab-header')}>
          <div className="inner">
            <a className="brand" href={portable ? '#/report/example' : '#/analyze'}>
              <img src={asset('/mark.svg')} alt="" width="34" height="34" />
              Sightline
            </a>
            <nav aria-label="Main">
              {portable ? (
                <a href="#/report/example" aria-current={reportId ? 'page' : undefined}>
                  <ScanEye />
                  Example report
                </a>
              ) : (
                <a
                  href="#/analyze"
                  aria-current={primary === 'analyze' || reportId === 'example' ? 'page' : undefined}
                >
                  <Video />
                  Analyze
                </a>
              )}
              {!portable && (
                <a
                  href="#/history"
                  aria-current={
                    primary === 'history' || (reportId && reportId !== 'example') ? 'page' : undefined
                  }
                >
                  <HistoryIcon />
                  History
                </a>
              )}
              <a
                href="#/experiments"
                aria-current={!primary || primary === 'experiments' ? 'page' : undefined}
              >
                <FlaskConical />
                Experiments
              </a>
              {portable && (
                <a href="#/analyze" aria-current={primary === 'analyze' ? 'page' : undefined}>
                  Run locally
                </a>
              )}
            </nav>
            <div className="top-actions">
              {(!portable || !primary) && (
                <OpenAIButton header connected={!portable && !!catalog?.astra} />
              )}
              <button
                className="icon help"
                aria-label="Help and privacy"
                title="Help and privacy"
                onClick={() => setHelp(true)}
              >
                <CircleHelp />
              </button>
            </div>
          </div>
          {!primary && (
            <div className="sl-archive">
              <div>
                <a className="text-btn" href="#/experiments">
                  Experiments
                </a>
                <ChevronRight />
                <span>{nav.find((n) => n[0] === page)?.[2]}</span>
                <Menu text="Research tools" label="Research tools">
                  {nav.map(([id, Icon, title, url]) =>
                    (id === 'photos' && !catalog?.photo_study) ||
                    (id === 'swap' && !catalog?.studies.some((s) => s.id === 'rotation')) ? null : (
                      <a key={id} href={url} aria-current={page === id ? 'page' : undefined}>
                        <Icon />
                        {title}
                        {id === 'library' && active && <span className="dot busy" />}
                      </a>
                    ),
                  )}
                </Menu>
                {!portable && ['study', 'photos', 'library'].includes(page) && (
                  <button className="btn" onClick={create}>
                    <Plus />
                    New analysis
                  </button>
                )}
              </div>
            </div>
          )}
        </header>
        <ViewBoundary route={hash}>
          {error && (
            <div className="page stack-gap" role="alert">
              <Notice tone="error">{error}</Notice>
              <button className="btn" onClick={() => void load().catch((e) => setError(explain(e)))}>
                Retry connection
              </button>
            </div>
          )}
          {error && (!catalog || (page === 'study' && study?.id !== displayId)) ? null : !catalog ||
            waitingForMedia ? (
            <div className="loading" role="status">
              <Spinner label={waitingForMedia ? 'Loading offline examples…' : 'Opening workspace…'} />
            </div>
          ) : primary ? (
            <main className="sl-body" key={path}>
              {reportId ? (
                <Report
                  key={hash}
                  id={reportId}
                  film={film}
                  input={query.get('input') === 'stills' ? 'stills' : 'video'}
                  initialSample={Number(query.get('sample'))}
                />
              ) : primary === 'history' ? (
                <History />
              ) : primary === 'experiments' ? (
                <Experiments shopbench={!!catalog?.shopbench} />
              ) : (
                <Analyze key={query.get('from') || 'new'} catalog={catalog} from={query.get('from')} />
              )}
            </main>
          ) : page === 'shopper' ? (
            <Shopper
              query={query}
              astra={!portable && !!catalog.visit_astra}
              detector={catalog.detector}
            />
          ) : page === 'library' ? (
            <Library {...{ catalog, pick, create }} refresh={!!setup} />
          ) : page === 'photos' ? (
            comparing ? (
              <CompareSurveys
                key={hash}
                initial={query.get('from') ?? undefined}
                example={query.get('example') ?? undefined}
                mapDay={query.get('trace') ?? undefined}
                mapReader={query.get('reader') ?? undefined}
                moves={
                  catalog.photo_study &&
                  ['demo', 'rotation'].every((id) => catalog.studies.some((s) => s.id === id))
                }
              />
            ) : replay ? (
              <PhotoReplay
                query={query}
                create={() => setSetup('photos')}
                replaceView={(next) => {
                  const address = '#/photos/sample' + (next ? '?' + next : '')
                  window.history.replaceState(window.history.state, '', address)
                  setHash(address)
                }}
              />
            ) : comparingRows ? (
              <RowsStudy
                query={query}
                create={() => setSetup('photos')}
                replaceView={(next) => {
                  const address = '#/photos/rows' + (next ? '?' + next : '')
                  window.history.replaceState(window.history.state, '', address)
                  setHash(address)
                }}
              />
            ) : survey ? (
              <SurveyReport
                create={() => setSetup('photos')}
                query={query}
                replaceView={(next) => {
                  // Preserve the filters when reloading a local file. Changing a filter
                  // should neither scroll the grid away nor add a browser history entry.
                  const address = '#/photos' + (next ? '?' + next : '')
                  window.history.replaceState(window.history.state, '', address)
                  setHash(address)
                }}
              />
            ) : (
              <PhotoStudy
                key={hash}
                startBlind={hash === '#/photos/blind'}
                create={() => setSetup('photos')}
              />
            )
          ) : page === 'actions' ? (
            <Actions
              query={query}
              replaceView={(next) => {
                const address = '#/actions' + (next ? '?' + next : '')
                window.history.replaceState(window.history.state, '', address)
                setHash(address)
              }}
            />
          ) : page === 'benchmark' ? (
            <Benchmark />
          ) : page === 'swap' ? (
            <Swap />
          ) : !study || study.id !== displayId ? (
            catalog.studies.length ? (
              <div className="loading">
                <Spinner />
              </div>
            ) : (
              <Empty create={create} />
            )
          ) : (
            <Workspace
              key={study.id + hash}
              initialTime={Number(query.get('at'))}
              initialRun={query.get('run')}
              initialTracking={query.get('view') === 'tracking'}
              {...{ study, catalog, pick }}
              setStudy={(s) => {
                loadToken.current++
                setStudy(s)
              }}
              reload={load}
              copy={() => setSetup('copy')}
              removed={() => {
                setStudy(null)
                window.location.hash = '/library'
              }}
              openRun={launch === study.id}
              reset={() => setLaunch('')}
            />
          )}
        </ViewBoundary>
        {setup && (
          <ViewBoundary route={setup} close={() => setSetup(null)}>
            <Setup
              startPhotos={setup === 'photos'}
              catalog={catalog}
              base={setup === 'copy' ? study : null}
              close={() => setSetup(null)}
              created={(id) => {
                setSetup(null)
                setLaunch(id)
                pick(id)
              }}
            />
          </ViewBoundary>
        )}
        {catalog && help && <Help close={() => setHelp(false)} />}
        {connection && <ConnectionDialog close={() => configure(false)} update={updateConnection} />}
      </OpenAISettings>
    </DraftGuard>
  )
}
createRoot(document.getElementById('root')!).render(
  hosted && (window.location.protocol === 'file:' || !window.isSecureContext) ? (
    <main className="page empty-page">
      <h1>Open the web preview over HTTPS or localhost</h1>
      <p>
        This version loads examples on demand. For an offline copy, open Sightline.html from
        Sightline-review.zip.
      </p>
    </main>
  ) : (
    <App />
  ),
)
