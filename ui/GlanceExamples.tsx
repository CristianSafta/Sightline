import { useState } from 'react'
import { ArrowRight, Download, MoveHorizontal } from 'lucide-react'
import full from '../docs/glance.json'
import close from '../docs/glance-close.json'
import aligned from '../docs/glance-alignment.json'
import scale from '../docs/glance-pixels.json'
import photos from '../docs/referent.json'
import { type Episode, type Product, episodeLink, products, slots, toProduct } from './customer'
import { GlanceImage } from './GlanceImage'
import { PhotoPairs } from './PhotoPairs'
import { downloadJson } from './portable'
import './glanceExamples.css'

type Picture = keyof typeof full.frames
type Now = keyof typeof close.answers.examples
type View = keyof typeof close.centres
const titles = ['Original', 'Close-up', 'With examples'] as const
const renders = [close.summary.original, close.summary.zoom, close.summary.examples]
const table = [photos.summary.photo, photos.summary.close, photos.summary.examples]

function Detail({ pose, title }: { pose: Picture; title: string }) {
  const src = full.frames[pose]
  const base = src.base ? full.frames[src.base as Picture] : undefined
  const view = pose.split('-')[0] as View
  const [cx, cy] = close.centres[view]
  return (
    <figure>
      <figcaption>{title}</figcaption>
      <GlanceImage
        key={pose}
        src={src}
        base={base}
        region={[cx - 48, cy - 32, 96, 64]}
        label={title + ' · detail from the ' + view + ' camera'}
      />
    </figure>
  )
}

type SceneProps = { start: Episode; initial: string | null }
function Strip({ start, initial }: SceneProps) {
  const chosen = initial && Object.hasOwn(close.answers.examples, initial) ? initial : 'side-down-A-B'
  const [v, h, a, e] = chosen.split('-')
  const [view, camera] = useState<View>(v as View)
  const [head, tilt] = useState(h)
  const [hand, reach] = useState<Product>(a as Product)
  const [eyes, look] = useState<Product>(e as Product)
  const pose = [view, head, hand, eyes].join('-') as Now
  const first = (view === 'aisle') === (head === 'up') ? 'A' : 'B'
  const other = first === 'A' ? 'B' : 'A'
  const answers = [full.answers[pose], close.answers.zoom[pose], close.answers.examples[pose]]
  return (
    <section className="sh-sheet ca-strip">
      <div className="sh-line">
        <div>
          <div className="sh-kicker">Rendered shelf · 96 × 64 crops</div>
          <h2>Can you match the eyes?</h2>
        </div>
        <a className="text-btn" href={episodeLink(start) + '&part=cues&pose=' + pose}>
          Full scene <ArrowRight size={15} />
        </a>
      </div>
      <div className="ca-eyes">
        <Detail pose={`${view}-mid-N-${first}`} title={first + ' · ' + products[first]} />
        <Detail pose={pose} title="Now" />
        <Detail pose={`${view}-mid-N-${other}`} title={other + ' · ' + products[other]} />
      </div>
      <div className="ca-switch">
        <div className="sh-choices" role="group" aria-label="Set eye target">
          {slots.map((k) => (
            <button key={k} onClick={() => look(k)} aria-pressed={eyes === k}>
              {k === 'A' ? 'Upper' : 'Lower'} · {products[k]}
            </button>
          ))}
        </div>
        <span>
          <MoveHorizontal size={16} /> Change only the eyes
        </span>
      </div>
      <div className="ca-replies" aria-live="polite">
        {titles.map((title, i) => (
          <div key={title}>
            <span>{title}</span>
            <b data-match={answers[i] === eyes}>{toProduct(answers[i])}</b>
          </div>
        ))}
      </div>
      <p className="gc-caption">
        These are Astra’s answers. The close-up adds a 4× crop to the full view. The two examples show
        the same person with her hand at rest.
      </p>
      <div className="gc-picks">
        <label>
          Camera
          <select value={view} onChange={(e) => camera(e.target.value as View)}>
            <option value="side">Side</option>
            <option value="aisle">Aisle</option>
          </select>
        </label>
        <label>
          Head
          <select value={head} onChange={(e) => tilt(e.target.value)}>
            <option value="up">Up</option>
            <option value="down">Down</option>
          </select>
        </label>
        <label>
          Hand
          <select value={hand} onChange={(e) => reach(e.target.value as Product)}>
            {slots.map((k) => (
              <option key={k} value={k}>
                {products[k]}
              </option>
            ))}
          </select>
        </label>
      </div>
    </section>
  )
}

function Bar({
  n,
  correct,
  unclear,
  title,
}: {
  n: number
  correct: number
  unclear: number
  title: string
}) {
  return (
    <div className="ca-row">
      <span>{title}</span>
      <div className="ca-track" aria-hidden="true">
        <i style={{ width: (100 * correct) / n + '%' }} />
        {unclear > 0 && <i style={{ width: (100 * unclear) / n + '%' }} />}
      </div>
      <b>
        {correct}/{n}
      </b>
      <span className="ca-alt">{unclear} unclear</span>
    </div>
  )
}

function Outcomes() {
  const [pairs, set] = useState(true)
  const change = photos.examples_vs_close
  return (
    <section className="sh-sheet ca-outcomes">
      <div className="sh-line">
        <div>
          <div className="sh-kicker">GPT-6.3 Astra · First answers</div>
          <h2>{pairs ? 'Both targets right' : 'Correct pictures'}</h2>
        </div>
        <div className="sh-choices">
          {['Pairs', 'Pictures'].map((label, i) => (
            <button key={label} aria-pressed={pairs === (i === 0)} onClick={() => set(i === 0)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="gc-caption">
        {pairs
          ? 'Two pictures, same head instruction, different eye targets. Both answers must match their targets.'
          : 'Each picture counts once. An unclear answer stays in the total.'}
      </p>
      <div className="ca-read" aria-live="polite">
        <h3>
          Rendered shelf <span>One character</span>
        </h3>
        {renders.map((r, i) => (
          <Bar
            key={i}
            title={titles[i]}
            n={pairs ? r.n / 2 : r.n}
            correct={pairs ? r.pairs : r.correct}
            unclear={r.n - r.answered}
          />
        ))}
        <h3>
          Tabletop photos <span>One actor</span>
        </h3>
        {table.map((r, i) => (
          <Bar
            key={i}
            title={titles[i]}
            n={pairs ? r.eyes.n : r.n}
            correct={pairs ? r.eyes.tracks : r.correct}
            unclear={pairs ? r.eyes.incomplete : r.n - r.answered}
          />
        ))}
      </div>
      <div className="ca-key">
        <span>Correct</span>
        <span>Unclear</span>
        <span>Missed</span>
      </div>
      <p className="gc-caption">
        Examples resolved {change.gained} unclear photo pairs and lost {change.lost}. All three were
        front views of closely spaced objects. A passing shopper rarely supplies labelled examples.
      </p>
    </section>
  )
}
function LocalCheck() {
  const face = aligned.summary.face
  return (
    <section className="sh-sheet gc-results">
      <div>
        <div className="sh-kicker">Rendered shelf · Local comparison</div>
        <h2>How much eye detail survived?</h2>
      </div>
      <div className="gc-split">
        <div className="gc-tables">
          <table aria-label="Both eye targets right with two templates">
            <thead>
              <tr>
                <th scope="col">Alignment area</th>
                {['Original', 'JPEG', '2 × 2', '4 × 4', '8 × 8'].map((v) => (
                  <th scope="col" key={v}>
                    {v}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Face and shelf</th>
                {(['source', 'jpeg85', 'block2', 'block4', 'block8'] as const).map((v) => (
                  <td key={v}>{close.methods[v].aligned.pairs}/8</td>
                ))}
              </tr>
              <tr>
                <th scope="row">Face only</th>
                {(['source', 'jpeg85', 'block2', 'block4', 'block8'] as const).map((v) => (
                  <td key={v}>{face[v].pairs}/8</td>
                ))}
              </tr>
            </tbody>
          </table>
          <p>
            These are local pixel comparisons. Astra received only original RGB. Each cell counts pairs
            with both answers right after the same transformation of the references and test pictures.
          </p>
        </div>
        <div className="gc-repeat">
          <h3>A few pixels can change the answer</h3>
          <p>
            The median count of changed pixels was {scale.summary.aisle['1'].median_high_bins} from the
            aisle and {scale.summary.side['1'].median_high_bins} from the side. We counted a change of at
            least 12 in any 8-bit colour channel.
          </p>
        </div>
      </div>
      <details className="sh-detail">
        <summary>How we aligned the pictures, and what changed</summary>
        <p>
          We shifted the picture to line up with two examples and picked the closer match around the
          eyes. Shelf texture dominated our first attempt. The alignment stayed at zero in all 16
          original pictures. We tried again using a patch on the face, after seeing the first results.
        </p>
        <p>
          JPEG uses quality 85. Each block size averages neighbouring pixels before matching. These are
          simple stress tests. They do not reproduce Astra’s visual processing. All 16 queries use one
          character at two head angles, two hand positions and two cameras.
        </p>
      </details>
      <div className="sh-line">
        <a className="text-btn" href="#/shopper?view=evidence&study=gaze">
          Compare head and eye measurements <ArrowRight size={15} />
        </a>
        <button
          className="btn small-btn"
          onClick={() => downloadJson({ full, close, aligned, scale }, 'Sightline-examples.json')}
        >
          <Download /> Rendered data
        </button>
      </div>
    </section>
  )
}
export function GlanceExamples({ start, initial }: SceneProps) {
  return (
    <div className="gc-study ca-study">
      <div className="ca-compare">
        <Strip start={start} initial={initial} />
        <Outcomes />
      </div>
      <PhotoPairs />
      <LocalCheck />
    </div>
  )
}
