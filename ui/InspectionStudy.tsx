import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  Download,
  Eye,
  FileUp,
  MapPin,
  RotateCcw,
} from 'lucide-react'
import { type ActionRoute } from './Actions'
import { explain } from './api'
import { Confirm, Notice, Spinner } from './kit'
import { downloadJson, portable } from './portable'
import { checked } from './verifiedMedia'
import {
  atRevision,
  handoff,
  incident,
  loadBook,
  minute,
  parseHandoff,
  pictures,
  resumeHandoff,
  saveStep,
  scenarioFor,
  scenarios,
  stateAt,
  type Book,
  type Command,
  type Edit,
  type Fields,
  type Outcome,
  type Scenario,
} from './inspections'
import './inspection.css'

const original = '#/actions?study=transfer&route=AB&plan=A'
const compact = () => matchMedia('(max-width: 860px), (max-height: 680px)').matches
const labels: Record<Command, string> = {
  inspect: 'Get shelf photo',
  'slot-a': 'Slot A',
  'slot-b': 'Slot B',
  unclear: 'Can’t tell',
  report: 'Simulate a reported move',
  check: 'Check the result',
  withdraw: 'Withdraw the visit',
  retake: 'Try another angle',
  'check-plan': 'Recheck plan',
}
const events: Record<Command, string> = {
  inspect: 'Requested a new photo',
  'slot-a': 'Reviewer chose A',
  'slot-b': 'Reviewer chose B',
  unclear: 'Reviewer could not tell',
  report: 'Staff reported moving Berry to A',
  check: 'Requested a later photo',
  withdraw: 'Withdrew the visit',
  retake: 'Requested a different angle',
  'check-plan': 'Checked current plan',
}
const titles: Record<Outcome, string> = {
  pending: 'Does B still need a visit?',
  withdraw: 'Both slots are allowed',
  withdrawn: 'Visit withdrawn',
  'plan-hold': 'Check the plan time',
  'review-photo': 'Where is Berry now?',
  'verify-photo': 'Did the move happen?',
  confirmed: 'Berry is still in B',
  reported: 'Reported, awaiting a check',
  verified: 'Placement verified',
  'not-fixed': 'Berry is still misplaced',
  disagree: 'The two readings disagree',
  'need-view': 'More evidence needed',
  superseded: 'The plan changed again',
  'already-clear': 'Already back in A',
  'wrong-fixture': 'Different cooler',
  'stale-photo': 'The photo is out of date',
}
const reasons: Record<Outcome, string> = {
  pending: 'Both readers placed Berry in B at 09:00. Check a new photo before sending anyone.',
  withdraw:
    'The new plan took effect after the recording. We can cancel this visit without moving a can.',
  withdrawn:
    'B is now allowed. Nobody needed to move Berry. The original observation stays in the record.',
  'plan-hold': 'Revision 8 has no start time. Confirm when it applies before sending anyone.',
  'review-photo':
    'Read the two marked openings. Each letter belongs to the opening just above it. Choose before seeing Astra’s answer.',
  'verify-photo':
    'This photo was taken after the reported move. Identify the can’s current slot or leave the result open.',
  confirmed:
    'You and Astra agree. A is the only permitted slot. Simulate staff reporting that they moved the can there.',
  reported:
    'Staff say they moved the can at 09:15. We need a later photo of this cooler before counting a fix.',
  verified:
    'You and Astra see Berry in A on a later photo. The cooler and plan still match. One simulated correction verified.',
  'not-fixed': 'You and Astra still see the can in B. Keep the visit open and ask staff to check again.',
  disagree:
    'The photo did not produce a shared answer. Leave the case open until another view resolves it.',
  'need-view':
    'At least one reader could not confirm the position. A hidden opening might still hold the can.',
  superseded:
    'The effective plan differs from the one staff used. The old request cannot earn a verified correction.',
  'already-clear':
    'The new photo places Berry in A before any work was reported. There is no visit to make or fix to count.',
  'wrong-fixture':
    'The returned photo belongs to Cooler 09. Only a photo from Cooler 04 can resolve this request.',
  'stale-photo': 'This view is too early or repeats an earlier image. Request a fresh inspection.',
}
const sourcesFor = (key: string) => (key === 'incident' ? incident.initial : [pictures[key]])
const photoKeys = (history: Fields[]) => [...new Set(history.map((step) => step.photo))]
const planText = (s: Scenario, number: number | null) => {
  const plan = atRevision(s, number)
  return plan
    ? 'Rev ' + plan.revision + ' · ' + (plan.slots.length > 1 ? 'A or B' : plan.slots[0] + ' only')
    : 'Timing unknown'
}

// A resumed decision depends on the earlier images as well as the one on screen.
// Only request pictures already reached in this history, never a future result.
function checkHistory(scenario: Scenario, history: Fields[], signal?: AbortSignal) {
  return Promise.all(
    photoKeys(history).map(async (key) => {
      try {
        const blobs = await Promise.all(sourcesFor(key).map((src) => checked(src, signal)))
        return [key, blobs] as const
      } catch (e) {
        const at = scenario.photos.find((p) => p.key === key)?.at ?? incident.at
        throw Error(minute(at) + ' · ' + explain(e))
      }
    }),
  )
}

function Evidence({
  scenario,
  history,
  evidence,
  display,
  preview,
  onReady,
}: {
  scenario: Scenario
  history: Fields[]
  evidence: string
  display: string
  preview: (p: string) => void
  onReady: (k: string) => void
}) {
  const [images, setImages] = useState<Record<string, string[]>>({})
  const [error, fail] = useState('')
  const [retry, repeat] = useState(0)
  const [loaded, seen] = useState<string[]>([])
  const urls = images[display]
  const id = evidence + '/' + display
  const photo = scenario.photos.find((p) => p.key === display)
  const photos = photoKeys(history)
  const latest = history[history.length - 1]
  const prior = latest.photo !== display
  const past = history.findLast((h) => h.photo === display && !!h.opinion)
  const same = photo ? photo.fixture === incident.fixture : true
  useEffect(() => {
    const abort = new AbortController()
    const files: string[] = []
    setImages({})
    fail('')
    seen([])
    onReady('')
    checkHistory(scenario, history, abort.signal)
      .then((groups) => {
        if (abort.signal.aborted) return
        const next: Record<string, string[]> = {}
        for (const [key, blobs] of groups) {
          next[key] = blobs.map((b) => URL.createObjectURL(b))
          files.push(...next[key])
        }
        setImages(next)
      })
      .catch((e) => {
        if (!abort.signal.aborted) fail(explain(e))
      })
    return () => {
      abort.abort()
      files.forEach((url) => URL.revokeObjectURL(url))
    }
  }, [evidence, onReady, retry])
  useEffect(() => {
    if (!error && urls?.length && urls.every((url) => loaded.includes(url))) onReady(id)
  }, [loaded, id, error, urls, onReady])
  return (
    <figure className="panel inspection-picture">
      <header className="act-row">
        <h2>
          {photo
            ? prior
              ? 'Earlier photo'
              : latest.reported && photo.at > 15
                ? 'After the report'
                : 'Shelf inspection'
            : 'Original transfer'}
        </h2>
        <span className={same ? '' : 'wrong'}>
          <MapPin />
          {photo?.fixture ?? incident.fixture} · {minute(photo?.at ?? 0)}
        </span>
      </header>
      <div className={'inspection-canvas' + (photo ? ' single' : ' pair')}>
        {error ? (
          <div className="inspection-image-error" role="alert">
            <p>{error}</p>
            <button className="btn" onClick={() => repeat((v) => v + 1)}>
              Retry image
            </button>
          </div>
        ) : urls?.length ? (
          urls.map((url, i) => (
            <div key={url}>
              <img
                src={url}
                alt={
                  photo
                    ? 'New view of the two central openings'
                    : 'Berry can at the ' + (i ? 'end' : 'start') + ' of the transfer'
                }
                onLoad={() => seen((v) => (v.includes(url) ? v : [...v, url]))}
                onError={() => {
                  fail('The inspection image could not be displayed.')
                  onReady('')
                }}
              />
              {!photo && <b>{i ? 'End · B' : 'Start · A'}</b>}
            </div>
          ))
        ) : (
          <Spinner label="Checking photos" />
        )}
      </div>
      <figcaption>
        {photos.length > 1 ? (
          <div role="group" aria-label="Shelf evidence" className="inspection-scans">
            {photos.map((k) => {
              const p = scenario.photos.find((v) => v.key === k)
              return (
                <button
                  key={k}
                  className="btn small"
                  aria-pressed={display === k}
                  onClick={() => preview(k)}
                >
                  {p ? <Camera /> : <Clock3 />}
                  {minute(p?.at ?? 0)}
                </button>
              )
            })}
          </div>
        ) : (
          <a className="text-btn" href={original}>
            Play the transfer <ArrowRight />
          </a>
        )}
        <span className="tiny">
          {!photo
            ? 'Astra and the local rule agree · Berry A → B'
            : !same
              ? 'Location mismatch'
              : past
                ? 'You · ' +
                  (past.opinion === 'unknown' ? 'unclear' : past.opinion) +
                  ' / Astra · ' +
                  photo.reading
                : latest.status === 'superseded'
                  ? 'Review stopped · Plan changed'
                  : 'Your call first · Astra answer hidden'}
        </span>
      </figcaption>
    </figure>
  )
}

type Go = (kind: Edit) => void
function DecisionPanel({
  scenario,
  history,
  display,
  select,
  step,
  changePlan,
  locked,
  ready,
}: {
  scenario: Scenario
  history: ReturnType<typeof stateAt>['history']
  display: string
  select: (p: string) => void
  step: Go
  changePlan: () => void
  locked: boolean
  ready: boolean
}) {
  const row = history[history.length - 1]
  const revision = scenario.plans[1]
  const available = (Object.keys(labels) as Command[]).filter((cmd) => row.actions[cmd] !== undefined)
  const past = display !== row.photo
  const awaitingProof = row.verified && !ready
  const positive = !awaitingProof && ['withdrawn', 'verified', 'already-clear'].includes(row.status)
  const choice = available.includes('slot-a')
  const lastTap = useRef<{
    at: number
    x: number
    y: number
    touch: boolean
    slot: boolean
  } | null>(null)
  return (
    <section
      className="panel inspection-decision"
      data-status={row.status}
      onClickCapture={(event) => {
        // A new button under the pointer can receive a fresh single click
        // even during a double-click. Never use that as a slot decision.
        if (!event.detail || !(event.target instanceof Element) || !event.target.closest('button, a')) {
          lastTap.current = null
          return
        }
        const touch = 'pointerType' in event.nativeEvent && event.nativeEvent.pointerType === 'touch'
        const slot = !!event.target.closest('.inspection-choices.slots')
        const prior = lastTap.current
        const { timeStamp: at, clientX: x, clientY: y } = event
        const radius = touch ? 24 : slot || prior?.slot ? 4 : 0
        if (
          event.detail > 1 ||
          (prior &&
            touch === prior.touch &&
            at - prior.at < 350 &&
            Math.hypot(x - prior.x, y - prior.y) < radius)
        ) {
          event.preventDefault()
          event.stopPropagation()
          return
        }
        lastTap.current = { at, x, y, touch, slot }
      }}
    >
      <div className="act-row">
        <b>
          <Clock3 />
          {minute(row.at)} · {incident.fixture}
        </b>
        <span className="badge">Simulated</span>
      </div>
      <div
        className="inspection-verdict"
        aria-live="polite"
        data-tone={positive ? 'ok' : choice || row.status === 'pending' ? 'active' : 'wait'}
      >
        <h2>
          {positive ? <CheckCircle2 /> : <ClipboardCheck />}
          {awaitingProof ? 'Check the saved evidence' : titles[row.status]}
        </h2>
        <p>
          {awaitingProof
            ? 'All photos in this review must match the saved readings before a correction can count.'
            : reasons[row.status]}
        </p>
        {!past && ready && scenario.id === 'recheck' && row.status === 'verified' && (
          <button className="text-btn" disabled={locked} onClick={changePlan}>
            What if the plan changed? <ArrowRight />
          </button>
        )}
        {!past && ready && scenario.id === 'revised' && row.status === 'withdrawn' && (
          <a className="text-btn" href="#/actions?study=alerts">
            Compare alert rules <ArrowRight />
          </a>
        )}
      </div>
      <dl className="inspection-plans">
        <div>
          <dt>Plan at 09:00</dt>
          <dd>{planText(scenario, incident.plan)}</dd>
        </div>
        <div>
          <dt>Current plan</dt>
          <dd>{planText(scenario, row.plan)}</dd>
        </div>
      </dl>
      <p className="inspection-effective">
        {revision.effective === null
          ? 'Start time missing for revision 8.'
          : 'Revision 8 allows either slot from ' + minute(revision.effective) + '.'}
      </p>
      {past ? (
        <button className="btn primary inspection-return" onClick={() => select(row.photo)}>
          Return to current evidence <ArrowRight />
        </button>
      ) : (
        available.length > 0 && (
          <div
            role="group"
            aria-label="Visit decision"
            className={'inspection-choices' + (choice ? ' slots' : '')}
          >
            {available.map((action) => (
              <button
                className={'btn ' + (choice ? '' : 'primary')}
                key={action}
                disabled={locked || !ready}
                onClick={() => step(action)}
              >
                {!choice &&
                  (['inspect', 'retake', 'check'].includes(action) ? <Camera /> : <ClipboardCheck />)}
                {labels[action]}
              </button>
            ))}
          </div>
        )
      )}
      <div className="inspection-counts">
        <div>
          <span>Work reported</span>
          <b>{row.reported ? 'Yes' : 'No'}</b>
        </div>
        <div>
          <span>Fixes verified</span>
          <b>{awaitingProof ? '—' : row.verified ? '1' : '0'}</b>
        </div>
      </div>
    </section>
  )
}

function Trace({
  scenario,
  history,
  actions,
  select,
}: {
  scenario: Scenario
  history: Fields[]
  actions: Command[]
  select: (photo: string) => void
}) {
  return (
    <section className="panel inspection-trace">
      <div className="act-row">
        <div>
          <h2>Decision history</h2>
          <p>All times are simulated. Each case replays the same recording with a different outcome.</p>
        </div>
        <span className="tiny">Practice store · Cooler 04</span>
      </div>
      <ol>
        <li>
          <time>09:00</time>
          <div>
            <b>Berry moved from A to B</b>
            <span>Two endpoints · Astra in Codex and a local colour check</span>
          </div>
          <button className="text-btn" onClick={() => select('incident')}>
            View pair <Eye />
          </button>
        </li>
        {history.map((row, i) => {
          const photo = scenario.photos.find((p) => p.key === row.photo)
          const picked = row.opinion ? ' · Astra ' + photo?.reading : ''
          return (
            <li key={i}>
              <time>{minute(row.at)}</time>
              <div>
                <b>{i === 0 ? 'Compared the active plan' : events[actions[i - 1]]}</b>
                <span>
                  {titles[row.status]} · {planText(scenario, row.plan)}
                  {picked}
                </span>
              </div>
              {photo && (
                <button className="text-btn" onClick={() => select(row.photo)}>
                  View {minute(photo.at)} <Eye />
                </button>
              )}
            </li>
          )
        })}
      </ol>
      <details>
        <summary>What can the second photo establish?</summary>
        <p>
          These views can confirm Berry’s current placement. The photos alone cannot establish that it is
          the same physical can, who moved it or what happened between pictures.
        </p>
        <p>
          The two original crops show one movement in a rendered scene. The five follow-up images use new
          Blender camera positions. Each received a separate GPT-6.3 Astra reading without the plan, past
          answers or reviewer choice. You can disagree or leave a slot unresolved.
        </p>
        <p>
          The location keys, store plans and staff reports are simulated inputs. A changed plan, an
          earlier correction, a blocked camera or a report by itself earns no credit. No task goes to a
          store or robot. The timestamp and fixture need independent verification in the field.
        </p>
      </details>
    </section>
  )
}

export function InspectionStudy({ query, replaceView }: ActionRoute) {
  const active = scenarioFor(query.get('scenario'))
  const guided = query.get('guide') === '1'
  const [advanced, setAdvanced] = useState(false)
  const [book, setBook] = useState<Book>()
  const [fetching, load] = useState(true)
  const [reload, refresh] = useState(0)
  const [busy, working] = useState(false)
  const [fault, fail] = useState('')
  const [conflict, hold] = useState(false)
  const [focus, display] = useState('')
  const [ready, loaded] = useState('')
  const [restart, confirm] = useState(false)
  const [pending, propose] = useState<{ content: string; title: string }>()
  const [restored, restore] = useState('')
  const stage = useRef<HTMLDivElement>(null)
  const file = useRef<HTMLInputElement>(null)
  const sending = useRef(false)
  const jumping = (focusStage = true) =>
    requestAnimationFrame(() => {
      const el = stage.current
      if (!el) return
      if (focusStage) el.focus({ preventScroll: true })
      const top = el.getBoundingClientRect().top
      if ((focusStage && compact()) || top < 0 || top > innerHeight * 0.42)
        el.scrollIntoView({ block: 'start' })
    })
  useEffect(() => {
    const abort = new AbortController()
    load(true)
    loadBook(abort.signal)
      .then((next) => {
        if (abort.signal.aborted) return
        setBook(next)
        setAdvanced(false)
        fail('')
        hold(false)
        display('')
      })
      .catch((e) => {
        if (!abort.signal.aborted) {
          fail(explain(e))
          hold(true)
        }
      })
      .finally(() => {
        if (!abort.signal.aborted) load(false)
      })
    return () => abort.abort()
  }, [reload])
  useEffect(() => {
    setAdvanced(false)
    confirm(false)
    display('')
  }, [active.id, guided])
  useEffect(() => {
    if (!guided || fetching || conflict || !compact()) return
    const frame = requestAnimationFrame(() => {
      stage.current?.focus({ preventScroll: true })
      stage.current?.scrollIntoView({ block: 'start' })
    })
    return () => cancelAnimationFrame(frame)
  }, [guided, fetching, conflict])
  const choose = (slug: string, jump = true) => {
    display('')
    restore('')
    if (!conflict) fail('')
    const params = new URLSearchParams({ study: 'inspection', scenario: slug })
    if (guided) params.set('guide', '1')
    replaceView(params.toString())
    if (jump) jumping()
  }
  const attempt = book?.[active.id]
  const send = async (action: Edit) => {
    if (!attempt || sending.current || conflict) return
    sending.current = true
    working(true)
    restore('')
    fail('')
    try {
      const next = await saveStep(active, attempt, action)
      setBook((v) => ({ ...v, [active.id]: next }))
      setAdvanced(true)
      display('')
      confirm(false)
      jumping()
    } catch (e) {
      confirm(false)
      fail(explain(e))
      hold(true)
    } finally {
      working(false)
      sending.current = false
    }
  }
  const read = async (f: File) => {
    if (f.size > 24000) {
      fail('Choose a smaller Sightline practice JSON file.')
      return
    }
    working(true)
    fail('')
    try {
      const content = await f.text()
      const { scenario, attempt } = parseHandoff(content)
      await checkHistory(scenario, stateAt(scenario, attempt.actions).history)
      propose({ content, title: scenario.title })
    } catch (e) {
      fail(explain(e))
    } finally {
      working(false)
    }
  }
  const locked = busy || fetching || conflict
  const trace = attempt ? stateAt(active, attempt.actions) : undefined
  const key = trace?.current.photo ?? 'incident'
  const photo = focus && trace?.history.some((r) => r.photo === focus) ? focus : key
  const evidence = trace ? [active.id, ...photoKeys(trace.history)].join('/') : ''
  const available = ready === evidence + '/' + photo
  const inspect = (key: string, focusStage = true) => {
    display(key)
    jumping(focusStage)
  }
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href={original}>
          <ArrowLeft />
          Transfers &amp; placement
        </a>
        <a className="text-btn" href="#/actions?study=angles">
          Compare two cameras <ArrowRight />
        </a>
        <a className="text-btn" href="#/actions?study=products">
          Compare products <ArrowRight />
        </a>
      </div>
      <header className="panel inspection-tools">
        <h2>Review a visit</h2>
        <select
          value={active.id}
          onChange={(e) => choose(e.target.value, false)}
          aria-label="Inspection scenario"
          disabled={locked}
        >
          {scenarios.map((s) => (
            <option key={s.id} value={s.id}>
              {s.title}
            </option>
          ))}
        </select>
        <div>
          {attempt && (
            <>
              <button
                className="btn small"
                disabled={locked || !attempt.actions.length}
                onClick={() => confirm(true)}
              >
                <RotateCcw />
                Start again
              </button>
              <button
                className="btn small"
                disabled={locked || !available}
                onClick={() =>
                  downloadJson(handoff(active, attempt), 'Sightline-inspection-' + active.id + '.json')
                }
              >
                <Download />
                Save JSON
              </button>
            </>
          )}
          {portable && (
            <>
              <input
                type="file"
                hidden
                ref={file}
                aria-label="Practice file"
                accept=".json,application/json"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  e.target.value = ''
                  if (f) void read(f)
                }}
              />
              <button className="btn small" disabled={locked} onClick={() => file.current?.click()}>
                <FileUp />
                Resume
              </button>
            </>
          )}
        </div>
      </header>
      {fault && (
        <Notice tone="error" bringIntoView>
          {fault}{' '}
          {conflict && (
            <button className="text-btn" disabled={fetching} onClick={() => refresh((v) => v + 1)}>
              Reload saved steps
            </button>
          )}
        </Notice>
      )}
      {!!restored && <Notice tone="good">Resumed {restored} from the practice file.</Notice>}
      {fetching ? (
        <Spinner label="Loading review" />
      ) : (
        attempt &&
        trace && (
          <>
            <div
              className="inspection-main"
              ref={stage}
              tabIndex={-1}
              role="region"
              aria-label="Inspection evidence and decision"
            >
              {guided && !advanced && !restored && attempt.actions.length > 0 && (
                <div className="inspection-resumed">
                  <span>Continuing your saved review</span>
                  <button className="text-btn" disabled={locked} onClick={() => confirm(true)}>
                    <RotateCcw /> Start over
                  </button>
                </div>
              )}
              <Evidence
                key={evidence}
                evidence={evidence}
                scenario={active}
                history={trace.history}
                display={photo}
                preview={(k) => inspect(k, false)}
                onReady={loaded}
              />
              <DecisionPanel
                scenario={active}
                history={trace.history}
                display={photo}
                select={inspect}
                step={send}
                changePlan={() => choose('revised')}
                locked={locked}
                ready={available}
              />
            </div>
            <div className="inspection-alt">
              <b>Try another outcome</b>
              {['recheck', 'revised', 'sign', 'remaining'].map((slug) => (
                <button
                  key={slug}
                  className="text-btn"
                  disabled={locked}
                  aria-current={slug === active.id ? 'true' : undefined}
                  onClick={() => choose(slug)}
                >
                  {scenarioFor(slug).title} <ArrowRight />
                </button>
              ))}
            </div>
            <p className="inspection-saving">
              {portable
                ? 'Practice stays in this tab until reload. Save JSON to resume later.'
                : 'Each step saves to a separate local practice log in SQLite. Real survey counts stay unchanged.'}
            </p>
            <Trace
              scenario={active}
              history={trace.history}
              actions={attempt.actions}
              select={inspect}
            />
          </>
        )
      )}
      {restart && (
        <Confirm
          title="Replay this case?"
          explain={
            portable
              ? 'Start this case again in this tab. Save a JSON copy first to keep the current steps.'
              : 'Start a new attempt. Earlier steps stay in the local practice log.'
          }
          action="Restart case"
          onClose={() => confirm(false)}
          onAccept={() => send('restart')}
        />
      )}
      {pending && (
        <Confirm
          title="Resume this practice file?"
          explain={'Replace this tab’s steps for “' + pending.title + '”. Other cases stay as they are.'}
          action="Resume case"
          onClose={() => propose(undefined)}
          onAccept={async () => {
            const { scenario, book } = resumeHandoff(pending.content)
            setBook(book)
            choose(scenario.id)
            restore(scenario.title)
            propose(undefined)
          }}
        />
      )}
    </>
  )
}
