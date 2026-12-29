import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  BookOpen,
  Columns2,
  ChevronRight,
  CircleHelp,
  ExternalLink,
  FlaskConical,
  FolderOpen,
  Hand,
  Images,
  LayoutDashboard,
  LibraryBig,
  Plus,
  ScanEye,
  Search,
} from 'lucide-react'
import { api, type Catalog, explain, isActive, mediaUrl, runName, type Study, studyUrl } from './api'
import { Dialog, Notice, Spinner } from './kit'
import { DraftGuard, routePosition, type HashGuard } from './useDraftGuard'
import { SavedReports } from './ShelfReports'
import { SavedPhotos } from './PhotoReports'
import { SavedVisits } from './CustomerReports'
import { Setup } from './Setup'
import { PhotoStudy } from './PhotoStudy'
import { PhotoReplay } from './PhotoReplay'
import { SurveyReport } from './SurveyReport'
import { RowsStudy } from './RowsStudy'
import { CompareSurveys } from './CompareSurveys'
import { Workspace } from './Workspace'
import { Benchmark } from './Benchmark'
import { Swap } from './Swap'
import { Actions } from './Actions'
import { Shopper } from './Shopper'
import { asset, hosted, portable } from './portable'
import { seconds, when } from './utils'
import './style.css'
import './responsive.css'
import './swap.css'

function Help({ close, catalog }: { close: () => void; catalog: Catalog }) {
  return (
    <Dialog title="Using Sightline" close={close}>
      <div className="dialog-body stack-gap">
        <div>
          <h3>What happens after a look?</h3>
          <p>
            Compare two pairs of visits to the same shelf. Both pairs give identical attention totals.
            Follow the hand to see what changes. Then test the idea on your own short clip.
          </p>
        </div>
        {portable && (
          <Notice>
            {hosted
              ? 'Examples load from this site. Your survey photos stay in this tab.'
              : 'This file works offline.'}{' '}
            Try one of 14 scripted visits or mark your own pictures and import replies. The installed app
            adds direct model runs, video studies, labels and a local library.
          </Notice>
        )}
        <div className="guide-row">
          <ScanEye />
          <div>
            <h3>Follow one visit</h3>
            <p>
              Watch the seven-second film. Check the five pictures that Astra saw. Switch the opening
              look while the hand movement stays the same.
            </p>
            <a href="#/shopper" onClick={close} className="text-btn">
              Follow the shopper
            </a>
          </div>
        </div>
        <div className="guide-row">
          <FlaskConical />
          <div>
            <h3>Check the evidence on people</h3>
            <p>
              Shuffle shelf answers, compare gaze with object movements or change the cut around a
              gesture. The camera tests and wearable measurements use separate datasets.
            </p>
            <a href="#/shopper?view=evidence" onClick={close} className="text-btn">
              Evidence
            </a>
          </div>
        </div>
        <div className="guide-row">
          <Hand />
          <div>
            <h3>Review one gesture</h3>
            <p>
              Use a seven-second example or a clip you have permission to review. Trim around the reach,
              then inspect each picture. Import replies can load saved answers for matching examples.
              Local clips stay in this tab. Share exported pictures only with permission.
            </p>
            <a href="#/shopper?view=try" onClick={close} className="text-btn">
              Try a clip
            </a>
          </div>
        </div>
        {catalog.photo_study && (
          <div className="guide-row">
            <Images />
            <div>
              <h3>Explore the photo heatmap</h3>
              <p>
                Choose a count to see the photos behind it. Inspect the run to follow the saved replies
                through a database restart. Choose Replay Astra QR batch to import those answers
                yourself. Auki calibration opens the same bay with a deliberate shelf measurement error.
              </p>
              <a href="#/photos/sample" onClick={close} className="text-btn">
                Explore 8 photos
              </a>
            </div>
          </div>
        )}
        <div className="guide-row">
          <Hand />
          <div>
            <h3>Separate a look from a reach</h3>
            <p>
              Change one pose at a time. See how each reader handles a hand reaching away from the
              direction of the head.
            </p>
            <a href="#/actions" onClick={close} className="text-btn">
              Explore actions
            </a>
          </div>
        </div>
        <div className="guide-row">
          <ScanEye />
          <div>
            <h3>Look for evidence</h3>
            <p>
              Choose a zone to find its first appearance. The heatmap shows total estimated time across
              the clip. Its spots represent whole regions. Switch to Tracking for individual estimates
              when available.
            </p>
          </div>
        </div>
        <div className="guide-row">
          <LayoutDashboard />
          <div>
            <h3>Read the timeline</h3>
            <p>
              Each sample represents up to half a second. Solid grey means off shelf. Stripes mean
              unknown. Space plays or pauses. Left and right arrows move one sample.
            </p>
          </div>
        </div>
        {!portable ? (
          <div className="guide-row">
            <BookOpen />
            <div>
              <h3>Test your own clip</h3>
              <p>
                Create a study from a short recording you have permission to use. Mark the shelf and one
                shopper. For independent labels, choose Review labels before running a model. Use O for
                off shelf, U for unknown, and Z to undo. For stills, choose New analysis → Photo survey.
                Each picture contributes one observation.
              </p>
            </div>
          </div>
        ) : (
          <div className="guide-row">
            <BookOpen />
            <div>
              <h3>Compare the methods</h3>
              <p>
                Switch between recorded runs in the workspace. Try a blind read in Photos, or start a
                photo survey to mark a shelf and import an answer. Shelf swap replays the same motion
                with different product positions. Benchmark covers published retail datasets.
              </p>
            </div>
          </div>
        )}
        {!portable && (
          <details>
            <summary>Models and privacy</summary>
            <p>
              Gaze-LLE · {catalog.gaze ? 'Local model ready' : 'Setup required'}. Estimates a target in
              the image from the tracked head and scene. Saved video may still show identifiable faces.
            </p>
            <p>
              GPT-6.3 Astra ·{' '}
              {catalog.astra ? 'Key configured, access unverified' : 'No API key configured'}. Each cloud
              run requires confirmation. An imported answer is labelled separately.
            </p>
            <p>
              In Shopper, Try a clip keeps video in your tab. Saving sends only a count table and report
              details to this computer. Video studies in Workspace store silent clips and estimates until
              you delete their studies. You can remove a study from its options menu. Saved shelf reports
              keep aggregate values separately until you remove them from the library. The built-in scene
              is synthetic.
            </p>
            <a
              className="text-btn"
              href="https://developers.openai.com/api/docs/guides/tools-video-understanding"
              target="_blank"
              rel="noreferrer"
            >
              OpenAI video guide <ExternalLink />
            </a>
          </details>
        )}
        {portable && (
          <a className="text-btn" href={asset('/notices.txt')} download="Sightline-notices.txt">
            Third-party notices
          </a>
        )}
        <details>
          <summary>How it was built</summary>
          <p>
            Cristian chose the attention problem and asked what Astra could add beyond a heatmap. Codex
            and delegated agents researched the question, built the application and ran the evaluations.
            Separate Astra sessions supplied recorded visual answers. The paid API routes were tested
            with simulated responses.
          </p>
          <p>
            The React client runs Auki QR Lab and PnP Lab in WebAssembly. The installed Python service
            stores survey counts and simulated inspection histories in SQLite. The location example uses
            the Cactus position format with invented coordinates.
          </p>
        </details>
        <p className="tiny">Independent engineering project · Unaffiliated with Auki Labs</p>
      </div>
    </Dialog>
  )
}
function Library({
  catalog,
  pick,
  create,
  refresh,
}: {
  refresh: boolean
  catalog: Catalog
  pick: (id: string) => void
  create: () => void
}) {
  const [filter, set] = useState('')
  const items = catalog.studies.filter((s) =>
    s.title.toLowerCase().includes(filter.trim().toLowerCase()),
  )
  return (
    <main className="page library">
      <header className="workspace-top">
        <div>
          <h1>Study library</h1>
          <p>
            {catalog.studies.length}{' '}
            {portable
              ? 'bundled video studies'
              : (catalog.studies.length === 1 ? 'study' : 'studies') + ' on this computer'}
            {portable && catalog.photo_study && (
              <>
                {' · '}
                <a href="#/photos/sample" className="text-btn">
                  Explore 8 photos
                </a>
              </>
            )}
          </p>
        </div>
        <label className="search">
          <Search />
          <input
            type="search"
            placeholder={portable ? 'Find a study' : 'Find a study or report'}
            aria-label="Search studies"
            value={filter}
            onChange={(e) => set(e.target.value)}
          />
        </label>
      </header>
      {!portable && (
        <>
          <SavedVisits query={filter} />
          <SavedReports query={filter} />
          <SavedPhotos key={refresh ? 'working' : 'ready'} query={filter} />
        </>
      )}
      {items.length ? (
        <div className="study-list">
          {items.map((item) => {
            const runs = item.runs.filter((r) => r.status === 'done')
            const active = item.runs.find(isActive)
            return (
              <button className="panel library-item" key={item.id} onClick={() => pick(item.id)}>
                <div className="thumb">
                  <img alt="" src={mediaUrl(item.media_id, 'frame.webp')} />
                  <span>{seconds(item.duration_ms)}</span>
                </div>
                <div className="item-body">
                  <div className="section-top">
                    <h3>{item.title}</h3>
                    <ChevronRight />
                  </div>
                  <p>
                    {item.demo ? 'Synthetic scene' : when(item.created)} ·{' '}
                    {item.layout.rows * item.layout.cols} zones · {runs.length}{' '}
                    {runs.length === 1 ? 'run' : 'runs'}
                  </p>
                  {active ? (
                    <Spinner label={active.progress + '% complete'} />
                  ) : (
                    <div className="tags">
                      {[...new Set(runs.map((r) => runName(r)))].map((m) => (
                        <span className="badge" key={m}>
                          {m}
                        </span>
                      ))}
                      {!runs.length && <span className="badge">Ready to analyse</span>}
                    </div>
                  )}
                </div>
              </button>
            )
          })}
          {!portable && (
            <button className="new-tile" onClick={create}>
              <Plus />
              New analysis
            </button>
          )}
        </div>
      ) : (
        <Empty filtered={!!filter} create={create} />
      )}
    </main>
  )
}

function Empty({ filtered = false, create }: { filtered?: boolean; create: () => void }) {
  return (
    <div className="page empty-page">
      <FolderOpen />
      <h2>{filtered ? 'No matching results' : 'Create your first study'}</h2>
      <p>
        {filtered
          ? 'Try a different title.'
          : 'Start with a short, fixed-camera recording of a shopper and a shelf.'}
      </p>
      {!portable && (
        <button className="btn primary" onClick={create}>
          <Plus />
          New analysis
        </button>
      )}
    </div>
  )
}

function App() {
  const [hash, setHash] = useState(window.location.hash)
  const [readingFile, setReadingFile] = useState(
    () => portable && !hosted && document.readyState === 'loading',
  )
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [study, setStudy] = useState<Study | null>(null)
  const [help, setHelp] = useState(false)
  const [setup, setSetup] = useState<'new' | 'copy' | 'photos' | null>(null)
  const [launch, setLaunch] = useState('')
  const [error, setError] = useState('')
  const loadToken = useRef(0)
  const draftGuard = useRef<HashGuard | null>(null)
  const comparing = hash.split('?')[0] === '#/photos/compare'
  const comparingRows = hash.split('?')[0] === '#/photos/rows'
  const replay = hash.split('?')[0] === '#/photos/sample'
  const shopper = hash.split('?')[0] === '#/shopper' || (portable && !hash)
  const survey = hash.split('?')[0] === '#/photos'
  const page = shopper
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
              : 'study'
  const sid = hash.split('?')[0].match(/^#\/study\/([a-z0-9-]+)$/)?.[1]
  const query = new URLSearchParams(hash.split('?')[1] ?? '')
  // Only Compare visits and Help have all their media before the offline module.
  const waitingForMedia = readingFile && !(shopper && (query.get('view') ?? 'pair') === 'pair')
  const displayId = sid ?? study?.id ?? catalog?.studies[0]?.id
  const pick = (id: string) => {
    window.location.hash = '/study/' + id
  }
  const load = useCallback(async () => {
    const serial = ++loadToken.current
    try {
      const c = await api<Catalog>('/api/catalog')
      const id =
        sid ??
        c.studies.find((s) => s.id === displayId)?.id ??
        c.studies.find((s) => s.id === 'demo')?.id ??
        c.studies[0]?.id
      let data = null
      if (id && page === 'study' && c.studies.some((s) => s.id === id))
        data = await api<Study>(studyUrl(id))
      if (serial !== loadToken.current) return
      setCatalog(c)
      if (page === 'study') {
        setStudy(data)
        if (!data && sid) window.location.hash = '/library'
      }
      setError('')
    } catch (e) {
      if (serial === loadToken.current) throw e
    }
  }, [sid, page, displayId])
  useEffect(() => {
    let current = routePosition()
    const listener = (event: HashChangeEvent) => {
      if (event.newURL !== window.location.href) return
      const next = routePosition(current.index + 1)
      if (draftGuard.current)
        return draftGuard.current(current.index < 0 ? 0 : next.index - current.index)
      current = next
      loadToken.current++
      setHash(window.location.hash)
      setError('')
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
    void load().catch((e) => setError(explain(e)))
  }, [load])
  const active = catalog?.studies.some((s) => s.runs.some(isActive))
  useEffect(() => {
    if (!active) return
    let stopped = false
    const poll = async () => {
      try {
        await load()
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
  }, [active, load])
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
      <header className="app-header">
        <div className="inner">
          <a className="brand" href={nav[0][3]}>
            <img src={asset('/mark.svg')} alt="" width="34" height="34" />
            Sightline
          </a>
          <nav>
            {nav.map(([id, Icon, title, url]) =>
              (id === 'photos' && !catalog?.photo_study) ||
              (id === 'swap' && !catalog?.studies.some((s) => s.id === 'rotation')) ? null : (
                <a
                  key={id}
                  href={url}
                  aria-label={title}
                  aria-current={page === id ? 'page' : undefined}
                >
                  <Icon />
                  {id === 'study' || id === 'swap' || id === 'benchmark' ? (
                    <>
                      <span className="nav-long">{title}</span>
                      <span className="nav-short">
                        {{ study: 'Video', swap: 'Swap', benchmark: 'Tests' }[id]}
                      </span>
                    </>
                  ) : (
                    title
                  )}
                  {id === 'library' && active && <span className="dot busy" />}
                </a>
              ),
            )}
          </nav>
          <div className="top-actions">
            {portable ? (
              <button className="btn primary" onClick={() => setHelp(true)}>
                <BookOpen />
                How it works
              </button>
            ) : (
              <>
                <button
                  className="icon help"
                  aria-label="Help and privacy"
                  title="Help and privacy"
                  onClick={() => setHelp(true)}
                >
                  <CircleHelp />
                </button>
                <button className="btn primary" onClick={create}>
                  <Plus size={17} />
                  New analysis
                </button>
              </>
            )}
          </div>
        </div>
      </header>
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
      ) : page === 'shopper' ? (
        <Shopper query={query} />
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
      {setup && (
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
      )}
      {catalog && help && <Help catalog={catalog} close={() => setHelp(false)} />}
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
