import { exampleAsset } from './data'
import { useRef, useState } from 'react'
import { MountedVideo } from '../MountedVideo'
import revision from '../../docs/shopbench-reach.json'
import {
  adaptive,
  stills,
  dense,
  names,
  methods,
  type Mode,
  count,
  money,
  pct,
  Compare,
} from './ShopBenchMetrics'

export function ReachRevision() {
  const [mode, setMode] = useState<Mode>(adaptive)
  const [shared, setShared] = useState(false)
  const result = shared ? revision.shared[mode] : revision.methods[mode]
  const before = result.original
  const after = result.corrected
  const control = revision.control.unchanged_head
  const videos = useRef<(HTMLVideoElement | null)[]>([])
  const [status, setStatus] = useState({ original: 'loading', revised: 'loading' })
  const canCompare = status.original === 'ready' && status.revised === 'ready'
  const sample = revision.visits.find((r) => r.id === 'd6c901f84def')!
  const marks = sample.peaks[0]
  const position = (frame: number) => {
    for (const movie of videos.current) {
      if (!movie) continue
      movie.pause()
      movie.currentTime = (frame + 0.5) / 12
    }
  }
  const replay = () => {
    position(0)
    for (const movie of videos.current) if (movie) void movie.play().catch(() => {})
  }
  const [every, setEvery] = useState(true)
  const [scope, setScope] = useState<'attempt_window' | 'approach' | 'development'>('attempt_window')
  const local = (model: keyof typeof revision.local_comparisons) =>
    scope === 'attempt_window'
      ? revision.local[model].attempt_window
      : revision.local_comparisons[model][scope]
  const page = local(every ? 'page-dense' : 'page')
  const gazelle = local(every ? 'gazelle-dense' : 'gazelle')
  const picked = revision.frames
  return (
    <div className="sl-reach-revision">
      <p>
        The old animation curled the fingers around empty space. We revised all 60 interrupted reaches in
        42 development visits. The median wrist bend at the closest approach dropped from{' '}
        {revision.wrist_degrees.original.toFixed(0)}° to {revision.wrist_degrees.corrected.toFixed(0)}°.
        The camera, product, timing, gaze targets and scoring stayed fixed.
      </p>
      <div className="sl-video-study-grid sl-case-review">
        {(['original', 'revised'] as const).map((k, i) => (
          <section key={k}>
            <MountedVideo
              aria-label={i ? 'Revised reach' : 'Original reach'}
              ref={(v) => {
                videos.current[i] = v
              }}
              src={exampleAsset('shopbench-stop-' + k + '.mp4')}
              muted
              playsInline
              controls
              preload="auto"
              onLoadedMetadata={(e) => {
                e.currentTarget.currentTime = (marks.peak + 0.5) / 12
              }}
              onSeeked={() => {
                if (status[k] === 'loading') setStatus((state) => ({ ...state, [k]: 'ready' }))
              }}
              onError={() => setStatus((state) => ({ ...state, [k]: 'failed' }))}
            />
            {status[k] === 'failed' && <p role="alert">This reach video is unavailable.</p>}
            <small>
              {i
                ? 'Revised · Astra reported that the hand stopped short'
                : 'Original · Astra reported a touch at 2.33 s'}
            </small>
          </section>
        ))}
      </div>
      <div className="sl-modes" role="group" aria-label="Compare reach videos">
        <button disabled={!canCompare} onClick={replay}>
          Replay both
        </button>
        <button disabled={!canCompare} onClick={() => position(28)}>
          Original claim · 2.33 s
        </button>
        <button disabled={!canCompare} onClick={() => position(marks.peak)}>
          Closest approach · {(marks.peak / 12).toFixed(2)} s
        </button>
      </div>
      <div className="sl-video-study-grid">
        <section>
          <h3>Astra · Same visits before and after</h3>
          <div className="sl-modes" role="group" aria-label="Revised reach cohort">
            <button aria-pressed={!shared} onClick={() => setShared(false)}>
              All reruns per workflow
            </button>
            <button aria-pressed={shared} onClick={() => setShared(true)}>
              {revision.shared[adaptive].clips} shared visits
            </button>
          </div>
          <div className="sl-modes" role="group" aria-label="Revised reach workflow">
            {methods.map((k) => (
              <button key={k} aria-pressed={mode === k} onClick={() => setMode(k)}>
                {names[k]}
              </button>
            ))}
          </div>
          <p className="sl-limit">
            {names[mode]} · {result.clips} visits · {money(result.cost)} estimated for the rerun
          </p>
          <Compare
            title="Astra results"
            columns={['Original', 'Revised']}
            rows={[
              [
                'Stops with a frame',
                count(before.sampled_attempts, before.attempts),
                count(after.sampled_attempts, after.attempts),
              ],
              [
                'Timed attempts',
                count(before.timed_attempts, before.attempts),
                count(after.timed_attempts, after.attempts),
              ],
              [
                'Timed with correct drink',
                count(before.matched, before.attempts),
                count(after.matched, after.attempts),
              ],
              ['Attempts reported', before.reported, after.reported],
              [
                'Grips reported²',
                count(before.grips_found, before.true_touches),
                count(after.grips_found, after.true_touches),
              ],
              [
                'False contact¹',
                count(before.early_contacts, result.clips),
                count(after.early_contacts, result.clips),
              ],
              [
                'Ordered outcomes',
                count(before.outcome, result.clips),
                count(after.outcome, result.clips),
              ],
              ['Full sequence', count(before.path, result.clips), count(after.path, result.clips)],
              ['Timed action F1', pct(before.timed_f1), pct(after.timed_f1)],
              [
                'Gaze hits',
                count(before.gaze_hits, before.gaze_n),
                count(after.gaze_hits, after.gaze_n),
              ],
              [
                'Strict pairs',
                count(before.strict_pairs, before.pairs),
                count(after.strict_pairs, after.pairs),
              ],
            ]}
          />
          <p className="sl-limit">
            Timed attempts count stops in the correct window. The official score also requires the
            correct drink. ¹ False contact counts visits with a touch or lift reported before the first
            approach that ends in a grip, including any such claim on an entirely contact-free visit. ² A
            touch on the right drink from the start of the approach through the end of the grip.
          </p>
          {shared && (
            <p>
              Each pair starts with two interrupted reaches. One visit ends with a grip on the shelf, the
              other with a lift and return. Adaptive video passed all six pairs. Every frame passed five
              and stills passed four.
            </p>
          )}
          {!shared && mode === adaptive && (
            <p>
              The green bottle accounts for the one corrected sequence. The other 39 misses in the full
              study involve extra inspections. Astra could count bringing an item closer. The script
              requires a separate turn.
            </p>
          )}
          {!shared && mode === dense && (
            <p>
              Astra timed both stops in one clip but left the drink unnamed both times. It then
              identified the green can when the shopper lifted it and put it back.
            </p>
          )}
          {!shared && mode === stills && (
            <p>
              Stills recovered the stop at the green bottle. In another visit Astra found both stops but
              missed a real grip on the orange can. The shopper left the can on the shelf, so the outcome
              still matched.
            </p>
          )}
        </section>
        <section>
          <h3>Local gaze before and after the revision</h3>
          <div className="sl-modes" role="group" aria-label="Revised reach gaze samples">
            <button aria-pressed={every} onClick={() => setEvery(true)}>
              12 fps
            </button>
            <button aria-pressed={!every} onClick={() => setEvery(false)}>
              12 per visit
            </button>
          </div>
          <div className="sl-modes" role="group" aria-label="Local gaze interval">
            <button aria-pressed={scope === 'attempt_window'} onClick={() => setScope('attempt_window')}>
              Stop window
            </button>
            <button aria-pressed={scope === 'approach'} onClick={() => setScope('approach')}>
              Approach
            </button>
            <button aria-pressed={scope === 'development'} onClick={() => setScope('development')}>
              All 144 visits
            </button>
          </div>
          <p className="sl-limit">
            {scope === 'attempt_window'
              ? 'The action window starts halfway through the approach and includes the stop.'
              : scope === 'approach'
                ? 'Phase 1 measures the incoming motion from the start of the reach up to the stop.'
                : 'The full development set combines 42 reruns with 102 unchanged visits.'}
          </p>
          <Compare
            title="Local gaze"
            columns={['Original', 'Revised']}
            rows={[
              [
                'PaGE hits',
                count(page.original_hits, page.eligible),
                count(page.corrected_hits, page.eligible),
              ],
              [
                'Gaze-LLE hits',
                count(gazelle.original_hits, gazelle.eligible),
                count(gazelle.corrected_hits, gazelle.eligible),
              ],
              ['Gaze-LLE false offscreen', gazelle.original_false_away, gazelle.corrected_false_away],
            ]}
          />
          <p>
            We also varied only the reaching arm. On {control.gazelle.n} uncompressed frame pairs with
            identical head pixels and the same head box, Gaze-LLE hits fell from{' '}
            {control.gazelle.original_hit} to {control.gazelle.arm_only_hit}. PaGE fell from{' '}
            {control.page.original_hit} to {control.page.arm_only_hit}.
          </p>
          <Compare
            title="Attempt coverage"
            columns={['Original', 'Revised']}
            rows={[
              [
                'Key views · 5',
                count(picked.key.attempt.original, 60),
                count(picked.key.attempt.corrected, 60),
              ],
              [
                'Motion · 5',
                count(picked.motion.attempt.original, 60),
                count(picked.motion.attempt.corrected, 60),
              ],
              [
                'Even · 5',
                count(picked.even5.attempt.original, 60),
                count(picked.even5.attempt.corrected, 60),
              ],
              [
                'Even · 12',
                count(picked.even12.attempt.original, 60),
                count(picked.even12.attempt.corrected, 60),
              ],
              [
                'Tracking gaps',
                count(revision.track.original.attempts.gap, 60),
                count(revision.track.corrected.attempts.gap, 60),
              ],
            ]}
          />
          <p className="sl-limit">
            Coverage counts attempts visible in at least one selected picture. A tracking gap means the
            seeded tracker lost a position at least once during an attempt. The local models estimate
            gaze only.
          </p>
        </section>
      </div>
    </div>
  )
}
