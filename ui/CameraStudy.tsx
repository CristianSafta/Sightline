import { useEffect, useState, type RefObject } from 'react'
import { ArrowRight, Download, GitBranch } from 'lucide-react'
import { api, explain } from './api'
import { Notice, Spinner } from './kit'
import { downloadJson } from './portable'
import { ScoreBars } from './SurveyReport'
import { cameraPanel, cameras, type CameraArchive, type CameraPanel } from './fieldCounts'
import { fallbackPanel } from './fieldFallback'
import pairedCounts from '../docs/camera-joint.json'
import './cameraStudy.css'

const names = ['Astra · Codex', 'Gaze-LLE · local', 'Local then Astra']
const rows = ['Upper', 'Lower', 'Outside']
const fmt = (v: number) => (v < 0 ? '−' : '+') + Math.abs(v * 100).toFixed(1)

function CameraTables({ arms }: Pick<CameraPanel, 'arms'>) {
  return (
    <div className="field-tables">
      {arms.map((arm, i) => (
        <table key={i}>
          <caption>
            {names[i]} · {arm.n} photos
          </caption>
          <thead>
            <tr>
              {['Target', ...rows, 'Held', 'Skip'].map((heading) => (
                <th key={heading} scope="col">
                  {heading}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {arm.matrix.map((row, r) => (
              <tr key={r}>
                <th scope="row">{rows[r]}</th>
                {row.map((value, c) => (
                  <td className={r === c ? 'field-match' : ''} key={c}>
                    {value}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </div>
  )
}

function GapReplay({
  result,
  local,
}: {
  result: ReturnType<typeof fallbackPanel>
  local: CameraPanel['arms'][number]
}) {
  const { panel, consulted, recovered, additionalErrors, stillUnknown } = result
  const { lower } = panel
  return (
    <div className="field-fallback" aria-live="polite">
      <div className="section-top wrap">
        <h3>What if Astra only saw the gaps?</h3>
        <span className="badge">Exploratory replay</span>
      </div>
      <p>
        Keep every local answer. On the{' '}
        <b>
          {consulted} of {panel.n - panel.skipped}
        </b>{' '}
        eligible photos where Gaze-LLE withheld, use the saved Astra reading.
      </p>
      <div className="field-impact">
        <span>
          <b>+{recovered}</b> correct
        </span>
        <span>
          <b>+{additionalErrors}</b> wrong
        </span>
        <span>
          <b>{stillUnknown}</b> still unknown
        </span>
      </div>
      <p>
        All {local.wrong} original errors remain. Of {lower.assigned} lower-row calls,{' '}
        <b>{lower.matched} matched</b> the {lower.intended} intended targets.
        {lower.assigned === lower.intended && (
          <> The totals agree even though {lower.intended - lower.matched} targets were missed.</>
        )}
      </p>
      <p>
        We tried this rule after seeing the results. Astra had already read every eligible photo. In the
        separate 512-photo study a similar rule added 73 correct answers and 43 mistakes. Neither replay
        measures API cost or latency.
      </p>
      <button
        className="text-btn"
        onClick={() => downloadJson(pairedCounts, 'sightline-camera-pairs.json')}
      >
        <Download /> Both cameras · Paired counts JSON
      </button>
    </div>
  )
}

function Evidence({
  archive,
  views,
  photo,
}: {
  archive: CameraArchive
  views: (CameraPanel & { replay: ReturnType<typeof fallbackPanel> })[]
  photo: number
}) {
  const [view, select] = useState(0)
  const [showReplay, toggleReplay] = useState(false)
  const { n, arms, overlap } = views[view]
  const replay = showReplay ? views[view].replay : null
  const displayed = replay ? [...arms, replay.panel] : arms
  const { difference, interval } = archive.paired
  const { intended, assigned } = arms[0].lower
  const skipped = arms[0].skipped
  const completed = n - skipped
  return (
    <>
      <div className="section-top wrap">
        <h2 id="field-title">How many lower-row calls were right?</h2>
        <div className="switcher" role="group" aria-label="Detected heads study">
          {cameras.map((name, i) => (
            <button key={i} aria-pressed={view === i} onClick={() => select(i)}>
              {name}
            </button>
          ))}
        </div>
      </div>
      <p>
        GOO-Real · {n} staged photos · Two shelf rows and outside the bay. Both methods used the same
        detected heads.
      </p>
      <div className="field-lower" aria-live="polite" aria-atomic="true">
        <div>
          <h3>{intended} lower-row targets</h3>
          <p>
            Both methods picked the lower row {assigned} times.{' '}
            {
              [
                'The difference came from camera 0.',
                'Three Gaze-LLE calls came from outside the bay.',
                'Both missed three targets. Two of Astra’s calls came from outside the bay.',
              ][view]
            }
          </p>
        </div>
        {arms.map(({ lower }, i) => (
          <div key={i}>
            <h3>{names[i]}</h3>
            <div className="field-strip" aria-hidden="true">
              {Array.from({ length: lower.assigned }, (_, j) => (
                <i key={j} className={j < lower.matched ? '' : 'field-wrong'} />
              ))}
            </div>
            <span>
              <b>
                {lower.matched} of {lower.assigned}
              </b>{' '}
              matched · {intended - lower.matched} targets missed
            </span>
          </div>
        ))}
      </div>
      <div className="section-top wrap field-all">
        <h3>All targets including looks outside</h3>
        <button className="btn" aria-pressed={showReplay} onClick={() => toggleReplay(!showReplay)}>
          <GitBranch /> {showReplay ? 'Hide replay' : 'Replay Astra on unknowns'}
        </button>
      </div>
      <ScoreBars all={displayed} labels={names} />
      <p className="field-caption">
        False shelf calls count pictures assigned to the shelf among all outside targets.{' '}
        {skipped
          ? 'We skipped ' +
            skipped +
            ' photos with multiple head candidates. They still count in the totals.'
          : 'The detector suggested one head in every photo.'}
      </p>
      {replay && <GapReplay result={replay} local={arms[1]} />}
      <p className="field-result">
        {view === 0 ? (
          <>
            Astra got{' '}
            <b>
              {arms[0].hits} of {n}
            </b>{' '}
            right and Gaze-LLE got <b>{arms[1].hits}</b>. The gap of {fmt(difference)} percentage points
            has a wide 95% interval ({fmt(interval[0])} to {fmt(interval[1])} points). These data do not
            establish a winner.
          </>
        ) : view === 1 ? (
          <>
            All four of Astra’s lower-row calls were right. It still missed three lower targets, placing
            two on the upper row and withholding one.
          </>
        ) : (
          <>
            Astra got more answers right overall on this view. It also put two outside targets on the
            shelf, compared with one for Gaze-LLE.
          </>
        )}
      </p>
      <details>
        <summary>Inspect every target and the study method</summary>
        <p>
          Rows show instructed targets. Columns show estimates. Held means the model withheld its answer.
          Skip means the detector returned multiple candidates.
        </p>
        <CameraTables arms={displayed} />
        <p>
          The detector returned one head in {completed} of {n} photos. In {overlap} of those {completed},
          overlap with the reference head exceeded 0.50 intersection over union. We accepted all single
          suggestions without edits.
        </p>
        <p>
          We selected two photos per available camera for 20 participants absent from our earlier samples
          in the same staged scene. We locked the targets before either run. Each eligible guide went to
          a fresh GPT-6.3 Astra reader in Codex. The app imported the first replies as unverified JSON.
          Gaze-LLE ran locally on an Intel GPU. No paid API was measured.
        </p>
        <p>
          The interval for all 78 photos comes from 10,000 paired resamples of people. It does not
          measure variation across stores or repeated model calls. We provide counts without retail
          photos.
        </p>
      </details>
      <div className="field-tools">
        <a className="text-btn" href={'#/photos/sample?study=agreement&photo=' + photo}>
          Check shelf calls on 156 photos <ArrowRight />
        </a>
        <a className="text-btn" href={'#/photos/rows?photo=' + photo}>
          Compare grid sizes on 60 photos <ArrowRight />
        </a>
        <button
          className="text-btn"
          onClick={() => downloadJson(archive, 'sightline-camera-study.json')}
        >
          <Download /> All 78 · Study JSON
        </button>
      </div>
    </>
  )
}

type Props = { ref: RefObject<HTMLElement | null>; reveal: boolean; photo: number }
export function CameraStudy({ ref, reveal, photo }: Props) {
  const [data, set] = useState<{
    archive: CameraArchive
    views: (CameraPanel & { replay: ReturnType<typeof fallbackPanel> })[]
  }>()
  const [error, fail] = useState('')
  useEffect(() => {
    const ctrl = new AbortController()
    api<CameraArchive>('/api/camera-study', 'GET', undefined, ctrl.signal)
      .then((archive) => {
        if (!ctrl.signal.aborted)
          set({
            archive,
            views: cameras.map((_, i) => ({
              ...cameraPanel(archive, i),
              replay: fallbackPanel(archive, pairedCounts, i),
            })),
          })
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(explain(e))
      })
    return () => ctrl.abort()
  }, [])
  useEffect(() => {
    if (reveal && (data || error)) {
      const section = ref.current
      section?.focus({ preventScroll: true })
      section?.scrollIntoView({ block: 'start' })
    }
  }, [data, reveal, error, ref])
  return (
    <section
      ref={ref}
      tabIndex={-1}
      aria-label="Retail camera check"
      className="panel survey-handoff field-study"
    >
      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : data ? (
        <Evidence {...data} photo={photo} />
      ) : (
        <Spinner label="Reading camera results…" />
      )}
    </section>
  )
}
