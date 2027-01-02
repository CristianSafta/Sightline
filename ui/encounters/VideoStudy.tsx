import { useState } from 'react'
import { ArrowUpRight, Film as FilmIcon, Images, Video } from 'lucide-react'
import comparison from '../../docs/encounter-video.json'
import { exampleAsset, sampleRoute, type Film } from './data'

export function Replays({ film }: { film: Film }) {
  return (
    <div className="sl-replays">
      <a href={sampleRoute(film, 'video')} aria-label={'Video report for film ' + film}>
        <Video /> Video <ArrowUpRight />
      </a>
      <a href={sampleRoute(film, 'stills')} aria-label={'Stills report for film ' + film}>
        <Images /> Stills <ArrowUpRight />
      </a>
    </div>
  )
}

const { video, stills } = comparison.totals
const n = Object.keys(comparison.films).length
const rows = [
  ['Correct product outcomes', video.product_outcomes + ' / ' + n, stills.product_outcomes + ' / ' + n],
  ['Requests per clip', video.requests / n, stills.requests / n],
  [
    'Average time per clip',
    Math.round(video.elapsed_ms / n / 1000) + ' s',
    Math.round(stills.elapsed_ms / n / 1000) + ' s',
  ],
  ['Estimated cost for all four', '$' + video.cost_usd.toFixed(2), '$' + stills.cost_usd.toFixed(2)],
]
const repeats = [
  {
    film: 'C',
    name: 'Lift and return',
    pose: 'repeat-c-grasp.webp',
    end: 'repeat-c-end.webp',
    alt: 'The red can has moved out of its opening.',
  },
  {
    film: 'D',
    name: 'Grip in place',
    pose: 'repeat-d-grasp.webp',
    end: 'repeat-d-end.webp',
    alt: 'The hand grips the seated red can.',
  },
] as const
function Timing() {
  return (
    <details className="sl-timing">
      <summary>How precise were the timestamps?</summary>
      <div>
        <section>
          <h3>16 scripted actions in A and B</h3>
          <p>
            We checked when each reach, touch, pickup, inspection, return or final hold was reported.
            Each label could match once. The other two films used separate tests for short reaches and
            the last action.
          </p>
          <table className="sl-outcomes">
            <thead>
              <tr>
                <th scope="col">Action timing</th>
                <th scope="col">Video</th>
                <th scope="col">Stills</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Inside the interval</th>
                <td>
                  {video.matched} / {video.labeled}
                </td>
                <td>
                  {stills.matched} / {stills.labeled}
                </td>
              </tr>
              <tr>
                <th scope="row">Missed intervals</th>
                <td>{video.labeled - video.matched}</td>
                <td>{stills.labeled - stills.matched}</td>
              </tr>
              <tr>
                <th scope="row">Unmatched reports</th>
                <td>{video.unmatched}</td>
                <td>{stills.unmatched}</td>
              </tr>
              <tr>
                <th scope="row">Allowing ±0.2 s</th>
                <td>
                  {video.tolerant} / {video.labeled}
                </td>
                <td>
                  {stills.tolerant} / {stills.labeled}
                </td>
              </tr>
            </tbody>
          </table>
        </section>
        <section>
          <h3>A correct action with a late timestamp</h3>
          <p>
            In film A, the red can is back by 6.88 s. The video report cites 7.50 s, when the hand has
            withdrawn. That confirms the outcome but misses the scripted interval.
          </p>
          <figure
            className="sl-time-example"
            aria-label="The return ran from 5.83 to 6.88 seconds. Astra cited 7.50 seconds."
          >
            <span>Return to shelf</span>
            <div aria-hidden>
              <i />
              <b />
            </div>
            <figcaption>
              <span>5.83 s</span>
              <span>6.88 s</span>
              <strong>7.50 s</strong>
            </figcaption>
          </figure>
          <p>
            In film D, video cited contact one frame before the scripted grip. Both methods caught both
            short reaches in C and D. These two motions were reused.
          </p>
        </section>
      </div>
    </details>
  )
}

export function VideoStudy() {
  const [end, setEnd] = useState(false)
  return (
    <article className="sl-card sl-trial sl-trial-field sl-video-study">
      <div className="sl-kicker">
        <FilmIcon />
        Astra API · Four 3D films · One shopper
      </div>
      <h2>What changed when Astra could replay the video?</h2>
      <div className="sl-video-study-grid">
        <section>
          <p>
            Both methods got the main actions right. We checked Astra’s product and release descriptions
            by hand against each script. Full video cost less and took longer. With stills, Astra chose
            key pictures from previews.
          </p>
          <table className="sl-outcomes">
            <thead>
              <tr>
                <th scope="col">Same clips</th>
                <th scope="col">Video</th>
                <th scope="col">Stills</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([name, a, b]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td>{a}</td>
                  <td>{b}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sl-limit">
            Estimates cover the eight completed runs before credits. Four earlier video tests failed
            during integration. Their charges are unknown.
          </p>
        </section>
        <section>
          <div className="sl-line sl-pair-title">
            <h3>Same ending, different actions</h3>
            <div className="sl-modes" role="group" aria-label="Compare the third reach">
              <button aria-pressed={!end} onClick={() => setEnd(false)}>
                15.25 s
              </button>
              <button aria-pressed={end} onClick={() => setEnd(true)}>
                End · 17.92 s
              </button>
            </div>
          </div>
          <p>
            After two short reaches, the shopper grips the red can. Only in C does it leave the shelf.
            Open either saved report below.
          </p>
          <div className="sl-film-pair">
            {repeats.map(({ film, name, pose, end: finalFrame, alt }) => (
              <figure key={film}>
                <img
                  loading="lazy"
                  src={exampleAsset(end ? finalFrame : pose)}
                  alt={end ? 'The shopper’s hand is down and both cans are on the shelf.' : alt}
                  width={704}
                  height={396}
                />
                <figcaption>
                  <strong>
                    {film} · {name}
                  </strong>
                  <Replays film={film} />
                </figcaption>
              </figure>
            ))}
          </div>
        </section>
      </div>
      <Timing />
      <p className="sl-limit">
        These two pairs share a camera and reuse movements. The workflows also differ in resolution and
        prompts. This test cannot establish which one works better in stores.
      </p>
    </article>
  )
}
