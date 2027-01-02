import { useState } from 'react'
import { ArrowRight, Clapperboard, ScanEye } from 'lucide-react'
import study from '../../docs/encounter-video.json'
import gazeStudy from '../../docs/encounter-page.json'
import { exampleAsset, sampleRoute } from './data'
import { Replays } from './VideoStudy'

const conditions = [
  {
    film: 'A',
    name: 'A · Green can lifted',
    src: 'scene-carry.webp',
    counts: study.films.A.video.counts,
    alt: 'Green can in hand, with a gap on the lower shelf',
  },
  {
    film: 'B',
    name: 'B · Green can released',
    src: 'scene-release.webp',
    counts: study.films.B.video.counts,
    alt: 'Hand away from the two cans, both on the shelf',
  },
] as const

export function PairStudy() {
  const [end, setEnd] = useState(true)
  return (
    <article className="sl-card sl-trial sl-trial-field">
      <div className="sl-kicker">
        <Clapperboard />
        Astra API · Two 12-second endings
      </div>
      <div className="sl-line sl-pair-title">
        <h2>Can Astra tell a grip from a pickup?</h2>
        <div role="group" aria-label="Compare the endings" className="sl-modes">
          <button aria-pressed={!end} onClick={() => setEnd(false)}>
            Grip · 9.50 s
          </button>
          <button aria-pressed={end} onClick={() => setEnd(true)}>
            End · 11.92 s
          </button>
        </div>
      </div>
      <p>
        The original animations match for 9.625 seconds. The shopper puts back a red can and grips a
        green one. Both methods identified what happened next, including the empty hand pulling away in
        B.
      </p>
      <div className="sl-pair-images">
        {conditions.map(({ film, name, src, alt, counts }) => (
          <figure key={name}>
            <img
              loading="lazy"
              src={exampleAsset(end ? src : 'scene-grip.webp')}
              alt={end ? alt : 'A hand around the green can, still on the shelf'}
              width={704}
              height={396}
            />
            <figcaption>
              <div className="sl-line">
                <strong>{name}</strong>
                <Replays film={film} />
              </div>
              <small>
                {counts.lift} {counts.lift === 1 ? 'pickup' : 'pickups'} · {counts.return} put-back ·{' '}
                {'held' in counts ? counts.held : 0} held at end
              </small>
            </figcaption>
          </figure>
        ))}
      </div>
      <p className="sl-limit">
        Movement was easier to verify than flavor. The stills report for A called the red can “grape”
        while the script says “Berry.” A product in hand at the end gives no proof of purchase.
      </p>
    </article>
  )
}

export function GazeStudy() {
  const [film, choose] = useState<'A' | 'B'>('A')
  const { methods, reference_targets, common } = gazeStudy.films[film].scores
  const data = [
    ['Astra · Video', methods.video],
    ['Astra · Stills', methods.stills],
    ['Gaze-LLE', methods.local],
    ['PaGE', methods.page],
  ] as const
  return (
    <article className="sl-card sl-trial">
      <div className="sl-kicker">
        <ScanEye />
        Gaze · Scripted targets
      </div>
      <h2>How close were the gaze points?</h2>
      <div role="group" aria-label="Film for gaze comparison" className="sl-modes">
        <button aria-pressed={film === 'A'} onClick={() => choose('A')}>
          A · Lift
        </button>
        <button aria-pressed={film === 'B'} onClick={() => choose('B')}>
          B · Release
        </button>
      </div>
      <p>
        Film {film} has {reference_targets} known targets in 12 samples. Each target follows the can as
        it moves. Mapped counts how often each method placed a point for a known target.
      </p>
      <table className="sl-outcomes" aria-label={`Gaze estimates on film ${film}`}>
        <thead>
          <tr>
            <th scope="col">Method</th>
            <th scope="col">Mapped</th>
            <th scope="col">Mean error</th>
          </tr>
        </thead>
        <tbody>
          {data.map(([method, v]) => (
            <tr key={method}>
              <th scope="row">{method}</th>
              <td>
                {v.mapped}/{reference_targets}
              </td>
              <td>{v.same_frame_mean_px == null ? '—' : Math.round(v.same_frame_mean_px) + ' px'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sl-limit">
        Mean error uses only the {common} frames all four methods mapped at the exact scripted time (1280
        × 720). Smaller is closer. The films share one shopper and the same opening.
      </p>
      <a href={sampleRoute(film, 'stills', 1)} className="text-btn">
        Check a point against the script <ArrowRight />
      </a>
    </article>
  )
}
