import { useEffect, useRef, useState, type MouseEvent } from 'react'
import { ArrowLeft, ArrowRight, Clock3, Download, Maximize2, Scan, TimerReset } from 'lucide-react'
import type { ActionRoute } from './Actions'
import {
  angleCases,
  angleView,
  angleQuery,
  pairFor,
  percentArea,
  counts,
  replay,
  rules,
  runs,
  type AngleView,
  type Example,
} from './angles'
import { checked } from './verifiedMedia'
import { Spinner } from './kit'
import { downloadJson } from './portable'
import './angles.css'

function Photograph({ src, heading }: { src: ReturnType<typeof pairFor>[number]; heading: string }) {
  const [url, setUrl] = useState('')
  const [fail, failed] = useState(false)
  const { file, sha256 } = src
  useEffect(() => {
    const controller = new AbortController()
    let preview = ''
    checked({ file, sha256 }, controller.signal)
      .then((blob) => {
        if (!controller.signal.aborted) {
          preview = URL.createObjectURL(blob)
          setUrl(preview)
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) failed(true)
      })
    return () => {
      controller.abort()
      if (preview) URL.revokeObjectURL(preview)
    }
  }, [file, sha256])
  return (
    <figure>
      <div className="angle-frame">
        {fail ? (
          <span role="alert">Photo check failed. Use the complete build.</span>
        ) : url ? (
          <svg
            role="img"
            aria-label={src.alt + ' at ' + src.seconds.toFixed(1) + ' seconds'}
            viewBox={src.viewBox}
          >
            <image width={src.width} height={src.height} href={url} onError={() => failed(true)} />
          </svg>
        ) : (
          <Spinner label="Checking photo" />
        )}
      </div>
      <figcaption>
        <b>{heading}</b>
        <span>{src.seconds.toFixed(1)} s</span>
      </figcaption>
    </figure>
  )
}

const explanations: Record<string, string> = {
  new: 'Additional lead',
  duplicate: 'Both saw it',
  waiting: 'Waiting helped',
  unresolved: 'The views differ',
}

function Comparison({ view, move }: { view: AngleView; move: (next: Partial<AngleView>) => void }) {
  const { item, camera, earlier, full } = view
  const pictures = pairFor(view)
  const gallery = useRef<HTMLDivElement>(null)
  const changeTime = (event: MouseEvent<HTMLButtonElement>) => {
    move({ earlier: !earlier })
    // On small touch screens keep the comparison visible when the timestamp changes.
    if (event.detail > 0 && gallery.current && gallery.current.getBoundingClientRect().top < -80)
      gallery.current.scrollIntoView({ block: 'start' })
  }
  return (
    <section className="angle-main">
      <div className="panel angle-gallery" ref={gallery}>
        <header className="act-row">
          <div role="group" aria-label="Camera angle" className="act-segments">
            {([1, 2] as const).map((c) => (
              <button key={c} aria-pressed={c === camera} onClick={() => move({ camera: c })}>
                Camera {c}
              </button>
            ))}
          </div>
          <button className="btn small" aria-pressed={full} onClick={() => move({ full: !full })}>
            {full ? <Scan /> : <Maximize2 />}
            {full ? 'Zoom to detail' : 'Full shelf crop'}
          </button>
        </header>
        <div className="angle-images">
          {pictures.map((src, i) => (
            <Photograph
              key={src.file}
              src={src}
              heading={i ? 'After wait' : earlier ? 'Earlier' : 'Start'}
            />
          ))}
        </div>
        <div className="angle-tip">
          <p>
            {earlier && item.key === 'edge' ? 'The dark shape is absent in both pictures.' : item.hint}
          </p>
          <span>
            Run {item.run} · Row {item.row} of 3
          </span>
        </div>
      </div>
      <div className="panel angle-review">
        <div className="act-row">
          <span className="angle-kicker">
            {item.outcome.check ? 'Requested' : 'Skipped'} · {item.t} s
          </span>
          <span className="angle-label">{explanations[item.status]}</span>
        </div>
        <div role="status">
          <h2>{item.ask}</h2>
          <p>{earlier ? item.earlier : item.first}</p>
        </div>
        <div className="angle-compare">
          <div className="act-row">
            <span>Camera 2 · changed area</span>
            <b>{percentArea(earlier ? item.alternative : item.original)}</b>
          </div>
          <div className="angle-rail">
            <span style={{ width: percentArea(earlier ? item.alternative : item.original) }} />
          </div>
          <p>Share of the row with a lasting pixel change. Lighting and sleeves can count too.</p>
        </div>
        {item.earlier ? (
          <button
            className={'btn ' + (earlier ? '' : 'primary')}
            aria-pressed={earlier}
            onClick={changeTime}
          >
            <TimerReset />
            {earlier ? 'Restore original start' : 'Start 0.5 seconds earlier'}
          </button>
        ) : (
          <p className="angle-missing">
            The earlier frame includes a hand and is omitted from this gallery.
          </p>
        )}
        <Readings item={item} />
      </div>
    </section>
  )
}

function Readings({ item }: { item: Example }) {
  return (
    <div className="angle-verdicts">
      <h3>Original reads · Astra</h3>
      <dl>
        {['Camera 1', 'Camera 2', 'Together'].map((name, i) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{item.readings[i]}</dd>
          </div>
        ))}
      </dl>
      <p>
        <Clock3 />
        {item.earlier
          ? 'The earlier start changes the comparison. The recorded answers stay fixed.'
          : 'The recorded answers use more than the two pictures shown here.'}
      </p>
    </div>
  )
}

function Findings() {
  return (
    <section className="panel angle-findings">
      <header className="act-row">
        <h2>Which camera checks paid off?</h2>
        <button
          className="btn small"
          onClick={() => downloadJson(replay, 'sightline-camera-comparison.json')}
        >
          <Download />
          All {counts.opportunities} windows
        </button>
      </header>
      <div className="angle-report">
        <div>
          <h3>Same {counts.reviewed} check times</h3>
          <p>
            Each method could ask for one row. Three methods found the same two leads. One looks like a
            sleeve. The shared trigger missed a third lead.
          </p>
          <p>
            Count a lead when camera 2 and a separate paired read both see a settled change and camera 1
            still cannot establish it after waiting. All readers used GPT-6.3 Astra in Codex.
          </p>
        </div>
        <table>
          <caption>Additional leads per requested row</caption>
          <thead>
            <tr>
              <th scope="col">Row choice</th>
              {runs.map((_, i) => (
                <th key={i} scope="col">
                  Run {i + 1}
                </th>
              ))}
              <th scope="col">Total</th>
            </tr>
          </thead>
          <tbody>
            {rules.map(([rule, name]) => (
              <tr key={rule}>
                <th scope="row">{name}</th>
                {runs.map((r, i) => (
                  <td key={i}>
                    {r.methods[rule].new}/{r.methods[rule].checks}
                  </td>
                ))}
                <td>
                  {runs.reduce((v, r) => v + r.methods[rule].new, 0)}/{counts.reviewed}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary>Evidence, timing and credits</summary>
        <p>
          Two lab recordings, 56 consecutive five-second intervals and three shelf rows. The cameras
          faced the same shelf from different angles. Their coverage differs. Camera 2 had about three
          times as many selected pixels. Camera 1 also contributed {counts.otherSide} leads that camera 2
          missed after waiting.
        </p>
        <p>
          The gallery shows selected views from five cases. Each individual read used three samples
          around each of the start, decision and wait times. The paired read saw five instants. “After
          wait” means the difference became clear in the last set only. “Steady” means no clear lasting
          change was seen. The readers share a model and can repeat a mistake.
        </p>
        <p>
          For camera 2 we count the same pixels changing by more than 32 levels in any channel at the
          decision and one second later, across timing offsets of −8, 0 and +8 frames. We later repeated
          that measurement from half a second earlier. No one re-graded those pictures. The recordings
          have no verified row labels.
        </p>
        <p>
          Stills from{' '}
          <a href={replay.media.source} target="_blank" rel="noreferrer">
            Multi-sensor Dataset of Multiple Sequential Human-to-Human Object Handovers in Shelving and
            Un-shelving Tasks
          </a>
          , Alap Kshirsagar, Raphael Fortuna, Zhiming Xie and Guy Hoffman, Zenodo 2023.{' '}
          <a href={replay.media.license} target="_blank" rel="noreferrer">
            CC BY 4.0
          </a>
          . Shelf masks, lossless WebP, detail views and analysis by Sightline. No endorsement implied.
        </p>
      </details>
    </section>
  )
}

export function AngleStudy({ query, replaceView }: ActionRoute) {
  const view = angleView(query)
  function move(changes: Partial<AngleView>) {
    replaceView(angleQuery({ ...view, ...changes }))
  }
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href="#/actions?study=inspection">
          <ArrowLeft />
          Review a visit
        </a>
        <span>Lab shelving · Recorded evidence</span>
        <a className="text-btn" href="#/actions?study=products">
          Compare products <ArrowRight />
        </a>
      </div>
      <header className="panel angle-tools">
        <h2>Does a second camera help?</h2>
        <div role="group" aria-label="Camera example">
          {angleCases.map((item) => (
            <button
              key={item.key}
              aria-pressed={item === view.item}
              onClick={() => {
                if (item !== view.item) move({ item, camera: 2, earlier: false, full: false })
              }}
            >
              {item.title}
            </button>
          ))}
        </div>
      </header>
      <Comparison view={view} move={move} />
      <Findings />
    </>
  )
}
