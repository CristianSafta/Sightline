import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  EyeOff,
  Film,
  Images,
  ScanFace,
} from 'lucide-react'
import { api, explain, type Box, type Layout, type Point } from './api'
import { asset, downloadJson, thumbnail } from './portable'
import { Notice, Spinner } from './kit'
import { clock, grid, percent, project, zoneName, zones } from './utils'
import './examples.css'

type Answer = { zone: string; reason: string; point?: Point | null }
export type Picture = {
  sid: string
  title: string
  ms: number
  head: Box
  asset: string
  jpeg_sha256: string
  reference: string
  photo: Answer & { choice?: string }
  gaze: Answer & { version?: string }
  video: Answer
}
export type PhotoData = { layout: Layout; photos: Picture[] }
const methods = ['photo', 'video', 'gaze'] as const
type Source = (typeof methods)[number]
const labels: Record<Source, string> = {
  photo: 'Astra · photo',
  video: 'Astra · video',
  gaze: 'Gaze-LLE · photo',
}
const describe = (layout: Layout, zone: string) =>
  zone.length === 2 ? zone + ' · ' + zoneName(layout, zone) : zoneName(layout, zone)

export function MarkedFrame({
  photo: p,
  layout,
  estimate,
  show,
}: {
  photo: Pick<Picture, 'head' | 'asset'>
  layout: Layout
  estimate?: Pick<Answer, 'zone' | 'point'>
  show: boolean
}) {
  const [l, t, r, b] = p.head
  const pick = estimate?.zone
  return (
    <div className="example-frame">
      <img src={asset(p.asset)} alt="Synthetic shopper in front of a refrigerated drinks shelf" />
      {show && (
        <>
          <svg aria-hidden="true" viewBox="0 0 1000 1000" preserveAspectRatio="none">
            {Object.entries(grid(layout)).map(([id, poly]) => (
              <polygon
                key={id}
                points={poly.map(([x, y]) => x * 1000 + ',' + y * 1000).join(' ')}
                fill={id === pick ? '#1de6c351' : '#13254c17'}
                stroke={id === pick ? 'white' : '#91f8ff'}
                strokeWidth={id === pick ? 2.5 : 1.5}
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
          <div
            className="head-marker"
            style={{
              left: l * 100 + '%',
              top: t * 100 + '%',
              width: (r - l) * 100 + '%',
              height: (b - t) * 100 + '%',
            }}
          />
          {zones(layout.rows, layout.cols).map((id, i) => {
            const [x, y] = project(
              layout.corners,
              ((i % layout.cols) + 0.5) / layout.cols,
              (Math.floor(i / layout.cols) + 0.5) / layout.rows,
            )
            return (
              <span
                key={id}
                className={pick === id ? 'picked' : ''}
                style={{ left: x * 100 + '%', top: y * 100 + '%' }}
              >
                {layout.cols === 1 ? (id === 'A1' ? 'Upper' : 'Lower') : id}
              </span>
            )
          })}
          {estimate?.point && (
            <i style={{ left: estimate.point[0] * 100 + '%', top: estimate.point[1] * 100 + '%' }} />
          )}
        </>
      )}
    </div>
  )
}

export function PhotoStrip({
  photos,
  index,
  go,
  matches,
}: {
  photos: Picture[]
  index: number
  go: (index: number) => void
  matches?: (p: Picture) => boolean
}) {
  return (
    <div className="example-strip" role="group" aria-label="Study photographs">
      {photos.map((p, i) => (
        <button
          aria-label={'Open photo ' + (i + 1)}
          aria-pressed={index === i}
          disabled={matches && !matches(p)}
          key={p.asset}
          onClick={() => go(i)}
        >
          <img src={thumbnail(p.asset)} alt="" />
          <span>{i + 1}</span>
        </button>
      ))}
    </div>
  )
}

export function HeadDetail({ head: [l, t, r, b], src }: { head: Box; src: string }) {
  const width = Math.round(1280 * (r - l)),
    height = Math.round(720 * (b - t))
  return (
    <div className="example-detail" title={'Head crop · ' + width + ' × ' + height + ' source pixels'}>
      <div style={{ aspectRatio: width / height }}>
        <img
          alt="Crop of the marked head"
          src={src}
          style={{
            width: 100 / (r - l) + '%',
            height: 100 / (b - t) + '%',
            left: (-100 * l) / (r - l) + '%',
            top: (-100 * t) / (b - t) + '%',
          }}
        />
      </div>
      <small>
        {width} × {height} px
      </small>
    </div>
  )
}

function StudyView({
  data,
  create,
  startBlind,
}: {
  data: PhotoData
  create: () => void
  startBlind: boolean
}) {
  const { layout, photos } = data
  const [index, move] = useState(startBlind && photos.length > 1 ? 1 : 0)
  const [source, setSource] = useState<Source>('photo')
  const [show, overlay] = useState(true)
  const [blind, hide] = useState(startBlind)
  const [answer, choose] = useState('')
  const [scope, select] = useState('all')
  const browser = useRef<HTMLElement>(null)
  const promptHeading = useRef<HTMLHeadingElement>(null)
  const startingRead = useRef(false)
  useLayoutEffect(() => {
    // Guess and Next photo both replace the focused control. Keep Tab at the start of the new choices.
    if (!answer && !startingRead.current) return
    if (startingRead.current) {
      startingRead.current = false
      browser.current?.scrollIntoView({ block: 'nearest' })
    }
    promptHeading.current?.focus({ preventScroll: true })
    promptHeading.current?.scrollIntoView({ block: 'nearest' })
  }, [answer, blind])
  const shot = photos[index]
  const estimate = shot[source]
  const revealed = !blind || !!answer
  const ids = zones(layout.rows, layout.cols)
  const matches = (p: Picture) => scope === 'all' || p.sid === scope
  const subset = photos.filter(matches)
  const scored = subset.filter((p) => p.reference !== 'unknown')
  const labelsForScope = [...new Set(photos.map((p) => p.sid))]
  const count = (z: string) => subset.filter((p) => p[source].zone === z).length
  const go = (next: number) => {
    move((next + photos.length) % photos.length)
    choose('')
    if (blind) overlay(true)
  }
  const step = (by: number) => {
    for (let i = 1; i <= photos.length; i++) {
      const at = (index + i * by + photos.length) % photos.length
      if (matches(photos[at])) {
        go(at)
        break
      }
    }
  }
  const switchSet = (sid: string) => {
    select(sid)
    go(sid === 'all' ? 0 : photos.findIndex((p) => p.sid === sid))
  }
  const nextRead = () => {
    startingRead.current = true
    step(1)
  }
  const toggle = () => {
    hide(!blind)
    choose('')
    overlay(true)
    if (!blind) nextRead()
  }
  return (
    <>
      <header className="workspace-top">
        <div>
          <div className="title-line wrap">
            <h1>One photo at a time</h1>
            <span className="badge">Synthetic study</span>
          </div>
          <p>
            {photos.length} independent {photos.length === 1 ? 'read' : 'reads'} from{' '}
            {labelsForScope.length === 1 ? 'one animation' : 'two animations'}.{' '}
            <a className="text-btn" href="#/photos">
              Explore 512 retail photos <ArrowRight />
            </a>
          </p>
        </div>
        <div className="inline wrap">
          <button className="btn" onClick={create}>
            <Images />
            New photo survey
          </button>
          <button className={'btn ' + (blind ? '' : 'primary')} onClick={toggle}>
            {blind ? (
              <>
                <Eye />
                Show all estimates
              </>
            ) : (
              <>
                <EyeOff />
                Try a blind read
              </>
            )}
          </button>
        </div>
      </header>
      <div className="examples-grid">
        <section className="panel example-browser" ref={browser}>
          <MarkedFrame
            photo={shot}
            layout={layout}
            estimate={revealed ? estimate : undefined}
            show={show}
          />
          <div className="example-controls">
            <button className="icon" onClick={() => step(-1)} aria-label="Previous example">
              <ChevronLeft />
            </button>
            <strong aria-live="polite" aria-atomic="true">
              Photo {index + 1} <span>of {photos.length}</span>
            </strong>
            <button className="icon" onClick={() => step(1)} aria-label="Next example">
              <ChevronRight />
            </button>
            <button className="text-btn" onClick={() => overlay(!show)}>
              {show ? <EyeOff /> : <Eye />}
              {show ? 'Hide grid' : 'Show grid'}
            </button>
            <a
              className="text-btn"
              href={asset(shot.asset)}
              download={'sightline-photo-' + (index + 1) + '.jpg'}
            >
              <Download />
              JPEG
            </a>
          </div>
          <PhotoStrip photos={photos} index={index} go={go} matches={matches} />
        </section>
        <section className="panel example-read">
          <div className="section-top">
            <h2 ref={promptHeading} tabIndex={-1}>
              {revealed ? 'Compare estimates' : 'Where is the shopper looking?'}
            </h2>
            <ScanFace />
          </div>
          <div className="example-closeup">
            <HeadDetail head={shot.head} src={asset(shot.asset)} />
            <div aria-live="polite">
              {revealed ? (
                <>
                  <small>{labels[source]}</small>
                  <h2>{describe(layout, estimate.zone)}</h2>
                  <p>{estimate.reason}</p>
                </>
              ) : (
                <>
                  <h3>Read the photo first</h3>
                  <p>
                    Choose a zone in the marked bay, a clear look away or unknown. This guess stays on
                    this page.
                  </p>
                </>
              )}
            </div>
          </div>
          {!revealed ? (
            <>
              <div className="example-choices">
                {[...ids, 'off', 'unknown'].map((z) => (
                  <button className="btn" key={z} onClick={() => choose(z)}>
                    {describe(layout, z)}
                  </button>
                ))}
              </div>
              <button className="text-btn" onClick={() => choose('skip')}>
                Reveal without guessing <ArrowRight />
              </button>
            </>
          ) : (
            <>
              <div className="example-methods">
                {methods.map((id) => (
                  <button
                    key={id}
                    aria-pressed={source === id}
                    onClick={() => {
                      setSource(id)
                      overlay(true)
                    }}
                  >
                    <span>{labels[id]}</span>
                    <b>{describe(layout, shot[id].zone)}</b>
                  </button>
                ))}
                {answer && answer !== 'skip' && (
                  <div>
                    <span>Your call</span>
                    <b>{describe(layout, answer)}</b>
                  </div>
                )}
                <div>
                  <span>Scripted target</span>
                  <b>{shot.reference === 'unknown' ? 'Transition' : describe(layout, shot.reference)}</b>
                </div>
              </div>
              <p>
                {shot.reference === 'unknown'
                  ? 'This transition is excluded from scoring.'
                  : shot.sid === 'subtle'
                    ? 'The eyes move between four targets while the head stays almost still.'
                    : 'The shopper scans the display and checks a phone. A single photo gives no duration.'}
              </p>
              <div className="section-top wrap example-source">
                <a className="text-btn" href={'#/photos/rows?photo=' + (index + 1)}>
                  Compare two rows
                </a>
                <a
                  className="text-btn"
                  href={'#/study/' + shot.sid + '?at=' + shot.ms + '&run=' + shot.sid + '-video'}
                >
                  <Film />
                  Watch at {clock(shot.ms, 2)}
                </a>
                {blind && (
                  <button className="text-btn" onClick={nextRead}>
                    Next photo <ArrowRight />
                  </button>
                )}
              </div>
              {blind && (
                <a className="text-btn retail-bridge" href="#/photos?set=survey">
                  See how Astra did on 60 retail photos <ArrowRight />
                </a>
              )}
            </>
          )}
        </section>
      </div>
      {!blind && (
        <>
          <section className="panel example-summary">
            <div className="section-top wrap">
              <h2>What the same pictures show</h2>
              <div className="switcher" role="group" aria-label="Photo set">
                <button aria-pressed={scope === 'all'} onClick={() => switchSet('all')}>
                  All photos
                </button>
                {labelsForScope.map((id) => (
                  <button key={id} aria-pressed={scope === id} onClick={() => switchSet(id)}>
                    {id === 'demo' ? 'Head turns' : 'Steady head'}
                  </button>
                ))}
              </div>
            </div>
            <p>
              {scored.length} of {subset.length} photos have clear scripted targets. Correct answers are
              shown out of all answers. Coverage uses all clear targets.
            </p>
            <div className="example-scores">
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Method</th>
                      <th>Answered</th>
                      <th>Correct</th>
                      <th>Coverage</th>
                    </tr>
                  </thead>
                  <tbody>
                    {methods.map((id) => {
                      const answered = scored.filter((p) => p[id].zone !== 'unknown')
                      const correct = answered.filter((p) => p[id].zone === p.reference).length
                      return (
                        <tr key={id} className={source === id ? 'highlighted' : ''}>
                          <td>
                            <button className="text-btn" onClick={() => setSource(id)}>
                              {labels[id]}
                            </button>
                          </td>
                          <td>
                            {answered.length} / {scored.length}
                          </td>
                          <td>{answered.length ? correct + ' / ' + answered.length : '—'}</td>
                          <td>{percent(scored.length ? answered.length / scored.length : null)}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              <div className="example-map">
                <div className="section-top">
                  <h3>{labels[source]}</h3>
                  <small>{subset.length} photos</small>
                </div>
                <div>
                  {ids.map((z) => (
                    <span
                      key={z}
                      style={{
                        background:
                          'rgba(35,84,231,' +
                          (0.045 + (0.32 * count(z)) / Math.max(...ids.map(count), 1)) +
                          ')',
                      }}
                    >
                      {z} <b>{count(z)}</b>
                    </span>
                  ))}
                </div>
                <p>
                  Off shelf <b>{count('off')}</b> · Unknown <b>{count('unknown')}</b> · Includes
                  transitions
                </p>
              </div>
            </div>
          </section>
          <footer className="study-footer">
            <p>
              One Codex reader per marked photo. Other readers saw the videos. The inputs differ in
              resolution, time context and head marking. This small example cannot establish real-world
              accuracy.
            </p>
            <button
              className="text-btn"
              onClick={() =>
                downloadJson(
                  { ...data, filter: scope, photos: subset },
                  'sightline-photos-' + scope + '.json',
                )
              }
            >
              <Download />
              Export study
            </button>
          </footer>
        </>
      )}
    </>
  )
}
export function PhotoStudy({
  create,
  startBlind = false,
}: {
  create: () => void
  startBlind?: boolean
}) {
  const [data, set] = useState<PhotoData>()
  const [message, fail] = useState('')
  useEffect(() => {
    const c = new AbortController()
    api<PhotoData>('/api/photo-study', 'GET', undefined, c.signal)
      .then(set)
      .catch((e) => {
        if (!c.signal.aborted) fail(explain(e))
      })
    return () => c.abort()
  }, [])
  return (
    <main className="page examples">
      {message ? (
        <Notice tone="error">{message}</Notice>
      ) : data ? (
        <StudyView data={data} create={create} startBlind={startBlind} />
      ) : (
        <Spinner label="Opening photographs…" />
      )}
    </main>
  )
}
