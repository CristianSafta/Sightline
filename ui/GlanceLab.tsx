import { useState } from 'react'
import {
  ArrowRight,
  Download,
  Eye,
  ScanEye,
  Video,
  ZoomIn,
  GalleryHorizontal,
  Grid2X2,
  ArrowDownUp,
  RotateCcw,
  Clock3,
} from 'lucide-react'
import study from '../docs/glance.json'
import repeat from '../docs/glance-repeat.json'
import local from '../docs/glance-local.json'
import { GlanceImage } from './GlanceImage'
import {
  episode,
  episodeLink,
  findPictures,
  flip,
  slots,
  products,
  type Product,
  type Episode,
} from './customer'
import { downloadJson } from './portable'
import './glanceLab.css'

const basePath = '#/shopper?view=readings'
const modes = [
  ['sequence', 'Visit sequence', 'Visits', Video],
  ['late', 'Before grip', 'Before grip', Clock3],
  ['cues', 'Eyes or hand?', 'Cue test', ScanEye],
  ['examples', 'With examples', 'Examples', GalleryHorizontal],
  ['detail', 'Face detail', 'Detail', Grid2X2],
  ['elevation', 'Gaze change', 'Gaze', ArrowDownUp],
] as const
const cameras = ['aisle', 'side'] as const
const heads = ['up', 'mid', 'down'] as const
const hands = ['N', 'A', 'B'] as const
const messages: Record<string, string> = { A: 'Berry', B: 'Apple', U: 'Unclear', X: 'Elsewhere' }
type Camera = (typeof cameras)[number]
type Head = (typeof heads)[number]
type Arm = (typeof hands)[number]
type Id = keyof typeof study.geometry
type Frame = keyof typeof study.frames
type Rig = { camera: Camera; head: Head; arm: Arm; eyes: Product }
const idFor = ({ camera, head, arm, eyes }: Rig) => [camera, head, arm, eyes].join('-') as Id
const factors = [
  ['eyes', 'Eyes', 'Eye target'],
  ['arm', 'Hand', 'Reach'],
  ['head', 'Head', 'Head tilt'],
] as const
type Factor = (typeof factors)[number][0]
const ends = { eyes: ['A', 'B'], arm: ['A', 'B'], head: ['up', 'down'] } as const
const actions = { eyes: 'Eyes', arm: 'Hand', head: 'Head' }
const rows = { A: 'Upper', B: 'Lower', up: 'Up', down: 'Down', N: 'At rest', mid: 'Level' }
const letter = (v: string) => (v === 'A' || v === 'B' ? v + ' · ' + messages[v] : messages[v])

export function ReadingTabs({ part, start }: { part: string | null; start: Episode }) {
  return (
    <nav aria-label="Reading experiments" className="gc-tabs">
      {modes.map(([id, name, short, Icon]) => (
        <a
          key={id}
          href={basePath + '&clip=' + start.id + (id === 'sequence' ? '' : '&part=' + id)}
          aria-label={name}
          aria-current={(modes.find(([k]) => k === part)?.[0] ?? 'sequence') === id ? 'page' : undefined}
        >
          <Icon size={16} />
          <span className="vp-long">{name}</span>
          <span className="vp-short">{short}</span>
        </a>
      ))}
    </nav>
  )
}

export function BeforeGrip({ start }: { start: Episode }) {
  const initial = start.ending.startsWith('reach') ? start.id : 'A-reachB'
  const [pick, choose] = useState(initial)
  const cases = study.summary.films
  const now = cases.find((x) => x.id === pick)!
  const film = episode(now.id)
  const photo = findPictures(film)[0]
  const later = study.frames[('film-' + film.ending.at(-1)) as Frame]
  const first = cases.filter((x) => x.first === x.hand && slots.some((k) => k === x.hand)).length
  const second = cases.filter((x) => x.late === x.hand && slots.some((k) => k === x.hand)).length
  return (
    <div className="gc-study">
      <div className="sh-line">
        <div>
          <div className="sh-kicker">Four returns · Two unique pictures at each time</div>
          <h2>Does the answer change as the hand gets close?</h2>
        </div>
        <label className="gc-switch">
          Visit
          <select value={now.id} onChange={(e) => choose(e.target.value)}>
            {cases.map((x) => (
              <option key={x.id} value={x.id}>
                {products[x.id[0] as Product]} first · Reach for {products[x.id.at(-1) as Product]}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="gc-time">
        {(
          [
            ['Opening look', '0.50 s', photo, now.first],
            ['Quarter-second before grip', '2.54 s', later, now.late],
          ] as const
        ).map(([label, at, src, answer]) => (
          <div key={src.file} className="sh-sheet">
            <GlanceImage src={src} label={label + ' in the selected visit'} />
            <div className="sh-line">
              <div>
                <div className="sh-kicker">{at}</div>
                <h3>{label}</h3>
              </div>
              <div className="gc-answer">
                <span>Astra</span>
                <b>{letter(answer)}</b>
              </div>
            </div>
          </div>
        ))}
      </div>
      <div className="sh-sheet gc-explain">
        <div>
          <div className="sh-kicker">Same question · Isolated pictures</div>
          <h3>
            Row matched the hand on {first} of 4 early views and {second} of 4 later views
          </h3>
          <p>
            Each pair of visits shares the same ending. The two late pictures already show a hand around
            the can. A gap of about 3 mm still separates the closest finger from the can. Head, hand and
            eyes all point to the same row here.
          </p>
          <a className="text-btn" href={episodeLink(film)}>
            Check the hand sequence <ArrowRight />
          </a>
        </div>
        <div>
          <div className="sh-kicker">Reading a cue twice</div>
          <h3>A hand can give the answer away</h3>
          <p>
            The later picture may tell us what the hand is doing. To check what the model saw, keep the
            hand still and move only the eyes.
          </p>
          <a className="text-btn" href={episodeLink(film) + '&part=cues'}>
            Try the eye test <ArrowRight />
          </a>
        </div>
      </div>
      <div className="sh-line">
        <a href="#/shopper?view=evidence&study=before" className="text-btn">
          <Clock3 /> Why a quarter-second? <ArrowRight />
        </a>
        <button className="btn small-btn" onClick={() => downloadJson(study, 'Sightline-glance.json')}>
          <Download />
          Study data
        </button>
      </div>
      <details className="sh-detail">
        <summary>Timing, replies and prompt</summary>
        <p>
          Astra received one unmarked picture per session. We reused the opening replies from the
          original reading and sampled the full pulls at frame 61, six frames before the first closed
          grip at 24 fps. These are two snapshots at known times. Neither establishes a stable look.
        </p>
        <p>{study.prompt}</p>
        {slots.map((k) => {
          const r = study.readings.find((x) => x.id === 'film-' + k)!
          return (
            <p key={k}>
              Reach to {products[k]} · First reply {r.raw || 'missing'} ·{' '}
              {r.audited ? 'Viewing verified' : 'Unresolved presentation'}
            </p>
          )
        })}
      </details>
    </div>
  )
}

function selections(rig: Rig, factor: Factor): [Rig, Rig] {
  const [a, b] = ends[factor]
  return [
    { ...rig, [factor]: a },
    { ...rig, [factor]: b },
  ]
}

function Photos({ pose, guide }: { pose: Rig; guide: boolean }) {
  const id = idFor(pose)
  const src = study.frames[id]
  const base = src.base ? study.frames[src.base as Frame] : undefined
  const shape = study.geometry[id]
  const box = study.changes[id.slice(0, -2) as keyof typeof study.changes].box
  const line = guide ? { from: shape.eyes[0], to: shape.point } : undefined
  return (
    <GlanceImage
      key={id}
      src={src}
      base={base}
      label="A shopper in front of two drinks, A above B"
      zoom={box}
      guide={line}
    />
  )
}

const exercises: Rig[] = [
  { camera: 'side', head: 'mid', arm: 'B', eyes: 'A' },
  { camera: 'aisle', head: 'up', arm: 'A', eyes: 'A' },
  { camera: 'side', head: 'down', arm: 'N', eyes: 'B' },
  { camera: 'aisle', head: 'mid', arm: 'A', eyes: 'B' },
  { camera: 'side', head: 'up', arm: 'B', eyes: 'B' },
  { camera: 'aisle', head: 'down', arm: 'N', eyes: 'A' },
]
const totals = [
  ['Astra', study.summary],
  ['Astra repeat', repeat.summary],
  ['Local · two boxes', local.summary.box],
  ['Local · point', local.summary.point],
] as const

function Results({ factor }: { factor: Factor }) {
  const [table, display] = useState<'pairs' | 'hand' | 'camera'>('pairs')
  const compare = repeat.comparison
  const pair = study.summary.pairs[factor]
  const title = {
    eyes: 'Both eye targets right',
    arm: 'Answer follows the hand',
    head: 'Answer follows the head',
  }[factor]
  const definition = {
    eyes: 'Both correct means A when the eyes turn to Berry and B when they turn to Apple. Any rule that ignores the eyes and always picks one row gets half of the pictures right and zero complete pairs.',
    arm: 'Both follow means answering A with the hand at Berry and B with the hand at Apple. The eyes stay on the same target. Following the hand both ways guarantees an error.',
    head: 'Both follow means answering A for the higher head pose and B for the lower pose. The eyes stay on the same can. The angle of the eyes in the head must change as the head moves.',
  }[factor]
  return (
    <section className="sh-sheet gc-results">
      <div className="sh-line">
        <div>
          <div className="sh-kicker">36 pictures · One synthetic shopper</div>
          <h2>
            {table === 'pairs'
              ? title
              : table === 'hand'
                ? 'Correct rows by hand position'
                : 'Correct rows by camera'}
          </h2>
        </div>
        <div className="sh-choices">
          {(['pairs', 'hand', 'camera'] as const).map((v, i) => (
            <button key={v} onClick={() => display(v)} aria-pressed={table === v}>
              {[actions[factor] + ' pairs', 'Hand', 'Camera'][i]}
            </button>
          ))}
        </div>
      </div>
      {table === 'pairs' && <p>{definition}</p>}
      <div className="gc-split">
        <div className="gc-tables">
          <table>
            <thead>
              <tr>
                <th scope="col">Reader</th>
                {(table === 'pairs'
                  ? [factor === 'eyes' ? 'Both right' : 'Both follow', 'Reverse', 'Same', 'Missing']
                  : table === 'hand'
                    ? ['Aligned', 'Opposed', 'At rest']
                    : ['Aisle', 'Side', 'All']
                ).map((k) => (
                  <th key={k} scope="col">
                    {k}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {totals.map(([name, s]) => {
                const p = s.pairs[factor]
                return (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    {table === 'pairs'
                      ? [p.tracks, p.reverse, p.same, p.incomplete].map((v, i) => <td key={i}>{v}</td>)
                      : (table === 'hand'
                          ? [s.arms.aligned, s.arms.opposed, s.arms.rest]
                          : [s.camera.aisle, s.camera.side, s.total]
                        ).map((m, i) => (
                          <td key={i}>
                            {m.correct}/{m.n}
                          </td>
                        ))}
                  </tr>
                )
              })}
            </tbody>
          </table>
          <p>
            {table === 'pairs'
              ? 'Each row covers ' +
                pair.n +
                ' pairs. Same means two identical row answers. Missing includes any pair without two row answers.'
              : table === 'hand'
                ? 'Aligned and opposed refer to the hand and scripted eye target. Each column has 12 pictures.'
                : 'Both cameras see the same poses. The aisle view shows one eye. The side view shows two.'}
          </p>
        </div>
        <div className="gc-repeat">
          <div className="sh-kicker">Same pictures · New sessions</div>
          <h3>
            {compare.both[factor]} of {pair.n} pairs{' '}
            {factor === 'eyes' ? 'right on both passes' : 'followed on both passes'}
          </h3>
          <p>
            Astra switched between A and B on {compare.opposite} of 36 unchanged pictures. When the eyes
            moved, the answer switched rows in {compare.eye_opposite} of 36 comparisons across both
            passes.
          </p>
        </div>
      </div>
      <details className="sh-detail">
        <summary>What the local comparison measures</summary>
        <p>
          Gaze-LLE received the original pixels and a head box. The two-box rule also gets the exact
          rectangles around the cans and chooses the stronger heatmap maximum inside either. A tie is
          unclear. The point rule checks whether the strongest point in the whole image lands on a can
          and passes the original thresholds. A point outside both counts as elsewhere.
        </p>
        <p>
          The methods have different inputs and tasks. Across the 18 eye pairs, the average absolute
          change in the difference between the two box scores was {local.summary.change.eyes.toFixed(3)}.
          Across the 12 hand pairs it was {local.summary.change.arm.toFixed(3)}. These scores are
          uncalibrated.
        </p>
      </details>
      <details className="sh-detail">
        <summary>Prompt and limits</summary>
        <p>{study.prompt}</p>
        <p>
          Each GPT-6.3 Astra session received one full-resolution picture, with no guides or magnifier.
          Incorrect presentations and malformed replies count as unclear. The repeat uses the identical
          pictures. A different answer can occur by chance. The same character, shelf, two targets and
          limited poses appear throughout. These counts cannot estimate performance in a store.
        </p>
      </details>
      <div className="sh-line">
        <a className="text-btn" href="#/shopper?view=evidence&study=gaze">
          Compare with measured gaze <ArrowRight />
        </a>
        <button
          className="btn small-btn"
          onClick={() => downloadJson({ study, repeat, local }, 'Sightline-cue-test.json')}
        >
          <Download />
          All readings
        </button>
      </div>
    </section>
  )
}

function selectedPose(value: string | null): Rig | undefined {
  if (!value || !Object.hasOwn(study.geometry, value)) return
  const [camera, head, arm, eyes] = value.split('-') as [Camera, Head, Arm, Product]
  return { camera, head, arm, eyes }
}

export function GlanceLab({ start, initial }: { start: Episode; initial: string | null }) {
  const preset = selectedPose(initial)
  const [index, next] = useState(preset ? -1 : 0)
  const anchor = index === -1 ? preset! : exercises[index]
  const [rig, set] = useState(anchor)
  const [factor, change] = useState<Factor>('eyes')
  const [response, guess] = useState<string | null>(preset ? 'skip' : null)
  const revealed = response !== null
  const [zoom, enlarge] = useState(false)
  const [guide, draw] = useState(false)
  const pose = idFor(rig)
  const options = selections(rig, factor)
  const id = idFor(anchor)
  const otherPose = idFor({ ...rig, eyes: flip(rig.eyes) })
  const differences = study.changes[pose.slice(0, -2) as keyof typeof study.changes]
  const again = () => {
    const n = (index + 1) % exercises.length
    next(n)
    guess(null)
    change('eyes')
    set(exercises[n])
    enlarge(false)
    draw(false)
    document.querySelector('.gc-lab')?.scrollIntoView({ block: 'start' })
  }
  return (
    <div className="gc-study gc-lab">
      <div className="gc-play">
        <div className={'sh-sheet gc-scene' + (zoom ? '' : ' gc-hide')}>
          <div className="sh-line">
            <span className="sh-kicker">Rendered test · {rig.camera} view</span>
            <div className="gc-switches">
              <button className="text-btn" aria-pressed={zoom} onClick={() => enlarge(!zoom)}>
                <ZoomIn size={16} />
                Magnify
              </button>
              {revealed && (
                <button className="text-btn" aria-pressed={guide} onClick={() => draw(!guide)}>
                  <Eye size={16} />
                  Eye guide
                </button>
              )}
            </div>
          </div>
          <Photos pose={rig} guide={guide && revealed} />
          {revealed ? (
            <div className="gc-control">
              <div
                className="sh-choices"
                role="group"
                aria-label={'Switch ' + actions[factor].toLowerCase()}
              >
                {options.map((option) => (
                  <button
                    key={idFor(option)}
                    aria-pressed={pose === idFor(option)}
                    onClick={() => set(option)}
                  >
                    {actions[factor]} · {factor === 'head' ? rows[option.head] : letter(option[factor])}
                  </button>
                ))}
              </div>
              <p>
                {factor === 'eyes'
                  ? differences.eye +
                    ' eye pixels changed by at least 12 in one colour channel. The hand and head stay still.'
                  : factor === 'arm'
                    ? 'The face stays fixed as the hand moves between cans.'
                    : 'The head tilts while the eyes stay aimed at the same can.'}
                {guide ? ' The guide uses the scripted eye ray.' : ''}
              </p>
            </div>
          ) : (
            <p className="gc-caption">
              Each reader saw one 1280 × 720 picture. Use the magnifier for a closer look.
            </p>
          )}
        </div>
        {revealed ? (
          <section className="sh-sheet gc-panel">
            <div className="sh-line">
              <span className="sh-kicker">Change one cue</span>
              <button className="text-btn" onClick={again}>
                <RotateCcw size={14} />
                Try another
              </button>
            </div>
            <div className="sh-choices">
              {factors.map(([k, name]) => (
                <button
                  key={k}
                  aria-pressed={k === factor}
                  onClick={() => {
                    change(k)
                    if (k === 'arm' && rig.arm === 'N') set({ ...rig, arm: 'A' })
                    if (k === 'head' && rig.head === 'mid') set({ ...rig, head: 'up' })
                  }}
                >
                  {name}
                </button>
              ))}
            </div>
            <div className="gc-picks">
              <label>
                Camera
                <select
                  value={rig.camera}
                  onChange={(e) => set({ ...rig, camera: e.target.value as Camera })}
                >
                  {cameras.map((k) => (
                    <option key={k} value={k}>
                      {k === 'side' ? 'Side' : 'Aisle'}
                    </option>
                  ))}
                </select>
              </label>
              {factor !== 'head' && (
                <label>
                  Head
                  <select
                    value={rig.head}
                    onChange={(e) => set({ ...rig, head: e.target.value as Head })}
                  >
                    {heads.map((k) => (
                      <option key={k} value={k}>
                        {rows[k]}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {factor !== 'arm' && (
                <label>
                  Hand
                  <select value={rig.arm} onChange={(e) => set({ ...rig, arm: e.target.value as Arm })}>
                    {hands.map((k) => (
                      <option value={k} key={k}>
                        {k === 'N' ? 'At rest' : messages[k]}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {factor !== 'eyes' && (
                <label>
                  Eyes
                  <select
                    value={rig.eyes}
                    onChange={(e) => set({ ...rig, eyes: e.target.value as Product })}
                  >
                    {slots.map((k) => (
                      <option key={k} value={k}>
                        {messages[k]}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
            <div className="gc-tables" aria-live="polite">
              <table aria-label="Answers on the two pictures">
                <thead>
                  <tr>
                    <th scope="col">Reader</th>
                    {options.map((o) => (
                      <th scope="col" key={idFor(o)} data-picked={pose === idFor(o)}>
                        {rows[o[factor]]}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {['Eye target', 'Astra', 'Astra repeat', 'Local · two boxes', 'Local · point'].map(
                    (name, i) => (
                      <tr key={name}>
                        <th scope="row">{name}</th>
                        {options.map((o) => {
                          const k = idFor(o)
                          const estimate = [
                            o.eyes,
                            study.answers[k],
                            repeat.answers[k],
                            local.box[k],
                            local.point[k],
                          ][i]
                          return (
                            <td data-picked={pose === k} key={k}>
                              {messages[estimate]}
                            </td>
                          )
                        })}
                      </tr>
                    ),
                  )}
                </tbody>
              </table>
              <p className="gc-caption">
                {pose === id && response !== 'skip' ? (
                  <strong>
                    {'Your answer was ' +
                      messages[response] +
                      '. The eyes point to ' +
                      messages[anchor.eyes] +
                      '. '}
                  </strong>
                ) : (
                  ''
                )}
                {factor === 'eyes' && study.answers[pose] === study.answers[otherPose]
                  ? 'Astra gave the same answer when the eyes moved.'
                  : 'The shaded column is the picture on screen.'}
              </p>
            </div>
            <details className="sh-detail">
              <summary>Original replies for this picture</summary>
              {[study, repeat].map((data, i) => {
                const r = data.readings.find((x) => x.id === pose)!
                return (
                  <p key={i}>
                    {i === 0 ? 'First' : 'Repeat'} · {r.raw || 'No reply'} ·{' '}
                    {r.audited ? 'Viewing verified' : 'Unresolved presentation'}
                  </p>
                )
              })}
            </details>
            <a
              className="text-btn"
              href={
                episodeLink(start) +
                '&part=examples' +
                (rig.head !== 'mid' && rig.arm !== 'N' ? '&pose=' + pose : '')
              }
            >
              Do two examples help? <ArrowRight size={15} />
            </a>
          </section>
        ) : (
          <section className="sh-sheet gc-question">
            <span className="sh-stamp">
              <ScanEye />
            </span>
            <div>
              <div className="sh-kicker">
                Picture {index + 1} of {exercises.length}
              </div>
              <h2>Where is she looking?</h2>
            </div>
            <p>Choose the opening that best fits the picture. Your answer stays on this screen.</p>
            <div className="gc-guesses">
              {['A', 'B', 'X', 'U'].map((k) => (
                <button key={k} onClick={() => guess(k)}>
                  {letter(k)}
                </button>
              ))}
            </div>
            <button className="text-btn" onClick={() => guess('skip')}>
              Go straight to the results <ArrowRight />
            </button>
          </section>
        )}
      </div>
      {revealed && <Results factor={factor} />}
    </div>
  )
}
