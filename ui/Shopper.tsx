import { lazy, useState } from 'react'
import {
  ArrowRight,
  Check,
  ChevronRight,
  Download,
  Eye,
  FileImage,
  FlaskConical,
  Hand,
  Info,
  Layers3,
  ChartNoAxesCombined,
  MoveRight,
  RotateCcw,
  Scale,
  ScanEye,
  Upload,
} from 'lucide-react'
import study from '../docs/customer.json'
import { CustomerPlayer } from './CustomerPlayer'
import { OneFrame } from './PictureDifference'
import { GlanceLab, BeforeGrip, ReadingTabs } from './GlanceLab'
import { downloadJson } from './portable'
import {
  describe,
  endingInfo,
  episode,
  episodeLink,
  findReading,
  flip,
  products,
  promptFor,
  slots,
  toProduct,
  type Episode,
  type Product,
} from './customer'

const VisitExplorer = lazy(() => import('./VisitExplorer').then((m) => ({ default: m.VisitExplorer })))
const ElevationLab = lazy(() => import('./ElevationLab').then((m) => ({ default: m.ElevationLab })))
const CustomerEvidence = lazy(() =>
  import('./CustomerEvidence').then((m) => ({ default: m.CustomerEvidence })),
)
const CustomerWorkspace = lazy(() =>
  import('./CustomerWorkspace').then((m) => ({ default: m.CustomerWorkspace })),
)
const FaceDetail = lazy(() => import('./FaceDetail').then((m) => ({ default: m.FaceDetail })))
const GlanceExamples = lazy(() =>
  import('./GlanceExamples').then((m) => ({ default: m.GlanceExamples })),
)

const panels = [
  ['pair', 'Compare visits', Layers3],
  ['counts', 'Counts', ChartNoAxesCombined],
  ['readings', 'Astra readings', ScanEye],
  ['evidence', 'Evidence', FlaskConical],
  ['try', 'Try a clip', Upload],
] as const
export function Shopper({
  query,
  astra,
  detector,
}: {
  query: URLSearchParams
  astra: boolean
  detector: boolean
}) {
  const tab = panels.find(([p]) => p === query.get('view'))?.[0] ?? 'pair'
  const selected = episode(query.get('clip'))
  const part = query.get('part')
  const pose = query.get('pose')
  return (
    <main className="page sh-page">
      <header className="sh-title">
        <div>
          <h1>
            {
              {
                pair: 'What happens after a look?',
                counts: 'First looks and reaches',
                readings: part === 'elevation' ? 'Can we spot a change of gaze?' : 'What did Astra see?',
                evidence: 'Testing with real people',
                try: 'Review a shelf visit',
              }[tab]
            }
          </h1>
          <p>
            {
              {
                pair: 'Both pairs of visits give the same heatmap. Follow the hand to see what changes.',
                counts: 'A heatmap alone can’t tell you what someone reached for.',
                readings:
                  part === 'elevation'
                    ? 'Each person was asked to look at a near or a far marker on a table.'
                    : part === 'detail'
                      ? 'See what happens when a photograph loses detail around the eyes.'
                      : part === 'examples'
                        ? 'Compare a rendered shopper and a real person at a table.'
                        : 'Check the original pictures, the first answers and the animation side by side.',
                evidence: 'What can we learn from cameras, eye trackers and hand movements?',
                try:
                  astra && !query.get('clip')
                    ? 'Astra picks five moments to assess the first look, reach and item movement.'
                    : 'Check the first look, reach and item movement in one short clip.',
              }[tab]
            }
          </p>
        </div>
        <div role="group" aria-label="Shopper studies" className="sh-tabs">
          {panels.map(([p, label, Icon]) => (
            <a
              key={p}
              aria-label={label}
              href={'#/shopper' + (p === 'pair' ? '' : '?view=' + p)}
              aria-current={p === tab ? 'page' : undefined}
            >
              <Icon />
              <span className="vp-long">{label}</span>
              <span className="vp-short" aria-hidden="true">
                {
                  {
                    pair: 'Visits',
                    readings: 'Astra',
                    evidence: 'Studies',
                    try: 'Try clip',
                    counts: 'Counts',
                  }[p]
                }
              </span>
            </a>
          ))}
        </div>
      </header>
      {tab === 'pair' ? (
        <Compare key={selected.id} start={selected} />
      ) : tab === 'readings' ? (
        <>
          <ReadingTabs part={part} start={selected} />
          {part === 'late' ? (
            <BeforeGrip key={selected.id} start={selected} />
          ) : part === 'cues' ? (
            <GlanceLab key={selected.id + pose} start={selected} initial={pose} />
          ) : part === 'examples' ? (
            <GlanceExamples key={selected.id + pose} start={selected} initial={pose} />
          ) : part === 'detail' ? (
            <FaceDetail start={selected} />
          ) : part === 'elevation' ? (
            <ElevationLab start={selected} test={query.get('test')} />
          ) : (
            <Readings
              key={selected.id + query.get('reader')}
              joint={query.get('reader') === 'joint'}
              start={selected}
            />
          )}
        </>
      ) : tab === 'counts' ? (
        <VisitExplorer />
      ) : tab === 'evidence' ? (
        <CustomerEvidence study={query.get('study')} test={query.get('test')} />
      ) : (
        <CustomerWorkspace
          key={selected.id}
          start={selected}
          sample={Boolean(query.get('clip'))}
          astra={astra}
          detector={detector}
        />
      )}
    </main>
  )
}

function Can({ which }: { which: Product }) {
  return (
    <svg viewBox="0 0 24 42" aria-hidden="true" className="sh-can">
      <rect x="4" y="1" width="16" height="3" rx="1.5" fill="#abbac1" />
      <path fill={which === 'A' ? '#c02d58' : '#168559'} d="M4 4h16l2 5v27l-2 4H4l-2-4V9Z" />
      <path fill="white" opacity=".08" d="M6 5h3v34H6z" />
      <path fill="#172032" opacity=".15" d="M17 5h3v34h-3z" />
      <rect x="4" y="39" width="16" height="2" rx="1" fill="#bdc9ce" />
      <rect x="5" y="12" width="14" height="2" rx="1" fill="white" />
      {which === 'A' ? (
        <g fill="#ffdbdd">
          {[
            [9, 22],
            [15, 22],
            [12, 27],
            [12, 18],
          ].map(([x, y]) => (
            <circle key={x + '-' + y} cx={x} cy={y} r={2.8} />
          ))}
        </g>
      ) : (
        <>
          <path d="M12 21C3 16 7 33 12 29C17 33 21 16 12 21Z" fill="#f1ffe2" />
          <path d="M12 20Q12 16 16 16Q16 20 12 20Z" fill="#aaf081" />
        </>
      )}
    </svg>
  )
}

function PairedPaths({
  opening,
  cross,
  change,
}: {
  opening: Product
  cross: boolean
  change: (which: Product) => void
}) {
  const goal = (p: Product) => (cross ? flip(p) : p)
  const choices = (end: boolean) => (
    <div className="sh-end">
      <div className="sh-label">
        {end ? <Hand /> : <Eye />}
        {end ? 'Reached for' : 'First look'}
      </div>
      {slots.map((p) => {
        const which = end ? goal(p) : p
        return (
          <button
            key={p}
            onClick={() => change(which)}
            aria-pressed={which === opening}
            aria-label={(end ? 'Follow reach to ' : 'Follow look at ') + products[p]}
          >
            <Can which={p} />
            <span>
              {products[p]}
              <small>
                {p === 'A' ? 'Upper' : 'Lower'} · {p}
              </small>
            </span>
          </button>
        )
      })}
    </div>
  )
  return (
    <div className="sh-pairs">
      {choices(false)}
      <svg
        aria-hidden="true"
        className="sh-links"
        width="100%"
        height="100%"
        viewBox="0 0 100 126"
        preserveAspectRatio="none"
      >
        {[flip(opening), opening].map((active) => {
          const y = active === 'A' ? 28 : 98
          const z = cross ? 126 - y : y
          return (
            <g key={active} fill={active === opening ? '#2459dc' : '#99a8bd'}>
              {active === opening && (
                <path
                  d={'M0 ' + y + ' C46 ' + y + ' 54 ' + z + ' 95 ' + z}
                  fill="none"
                  stroke="white"
                  strokeWidth={10}
                  vectorEffect="non-scaling-stroke"
                />
              )}
              <path
                d={'M0 ' + y + ' C46 ' + y + ' 54 ' + z + ' 95 ' + z}
                fill="none"
                stroke="currentColor"
                color={active === opening ? '#2459dc' : '#adbbcd'}
                strokeWidth={active === opening ? 3 : 2}
                strokeDasharray={active === opening ? 'none' : '5 4'}
                vectorEffect="non-scaling-stroke"
              />
              <path d={'M90 ' + (z - 6) + 'L100 ' + z + 'L90 ' + (z + 6) + 'Z'} />
            </g>
          )
        })}
      </svg>
      {choices(true)}
    </div>
  )
}

function Compare({ start }: { start: Episode }) {
  const [opening, select] = useState(start.start as Product)
  const [cross, set] = useState(start.start !== start.reference[1])
  const [initial, setInitial] = useState(0)
  const arm = cross ? flip(opening) : opening
  const current = episode(opening + '-reach' + arm)
  const group = study.episodes.filter(
    (e) => e.reference[2] === 'R' && (e.start !== e.reference[1]) === cross,
  )
  const agrees = group.filter((e) => e.split[0] === e.split[1]).length
  const [eye, hand] = describe(current.split)
  return (
    <>
      <div className="sh-grid">
        <CustomerPlayer key={current.id} clip={current} initial={initial} />
        <section className="sh-sheet sh-pair-card">
          <div className="sh-line">
            <span className="sh-kicker">Astra · Recorded answers</span>
            <a href={episodeLink(current)} className="text-btn">
              Inspect <ArrowRight size={15} />
            </a>
          </div>
          <h2>Did the reach follow the look?</h2>
          <p>
            Switch pairs to see which looks and reaches go together. Select a can to follow one visit.
          </p>
          <div className="sh-choices sh-switch" role="group" aria-label="Compare visit pairs">
            {['Pair 1 · Same row', 'Pair 2 · Crossed'].map((v, i) => (
              <button
                key={v}
                aria-pressed={cross === !!i}
                onClick={() => {
                  if (cross !== !!i) {
                    setInitial(3)
                    set(!!i)
                  }
                }}
              >
                {v}
              </button>
            ))}
          </div>
          <PairedPaths
            opening={opening}
            cross={cross}
            change={(which) => {
              setInitial(0)
              select(which)
            }}
          />
          <div className="sh-verdict" aria-live="polite">
            <div>
              <strong>
                {agrees}
                <span> / 2</span>
              </strong>
              <p>reached for the row they looked at first.</p>
            </div>
            <div className="sh-specific">
              <b>{eye}</b>
              <MoveRight />
              <b>{hand}</b>
              <i />
              <RotateCcw />
              Put back
            </div>
          </div>
          <OneFrame opening={opening} target={arm} />
        </section>
      </div>
      <div className="sh-bottom">
        <a className="sh-sheet sh-real-store" href="#/shopper?view=evidence&study=shelf">
          <span className="sh-stamp">
            <Scale />
          </span>
          <span>
            <b>See a real shelf</b>
            <small>Compare Astra with a shelf scale.</small>
          </span>
          <ChevronRight />
        </a>
        <a className="sh-sheet" href={episodeLink(episode(opening + '-grip' + arm))}>
          <span className="sh-stamp">
            <Hand />
          </span>
          <span>
            <b>Did the can leave the shelf?</b>
            <small>Compare a grip, a near miss and a return.</small>
          </span>
          <ChevronRight />
        </a>
        <a className="sh-sheet" href={episodeLink(current) + '&part=late'}>
          <span className="sh-stamp">
            <Eye />
          </span>
          <span>
            <b>Where did she look next?</b>
            <small>Check a second reading just before grip.</small>
          </span>
          <ChevronRight />
        </a>
        <a className="sh-sheet" href="#/shopper?view=evidence&study=workcell">
          <span className="sh-stamp">
            <FlaskConical />
          </span>
          <span>
            <b>Watch a real hand and gaze</b>
            <small>Follow a part across the table and back.</small>
          </span>
          <ChevronRight />
        </a>
      </div>
      <div className="sh-disclosure">
        <Info />
        <p>
          One animated shopper, two openings and two shared reaches. The guides come from the scene.
          GPT-6.3 Astra saw an unmarked first picture separately from the four hand pictures. The
          estimates describe visible actions. Intent and purchase remain unknown.
        </p>
      </div>
      <a className="text-btn" href="#/photos/sample">
        <FileImage /> Explore the eight-photo heatmap <ArrowRight />
      </a>
    </>
  )
}

function Signals({ code, title }: { code: string; title: string }) {
  return (
    <div className="sh-signal">
      <span>{title}</span>
      {describe(code).map((v, i) => (
        <b key={i}>{v}</b>
      ))}
    </div>
  )
}
function Reply({ id, name }: { id: string; name: string }) {
  const r = findReading(id)
  return (
    <details className="sh-reply">
      <summary>
        <span>{name}</span>
        <span className="mono">{r.raw}</span>
        {r.audited ? <Check size={16} /> : <Info size={16} />}
      </summary>
      <p>
        {r.audited ? 'Verified order.' : 'Extra view. The whole reading counts as unresolved.'} Pictures
        viewed {r.viewed.join(' → ')}.
      </p>
      <p className="mono">{r.code}</p>
      <p>{promptFor(r.n)}</p>
    </details>
  )
}
function Readings({ start, joint }: { start: Episode; joint: boolean }) {
  const [clip, select] = useState(start)
  const [mode, choose] = useState<'split' | 'joint'>(joint ? 'joint' : 'split')
  const record = findReading(clip.id)
  const trial = study.summary[mode]
  const split = mode === 'split'
  const controls = ['reach', 'grip', 'approach', 'idle']
  const branch = controls.find((t) => clip.ending.startsWith(t))!
  const target = clip.ending === 'idle' ? 'B' : clip.reference[1]
  function swap(start: string, row: string, ending: string) {
    const scenario = episode(start + '-' + ending + (ending === 'idle' ? '' : row))
    select(scenario)
  }
  return (
    <>
      <div className="sh-grid sh-check-grid">
        <CustomerPlayer key={clip.id} clip={clip} plain initial={branch === 'reach' ? 0 : 3} />
        <section className="sh-sheet sh-reader">
          <div className="sh-line">
            <span className="sh-kicker">Scripted conditions</span>
            <span className="mono">
              {clip.start} · {clip.reference[1]}
            </span>
          </div>
          <div className="sh-picker">
            <div>
              <span>First look</span>
              <div className="sh-choices">
                {slots.map((k) => (
                  <button
                    key={k}
                    aria-pressed={clip.start === k}
                    onClick={() => swap(k, target, branch)}
                  >
                    {products[k]}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <span>Hand target</span>
              <div className="sh-choices">
                {slots.map((k) => (
                  <button
                    key={k}
                    disabled={branch === 'idle'}
                    aria-pressed={clip.reference[1] === k}
                    onClick={() => swap(clip.start, k, branch)}
                  >
                    {products[k]}
                  </button>
                ))}
              </div>
            </div>
          </div>
          <div className="sh-choices sh-actions">
            {controls.map((action, i) => (
              <button
                key={action}
                aria-pressed={branch === action}
                onClick={() => swap(clip.start, target, action)}
              >
                {['Out and back', 'Grip only', 'Stops short', 'Hand still'][i]}
              </button>
            ))}
          </div>
          <div className="sh-line">
            <b>GPT-6.3 Astra</b>
            <div className="sh-choices">
              <button aria-pressed={split} onClick={() => choose('split')}>
                Separate
              </button>
              <button aria-pressed={!split} onClick={() => choose('joint')}>
                Together
              </button>
            </div>
          </div>
          <div className="sh-predictions" aria-live="polite">
            <div className="sh-signal">
              <span />
              <span>Look</span>
              <span>Reach</span>
              <span>Item</span>
            </div>
            <Signals code={clip.reference} title="Script" />
            <Signals code={clip[mode]} title="Astra" />
          </div>
          {split ? (
            <p>Two readers. Only the first sees the opening. Only the second sees the hand sequence.</p>
          ) : record.audited ? (
            <p>
              One reader saw all five pictures in order. It was asked to use picture 1 alone for the
              look.
            </p>
          ) : (
            <p className="se-warn">
              The reader saw the last picture twice. Its first answer was {record.raw}. The reading
              counts as unresolved under the viewing rule.
            </p>
          )}
          <div>
            {split ? (
              <>
                <Reply name="Opening reply" id={clip.start} />
                <Reply name="Hand reply" id={clip.ending} />
              </>
            ) : (
              <Reply name="Combined reply" id={clip.id} />
            )}
          </div>
          <a className="text-btn" href={episodeLink(clip, 'try')}>
            Review this clip yourself <ArrowRight />
          </a>
        </section>
      </div>
      <section className="sh-sheet sh-assess">
        <div className="sh-line">
          <div>
            <div className="sh-kicker">23 separate model sessions · Shared pictures</div>
            <h2>
              {split ? 'Reading the look and hand separately' : 'Reading all five pictures together'}
            </h2>
          </div>
          <button className="btn small-btn" onClick={() => downloadJson(study, 'Sightline-visits.json')}>
            <Download /> Readings JSON
          </button>
        </div>
        <div className="sh-results">
          <div>
            <b>{trial.pulls} / 4</b>
            <span>Complete returns</span>
          </div>
          <div>
            <b>{trial.crossed} / 2</b>
            <span>Crossed returns</span>
          </div>
          <div>
            <b>{trial.falsePulls} / 10</b>
            <span>False lifts</span>
          </div>
          <div>
            <b>{trial.unresolved} / 14</b>
            <span>Unresolved</span>
          </div>
        </div>
        <p>
          {split
            ? 'Both opening looks and seven endings were correct. Those nine decisions combine into 14 clips. The five unique no-lift endings include two seated grips and two hands stopping short.'
            : 'The combined reader gave the right first answer on all 14 combinations. Three sessions viewed picture 5 again. Their scores are withheld, leaving just one valid full return. This difference does not show a model advantage.'}{' '}
          Each complete return requires the right first row, hand target and item state.
        </p>
        <div className="sh-matrix" aria-label="Select any of the 14 scripted visits">
          {slots.map((k) => (
            <div key={k}>
              <b>{products[k]} first</b>
              {study.episodes
                .filter((e) => e.start === k)
                .map((e) => (
                  <button
                    key={e.id}
                    aria-pressed={e.id === clip.id}
                    aria-label={
                      products[k] +
                      ' first, ' +
                      endingInfo(e) +
                      (e.ending === 'idle' ? '' : ' ' + toProduct(e.reference[1]))
                    }
                    onClick={() => {
                      select(e)
                      document.querySelector('.sh-check-grid')?.scrollIntoView({ block: 'start' })
                    }}
                  >
                    <span>{e.ending === 'idle' ? 'No reach' : toProduct(e.reference[1])}</span>
                    <small>{endingInfo(e)}</small>
                    {e[mode] === e.reference ? <Check size={14} /> : <Info size={14} />}
                  </button>
                ))}
            </div>
          ))}
        </div>
        <details className="sh-detail">
          <summary>What these readings establish</summary>
          <p>
            We fixed the pictures and prompts before testing. The two openings share a neutral pose at
            1.5 s, so either can feed the identical ending. Even the pair of pictures at each instant has
            the same contents across the two comparisons. The film shows how the pictures connect.
          </p>
          <p>
            At 2.29 s, the projected hand box covers about 66% of the Berry can box or 55% of Apple’s.
            The fingers still sit 5 cm away. A full grip at 2.83 s leaves the can seated. In a pull the
            whole can clears the opening from frames 88 through 115. The labelled look is a direction
            scripted into the eyes, with a projected guide drawn only for review.
          </p>
          <p>
            One marked cooler, one animation, no automatic timing. A hand reaching away from the opening
            look is allowed. A visible return requires evidence that the item came out and went back. A
            missing lift in these pictures cannot rule out motion between them.
          </p>
        </details>
      </section>
    </>
  )
}
