import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ArrowDown,
  Check,
  ClipboardCheck,
  Download,
  MoveRight,
  ScanLine,
  ShieldQuestion,
} from 'lucide-react'
import { strToU8, zipSync } from 'fflate'
import { asset, downloadJson, exampleFile, portable } from './portable'
import type { ActionRoute } from './Actions'
import { ShelfFilm } from './ShelfFilm'
import {
  actionNames,
  address,
  changes,
  comparePlacement,
  groups,
  labels,
  planNames,
  plans,
  promptOf,
  readChoice,
  routes,
  sampleOf,
  selection,
  tally,
  wording,
  type CaseSelection,
  type Choice,
  type Route,
  type Scenario,
  type Trial,
} from './shelfChange'
import './shelf-change.css'

function path(file: string) {
  return '/api/interactions/' + file
}

const names = (route: Route) => route[0] + ' → ' + route[1]
const verdict = {
  check: 'Check the placement',
  allowed: 'Placement allowed',
  unresolved: 'Need a clearer view',
}
const flavourNames = { apple: 'Apple', berry: 'Berry', orange: 'Orange' }
const startPlan = (route: Route, slot: string) =>
  slot === 'either'
    ? 'Either slot is allowed.'
    : slot === route[0]
      ? 'The plan allows only the starting slot.'
      : 'The plan allows only the opposite slot.'

type Jump = (s: CaseSelection, picture?: number) => void

export function ShelfChange({ query, replaceView }: ActionRoute) {
  const choice = readChoice(query)
  const replace = (next: Choice) => replaceView(address(next))
  const gallery = useRef<HTMLElement>(null)
  const [picture, focusPicture] = useState<number>()
  const open: Jump = (sample, index) => {
    focusPicture(index)
    replace({ ...choice, sample })
    window.requestAnimationFrame(() => {
      const el = gallery.current
      el?.focus({ preventScroll: true })
      el?.scrollIntoView({ block: 'start' })
    })
  }
  return (
    <>
      <div className="act-row path-nav">
        <span>Transfers &amp; placement</span>
        <a className="text-btn" href="#/actions?study=recover">
          Find a real can <ArrowRight />
        </a>
        <a className="text-btn" href="#/actions?study=products">
          Compare products <ArrowRight />
        </a>
        <a className="text-btn" href="#/actions?study=path">
          Follow the can <ArrowRight />
        </a>
      </div>
      <div className="act-main change-main">
        <ShelfFilm route={choice.route} key={choice.route} />
        <Plan
          choice={choice}
          replace={(next) => {
            if (next.route !== choice.route) focusPicture(undefined)
            replace(next)
          }}
          open={open}
        />
      </div>
      <section className="panel transfer-proof" tabIndex={-1} ref={gallery}>
        <div className="act-row">
          <div>
            <h2>What did the readers see?</h2>
            <p>Exact 480 × 480 crops from the study. Change the pictures or the question.</p>
          </div>
          <span className="badge">Recorded answers · Codex</span>
        </div>
        <div className="transfer-proof-links">
          <button
            className="text-btn"
            onClick={() => open({ route: 'AA', label: 'berry', scenario: 'out' })}
          >
            Reverse the motion <ArrowRight />
          </button>
          <button
            className="text-btn"
            onClick={() => open({ route: 'AA', label: 'orange', scenario: 'two' })}
          >
            See the missed slot <ArrowRight />
          </button>
          <button
            className="text-btn"
            onClick={() => open({ route: 'BB', label: 'apple', scenario: 'gap' })}
          >
            Hide the middle <ArrowRight />
          </button>
        </div>
        <Evidence
          sample={choice.sample}
          plan={choice.plan}
          picture={picture}
          focusPicture={focusPicture}
          choose={(sample) => {
            focusPicture(undefined)
            replace({ ...choice, sample: selection(sample) })
          }}
        />
      </section>
      <TestSummary open={open} />
    </>
  )
}

function Plan({
  choice,
  replace,
  open,
}: {
  choice: Choice
  replace: (next: Choice) => void
  open: Jump
}) {
  const { route, plan } = choice
  const sample = { route, label: 'berry', scenario: 'two' } as const
  const placement = comparePlacement(sample, plan)
  const { result, astra, local, plan: allowed } = placement
  const actual = local.end
  const moved = local.start !== actual
  const two = sampleOf(sample).frames
  const action =
    result === 'check'
      ? (moved ? 'The can ended in ' : 'Both pictures show ') +
        'slot ' +
        actual +
        '. Verify the current shelf before moving anything.'
      : result === 'allowed'
        ? moved
          ? 'The location changed. The new position fits the plan.'
          : 'Both pictures show an allowed slot.'
        : 'The two readers do not agree about the final label and slot.'
  return (
    <aside className="panel change-plan">
      <div>
        <div className="act-row">
          <h2>Placement check</h2>
          <span className="badge">Replay</span>
        </div>
        <p>Choose a clip, then set the allowed slot for Berry.</p>
      </div>
      <div className="act-segments" role="group" aria-label="Clip route">
        {routes.map((k) => (
          <button
            key={k}
            aria-pressed={k === route}
            onClick={() => replace({ ...choice, route: k, sample: { ...sample, route: k } })}
          >
            {names(k)}
          </button>
        ))}
      </div>
      <div className="change-ends">
        {two.map(({ file }, i) => (
          <button
            key={i}
            onClick={() => open(sample, i)}
            aria-label={i ? 'Inspect end slot' : 'Inspect start slot'}
          >
            <img src={asset(path(file))} alt={'Berry can in slot ' + route[i]} />
            <span>
              {i ? 'End' : 'Start'} · {route[i]}
            </span>
          </button>
        ))}
        <MoveRight aria-hidden="true" />
      </div>
      <div className="change-matches">
        <div className="act-row">
          <span>Local rule</span>
          <b>{wording(local)}</b>
        </div>
        <div className="act-row">
          <span>Astra · 2 images</span>
          <b>{wording(astra)}</b>
        </div>
      </div>
      <div>
        <div className="act-row">
          <h3>Allowed slot</h3>
          <small>Demo plan</small>
        </div>
        <div className="act-segments" role="group" aria-label="Allowed slot">
          {plans.map((p) => (
            <button key={p} aria-pressed={p === plan} onClick={() => replace({ ...choice, plan: p })}>
              {planNames[p]}
            </button>
          ))}
        </div>
      </div>
      <div className="change-decision" data-state={result} aria-live="polite">
        <h3>
          {result === 'check' ? (
            <ClipboardCheck />
          ) : result === 'allowed' ? (
            <Check />
          ) : (
            <ShieldQuestion />
          )}
          {verdict[result]}
        </h3>
        <p>
          {startPlan(route, allowed)} {action}
        </p>
        {route === 'AB' && (
          <a
            className="text-btn change-revisit"
            href={'#/actions?study=inspection&scenario=' + (result === 'check' ? 'recheck' : 'revised')}
          >
            {result === 'check' ? 'Review a visit' : 'Try a revised plan'} <ArrowRight />
          </a>
        )}
      </div>
      <div className="act-row">
        <button className="text-btn" onClick={() => open(sample)}>
          Inspect evidence <ArrowDown />
        </button>
        <button
          className="text-btn"
          onClick={() =>
            downloadJson(
              {
                source: 'Sightline simulated placement review',
                method: 'Saved local and Astra endpoint readings',
                ...placement,
              },
              'Sightline-placement-' + route + '.json',
            )
          }
        >
          <Download />
          Review JSON
        </button>
      </div>
    </aside>
  )
}

const question = {
  position: 'Where is the can at the start and end, and which flavour is it?',
  direction: 'Which way is the can moving in the middle picture?',
  pair: 'Which way is the can moving between these two pictures?',
  return: 'Do the pictures visibly show the can pulled forward and returned?',
  history: 'Did the can come out and return, including between these pictures?',
}
const notes = {
  two: 'Two positions reveal a net change. A matching pair leaves any movement between the pictures unresolved.',
  five: 'The middle frame shows the can in hand. The local placement rule still uses only the endpoints.',
  out: 'Switch to In. Only pictures 2 and 4 swap places. The first, middle and last pictures stay identical.',
  in: 'Switch to Out. The same pictures in a different order reverse the correct direction.',
  pair_out:
    'Astra saw only pictures 2 and 4 from the outward example. The local tracker needs a seated reference and was excluded here.',
  pair_in:
    'Astra saw only pictures 4 and 2 from the outward example. Their order decides the direction.',
  pull: 'Picture 3 shows the can out. Both ends show it seated in the same opening. Compare the grip-only control.',
  grip: 'The grip is visible but none of the pictures shows a pull. These are also the five pictures in Missing view. The question changes.',
  approach: 'A hand approaching the can cannot establish that the can moved.',
  gap: 'This exact set could come from a grip alone or a full pull and return. The two histories yield identical pixels. Unknown is the only supported answer.',
  witness:
    'Only the middle picture differs from Missing view. This time it shows the can away from the shelf.',
}
const opposite: Partial<Record<Scenario, Scenario>> = {
  out: 'in',
  in: 'out',
  pair_in: 'pair_out',
  pair_out: 'pair_in',
  gap: 'grip',
  grip: 'gap',
  pull: 'grip',
  witness: 'gap',
  two: 'five',
  five: 'two',
  approach: 'pull',
}
function TrialNote({ sample, trial, choose }: { sample: CaseSelection; trial: Trial; choose: Jump }) {
  const { scenario } = sample
  const next = opposite[scenario]
  const button =
    (next === 'grip' && scenario === 'gap') || (next === 'gap' && scenario === 'grip')
      ? 'Same pictures, different question'
      : trial.task === 'direction' || trial.task === 'pair'
        ? 'Reverse picture order'
        : 'Compare ' + (next ? actionNames[next] : '')
  const missed =
    trial.task === 'position' && typeof trial.answer !== 'string' && trial.answer.end === 'unknown'
  const track = trial.control?.track
  const change =
    track && trial.task === 'direction' && track[3].x != null && track[1].x != null
      ? track[3].x - track[1].x
      : null
  return (
    <div className="transfer-proof-note">
      <p>
        {missed
          ? 'The first and last pictures are identical. Astra left the final slot unknown on this two-image trial. The separate five-image trial got it right.'
          : notes[scenario]}
      </p>
      {change != null && (
        <p>
          The local tracker moved {Math.abs(change)} px {change < 0 ? 'left' : 'right'} from picture 2 to
          4. The threshold here is 25 px.
        </p>
      )}
      {next && (
        <button className="text-btn" onClick={() => choose({ ...sample, scenario: next })}>
          {button} <ArrowRight />
        </button>
      )}
    </div>
  )
}

function Evidence({
  sample,
  plan,
  choose,
  picture,
  focusPicture,
}: {
  sample: CaseSelection
  plan: Choice['plan']
  choose: Jump
  picture?: number
  focusPicture: (i: number) => void
}) {
  const { trial, frames, raw, key } = sampleOf(sample)
  const { label, route, scenario } = sample
  const group = groups.find((g) => g.scenarios.some((s) => s === scenario))!
  const placement = trial.task === 'position' ? comparePlacement(sample, plan) : null
  const problem = placement?.result === 'unresolved'
  return (
    <div className="transfer-proof-grid">
      <Pictures {...{ scenario, trial, frames, picture, focusPicture }} key={label + key} />
      <div className="transfer-proof-select">
        <div className="act-segments" role="group" aria-label="Evidence question">
          {groups.map((g) => (
            <button
              key={g.label}
              aria-pressed={group.label === g.label}
              onClick={() => choose({ ...sample, scenario: g.scenarios[0] })}
            >
              {g.label}
            </button>
          ))}
        </div>
        <div className="transfer-proof-filters">
          <label>
            Label
            <select
              value={label}
              onChange={(e) => choose({ ...sample, label: e.target.value as CaseSelection['label'] })}
            >
              {labels.map((k) => (
                <option key={k} value={k}>
                  {flavourNames[k]}
                </option>
              ))}
            </select>
          </label>
          {placement ? (
            <label>
              Route
              <select
                value={route}
                onChange={(e) => choose({ ...sample, route: e.target.value as Route })}
              >
                {routes.map((k) => (
                  <option key={k} value={k}>
                    {names(k)}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <label>
              Opening
              <select
                value={route}
                onChange={(e) => choose({ ...sample, route: e.target.value as Route })}
              >
                <option value="AA">A · upper</option>
                <option value="BB">B · lower</option>
              </select>
            </label>
          )}
          <label>
            Pictures
            <select
              value={scenario}
              onChange={(e) => choose({ ...sample, scenario: e.target.value as Scenario })}
            >
              {group.scenarios.map((s) => (
                <option key={s} value={s}>
                  {actionNames[s]}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div aria-live="polite" className="transfer-proof-readings">
          <h3>{question[trial.task]}</h3>
          <dl>
            <div>
              <dt>Astra</dt>
              <dd data-uncertain={problem}>{wording(trial.answer)}</dd>
            </div>
            <div>
              <dt>Local rule</dt>
              <dd>{trial.control ? wording(trial.control.answer) : 'Not tested'}</dd>
            </div>
            <div>
              <dt>Expected</dt>
              <dd>{wording(trial.expected)}</dd>
            </div>
          </dl>
          {placement && (
            <p>
              <b>{verdict[placement.result]}</b> · Plan for this example allows{' '}
              {placement.plan === 'either' ? 'either slot' : 'only ' + placement.plan}.
            </p>
          )}
        </div>
        <TrialNote {...{ sample, trial, choose }} />
        <details className="transfer-proof-prompt">
          <summary>Exact prompt and original reply</summary>
          <p>{promptOf(trial.task)}</p>
          <pre>{raw}</pre>
        </details>
        <CopySet trial={trial} frames={frames} key={label + key} />
      </div>
    </div>
  )
}

type PicturesProps = { frames: ReturnType<typeof sampleOf>['frames']; trial: Trial; scenario: Scenario }
function Pictures({
  frames,
  trial,
  scenario,
  picture,
  focusPicture: pick,
}: PicturesProps & { picture?: number; focusPicture: (i: number) => void }) {
  const selected =
    picture !== undefined && picture < frames.length ? picture : frames.length === 2 ? 1 : 2
  const [guide, mark] = useState(false)
  const [missing, issue] = useState(false)
  const current = frames[selected]
  const point = trial.control?.track?.[selected]
  const draw = point?.x != null && point.y != null
  const isOrder = trial.task === 'direction'
  const highlight = (n: number) => isOrder && (n === 1 || n === 3)
  return (
    <figure className="transfer-proof-pictures">
      <div className="act-row">
        <b>
          Picture {selected + 1} of {frames.length}
        </b>
        {draw && (
          <button className="btn small-btn" aria-pressed={guide} onClick={() => mark((x) => !x)}>
            <ScanLine />
            Local match
          </button>
        )}
      </div>
      <div className="transfer-proof-image">
        <img
          key={current.file}
          src={asset(path(current.file))}
          alt={'Shelf close-up for ' + actionNames[scenario] + ', picture ' + (selected + 1)}
          onError={() => issue(true)}
          onLoad={() => issue(false)}
        />
        {guide && draw && (
          <svg viewBox="0 0 480 480" className="act-overlay" aria-hidden="true">
            <g transform={`translate(${point.x! - changes.crop[0]} ${point.y! - changes.crop[1]})`}>
              <circle r="13" stroke="#0c1835" strokeWidth="6" fill="none" />
              <circle r="13" stroke="#80fcf2" strokeWidth="3" fill="none" />
              <circle r="3" fill="white" stroke="#0c1835" strokeWidth="1.8" />
            </g>
          </svg>
        )}
        {missing && <span role="alert">Image unavailable. Reload the complete demo.</span>}
      </div>
      <div className="transfer-proof-strip" role="group" aria-label="Study pictures">
        {frames.map(({ file }, i) => (
          <button
            key={i}
            onClick={() => pick(i)}
            aria-label={'View picture ' + (i + 1)}
            aria-pressed={selected === i}
            data-swap={highlight(i)}
          >
            <img src={asset(path(file))} alt="" />
            <span>{i + 1}</span>
          </button>
        ))}
      </div>
      <figcaption>
        {guide && draw
          ? 'Local label match · x ' +
            point.x +
            ' · y ' +
            point.y +
            ' px on the full frame · correlation ' +
            point.correlation.toFixed(2)
          : isOrder
            ? 'Pictures 2 and 4 exchange places in the opposite direction.'
            : 'In time order · Unequal gaps allowed · No guides shown to Astra'}
      </figcaption>
    </figure>
  )
}

async function promptZip(
  { frames, trial }: Pick<PicturesProps, 'frames' | 'trial'>,
  signal: AbortSignal,
) {
  const entries: Record<string, Uint8Array> = { 'read.txt': strToU8(promptOf(trial.task)) }
  for (const [i, frame] of frames.entries()) {
    const src = path(frame.file)
    const name = i + 1 + '.webp'
    let buffer: ArrayBuffer
    if (portable) buffer = await (await exampleFile(src, name, signal)).arrayBuffer()
    else {
      const response = await fetch(src, {
        mode: 'same-origin',
        credentials: 'omit',
        redirect: 'error',
        signal,
      })
      if (!response.ok) throw Error('Image unavailable')
      buffer = await response.arrayBuffer()
    }
    signal.throwIfAborted()
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', buffer))
    if (Array.from(digest, (v) => v.toString(16).padStart(2, '0')).join('') !== frame.webp)
      throw Error('Image changed')
    entries[name] = new Uint8Array(buffer)
  }
  return zipSync(entries, { level: 0, mtime: new Date(2000, 0, 1) })
}

function CopySet({ frames, trial }: Pick<PicturesProps, 'frames' | 'trial'>) {
  const job = useRef<AbortController | null>(null)
  const [busy, prepare] = useState(false)
  const [failed, fail] = useState(false)
  useEffect(() => () => job.current?.abort(), [])
  async function save() {
    if (job.current) return
    const task = new AbortController()
    job.current = task
    prepare(true)
    fail(false)
    try {
      const bytes = await promptZip({ frames, trial }, task.signal)
      if (task.signal.aborted) return
      const url = URL.createObjectURL(new Blob([new Uint8Array(bytes)], { type: 'application/zip' }))
      const link = document.createElement('a')
      link.href = url
      link.download = 'Sightline-pictures.zip'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 5000)
    } catch {
      if (!task.signal.aborted) fail(true)
    } finally {
      job.current = null
      if (!task.signal.aborted) prepare(false)
    }
  }
  return (
    <div className="transfer-proof-copy">
      <button className="btn" disabled={busy} onClick={() => void save()}>
        <Download />
        {busy ? 'Checking…' : 'Reader ZIP'}
      </button>
      <small>
        {failed
          ? 'Unable to verify the files. Reload a complete build in a secure browser.'
          : 'Prompt and numbered lossless WebPs. Same pixels as the original PNGs, without answers.'}
      </small>
    </div>
  )
}

const stats = tally()
function TestSummary({ open }: { open: Jump }) {
  return (
    <section className="panel change-study">
      <header className="act-row">
        <div>
          <h2>When does Astra add value?</h2>
          <p>
            One rendered scene · Three package labels · {changes.presentations} independent model
            contexts
          </p>
        </div>
        <button className="btn" onClick={() => downloadJson(changes, 'Sightline-shelf-changes.json')}>
          <Download />
          All readings
        </button>
      </header>
      <div className="act-summary">
        <table>
          <caption>Correct answers across the three labels</caption>
          <thead>
            <tr>
              <th scope="col">Task</th>
              <th scope="col">Astra</th>
              <th scope="col">Local</th>
            </tr>
          </thead>
          <tbody>
            {stats.map(([key, s]) => (
              <tr key={key}>
                <th scope="row">{key}</th>
                <td>
                  {s.astra} / {s.n}
                </td>
                <td>{s.local === null ? '—' : s.local + ' / ' + s.n}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div>
          <h3>Use the local rule on this shelf</h3>
          <p>
            With a fixed camera and known colours, checking two patches of pixels was enough to find the
            final slot. Astra withheld one answer that the local rule got right. Both methods passed all
            six direction reversals with five views.
          </p>
          <button
            className="text-btn"
            onClick={() => open({ label: 'orange', route: 'AA', scenario: 'two' })}
          >
            Inspect the orange can <ArrowRight />
          </button>
          <h3>Leave missing evidence visible</h3>
          <p>
            In six examples the same pictures could describe a grip alone or a full removal and return.
            Both readers said unknown. The local rule needs a seated reference, so we skipped the
            two-picture direction task for it.
          </p>
          <a className="text-btn" href="#/actions?study=clip">
            Sample the movie yourself <ArrowRight />
          </a>
        </div>
      </div>
      <details>
        <summary>Calibration, animation and test limits</summary>
        <p>
          The player shows a compressed Berry clip. Slot outlines and phase names come from the
          animation. The study used lossless crops with neither overlay. A different GPT-6.3 Astra
          context in Codex read each ordered set once. The first answer counted. The local control used a
          preset camera, colour ranges and a moving template.
        </p>
        <p>
          Position requires both slots and the label. The placement suggestion uses the observed end
          label and slot only when both readers agree. The demo plan treats the original position as
          correct by default. An operator would need a separate, current plan. No stock or sales records
          are changed.
        </p>
        <p>
          The movies reuse one motion, reversed for B to A. Same-slot returns hold the can still outside
          the shelf before retracing the path. Grip and approach controls stop early. The hand follows a
          prescribed path. These cases share poses, lighting and geometry. Counts describe test cases in
          one scene. Performance on a new shelf is unmeasured.
        </p>
      </details>
    </section>
  )
}
