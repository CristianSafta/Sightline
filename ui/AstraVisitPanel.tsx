import { useEffect, useRef, useState } from 'react'
import { ScanEye, X, ArrowRight, Check } from 'lucide-react'
import { LocalImage } from './clipMedia'
import { VisitStill } from './VisitStill'
import { Pictures } from './ReviewPictures'
import { looks, reaches, items } from './visitReport'
import { type Proposal } from './visitReview'
import { candidates, type AutomaticVisit } from './astraVisit'
import { explain } from './api'
import { useAstraApproval } from './useAstraApproval'
import { checkOpening, prepareOpening, type OpeningGuide, type OpeningReading } from './openingCheck'

type Actions = { manual: () => void; close: () => void }

export function ApproveVisit({
  strip,
  manual,
  close,
  run,
  detector,
}: { strip: Proposal; detector: boolean; run: (detail: boolean, revision: number) => void } & Actions) {
  const [error, fail] = useState('')
  const { revision, checking, consent, reset } = useAstraApproval(true, fail)
  const [detail, magnify] = useState(false)
  return (
    <div className="sh-grid av-visit">
      <article className="sh-sheet vw-card">
        <div className="vw-preview">
          <VisitStill strip={strip} image={strip.samples[0].png} alt="Opening of this local clip" />
        </div>
        <div className="av-strip">
          {strip.proposal.indices.map((i) => (
            <LocalImage key={i} png={strip.samples[i].png} />
          ))}
        </div>
      </article>
      <aside className="sh-sheet vw-instructions">
        <div className="sh-line">
          <span className="sh-kicker">Local preview · {strip.durationSeconds.toFixed(2)} s</span>
          <button className="icon" aria-label="Close clip" onClick={close}>
            <X />
          </button>
        </div>
        <h2>Analyze this visit with Astra</h2>
        <p>
          Astra picks five moments, finds the shelf rows and labels the first look, reach and product
          movement. You can inspect each answer before counting it.
        </p>
        <div className="av-policy">
          <b>Two metered OpenAI requests</b>
          <p>
            First, {candidates(strip).length} small previews. Then five selected pictures at higher
            resolution. Frames can include faces. The video and audio stay on your device.
          </p>
          <p>
            Usage draws on API credits and may use paid funds. Check your{' '}
            <a
              href="https://platform.openai.com/settings/organization/billing/overview"
              target="_blank"
              rel="noopener noreferrer"
            >
              API balance
            </a>{' '}
            first.
          </p>
        </div>
        {detector && (
          <label className="av-consent">
            <input
              type="checkbox"
              checked={detail}
              onChange={(e) => {
                magnify(e.target.checked)
                reset()
              }}
            />
            <span>
              <b>Include an eye close-up in picture 1</b> (experimental)
              <br />
              If one head is detected and there’s room, Sightline adds a magnified crop in a corner. No
              extra API request.
            </span>
          </label>
        )}
        <label className="av-consent">
          <input
            type="checkbox"
            checked={checking || revision !== null}
            disabled={checking}
            onChange={(e) => void consent(e.target.checked)}
          />
          I have permission to send these pictures to OpenAI and approve the API usage.
        </label>
        {error && <p role="alert">{error}</p>}
        <button
          disabled={revision === null}
          className="btn primary"
          onClick={() => revision !== null && run(detail, revision)}
        >
          <ScanEye />
          Analyze with Astra
        </button>
        <button className="text-btn" onClick={manual}>
          Review on this device instead <ArrowRight size={15} />
        </button>
      </aside>
    </div>
  )
}

export function AstraResult({
  result,
  canCheck,
  manual,
  close,
  count,
}: { result: AutomaticVisit; canCheck: boolean; count: (look: keyof typeof looks) => void } & Actions) {
  const { answer: a, frames, pins, selection, detail } = result
  const [index, set] = useState(detail ? 0 : (a.out || a.contact || 1) - 1)
  const [original, showOriginal] = useState(false)
  const [guide, setGuide] = useState<OpeningGuide>()
  const [reading, setReading] = useState<OpeningReading>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [marked, showMarked] = useState(false)
  const run = useRef<AbortController | null>(null)
  useEffect(() => () => run.current?.abort(), [])
  const look = reading?.look ?? a.look
  const showGuide = guide && marked && index === 0
  async function inspectOpening() {
    if (!pins || !canCheck || a.look !== 'U' || run.current || reading || error) return
    const c = new AbortController()
    run.current = c
    setBusy(true)
    set(0)
    try {
      if (!guide) {
        const preview = await prepareOpening(frames[0].png, pins, c.signal)
        c.signal.throwIfAborted()
        setGuide(preview)
        showMarked(true)
      } else if (showGuide) {
        const answer = await checkOpening(guide, selection.revision, c.signal)
        c.signal.throwIfAborted()
        setReading(answer)
      }
    } catch (e) {
      if (!c.signal.aborted)
        setError(explain(e) + (guide ? ' Check API usage.' : ' No extra request sent to OpenAI.'))
    } finally {
      run.current = null
      if (!c.signal.aborted) setBusy(false)
    }
  }
  const frame = frames[index]
  const cost =
    (selection.usage.cost_usd ?? NaN) + (a.usage.cost_usd ?? NaN) + (reading ? (reading.cost ?? NaN) : 0)
  const label = (title: string, value: string, picture: number) => (
    <div className="av-field">
      <div>
        <span>{title}</span>
        <b>{value}</b>
      </div>
      {picture > 0 && (
        <button
          className="text-btn"
          aria-pressed={picture === index + 1}
          onClick={() => set(picture - 1)}
        >
          Picture {picture}
        </button>
      )}
    </div>
  )
  return (
    <div className="sh-grid av-visit">
      <article className="sh-sheet vw-card">
        <div className="vw-preview">
          <div className="av-frame">
            {showGuide ? (
              <img
                src={'data:image/png;base64,' + guide.guide}
                alt="First look check with the detected head and two estimated shelf rows"
              />
            ) : (
              <LocalImage
                png={index === 0 && detail && !original ? detail : frame.png}
                alt={'Astra selection ' + (index + 1)}
              />
            )}
            {!showGuide &&
              pins &&
              (['A', 'B'] as const).map((k) => (
                <span
                  key={k}
                  className="vw-pin"
                  data-chosen={k === a.reach}
                  style={{ left: pins[k].x * 100 + '%', top: pins[k].y * 100 + '%' }}
                >
                  {k}
                </span>
              ))}
          </div>
        </div>
        <Pictures active={index} frames={frames} select={set} />
        {index === 0 && guide && (
          <div className="sh-line av-detail">
            <span>{marked ? 'A1 · Upper row　 B1 · Lower row' : 'First reading'}</span>
            <button className="text-btn" disabled={busy} onClick={() => showMarked(!marked)}>
              {marked ? 'Show first reading' : 'Show marked rows'}
            </button>
          </div>
        )}
        {index === 0 && detail && !showGuide && (
          <div className="sh-line av-detail">
            <span>{original ? 'Original opening frame' : 'Eye close-up sent with picture 1'}</span>
            <button className="text-btn" onClick={() => showOriginal(!original)}>
              {original ? 'Show close-up' : 'Show original'}
            </button>
          </div>
        )}
        {detail === null && (
          <p className="av-legend">No suitable close-up. Astra saw the original picture.</p>
        )}
        <p className="av-legend">
          {pins ? (
            <>
              A · {a.upper.name}　 B · {a.lower.name}
            </>
          ) : (
            'Astra could not distinguish two shelf rows.'
          )}
        </p>
      </article>
      <aside className="sh-sheet vw-instructions">
        <div className="sh-line">
          <span className="sh-kicker">Astra API · Five selected moments</span>
          <button className="icon" aria-label="Close clip" onClick={close}>
            <X />
          </button>
        </div>
        <h2>What happened?</h2>
        <div>
          {label(
            reading ? 'First apparent look · separate check' : 'First apparent look',
            looks[look],
            1,
          )}
          {label('Later reach', reaches[a.reach], a.contact)}
          {label('Item state', items[a.item], a.out)}
          {a.back > 0 && label('Return', 'Back on shelf', a.back)}
        </div>
        {reading ? (
          <div className="av-policy" role="status">
            <b>Original reading · Unclear</b>
            <p>
              {reading.look === 'U'
                ? 'The separate check found no clear eye evidence for either row. The first look stays unclear.'
                : 'Eye and head direction in picture 1 suggest the ' +
                  looks[reading.look].toLowerCase() +
                  '. Counting this visit uses the separate estimate.'}
            </p>
          </div>
        ) : error ? (
          <p role="alert">{error} The original answers are unchanged.</p>
        ) : a.look === 'U' && canCheck && pins ? (
          <div className="av-policy">
            {busy ? (
              <p role="status">
                {guide ? 'Reading picture 1 separately…' : 'Marking two rows locally…'}
              </p>
            ) : !guide ? (
              <>
                <p>
                  Check the first look without the later hand pictures. Preview the rows locally first.
                </p>
                <button className="text-btn" onClick={inspectOpening}>
                  Preview first-look check
                </button>
              </>
            ) : showGuide ? (
              <>
                <p>
                  Check the orange head box and both cyan rows. Send only this marked picture to OpenAI
                  for one additional metered request.
                </p>
                <button className="btn" onClick={inspectOpening}>
                  Send picture 1 to Astra
                </button>
              </>
            ) : (
              <button
                className="text-btn"
                onClick={() => {
                  set(0)
                  showMarked(true)
                }}
              >
                Review marked picture 1
              </button>
            )}
          </div>
        ) : (
          <p>
            {a.look === 'U'
              ? 'The first look is unclear. This visit can still count toward hand and product totals.'
              : 'The first look is an estimate. The hand can give a misleading clue about gaze.'}
          </p>
        )}
        <p>Check the pictures before counting. A visible pickup alone cannot establish a purchase.</p>
        <small>
          {a.model} · {reading ? 'Three requests' : 'Two requests'}
          {Number.isFinite(cost) && ' · Estimated usage $' + cost.toFixed(4) + ' before credits'}
          {error && guide && ' (excludes the attempted check)'}
        </small>
        <button className="btn primary" disabled={busy} onClick={() => count(look)}>
          <Check /> Count this visit
        </button>
        <button className="text-btn" disabled={busy} onClick={manual}>
          Review manually <ArrowRight size={15} />
        </button>
      </aside>
    </div>
  )
}
