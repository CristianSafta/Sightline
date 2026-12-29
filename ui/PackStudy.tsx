import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Download, FolderOpen, MapPin, Plus, RotateCcw } from 'lucide-react'
import { explain } from './api'
import { Confirm, Notice, Spinner } from './kit'
import { downloadJson } from './portable'
import { incident } from './inspections'
import { checked } from './verifiedMedia'
import { useDraftGuard } from './useDraftGuard'
import { practiceVisit, receipt, readVisit, summary, type PackVisit } from './packCheck'
import { PackSetup } from './PackSetup'
import scans from '../docs/barcode-results.json'
import { messages, PackScanner } from './PackScanner'
import './packCheck.css'

const methods = { sample: 'Sample label', entry: 'Entered', photo: 'Photo', unreadable: 'Unreadable' }
function Aside() {
  const [url, show] = useState('')
  const [error, fail] = useState('')
  useEffect(() => {
    const abort = new AbortController()
    let file = ''
    checked(incident.initial[1], abort.signal)
      .then((blob) => {
        if (abort.signal.aborted) return
        file = URL.createObjectURL(blob)
        show(file)
      })
      .catch((e) => {
        if (!abort.signal.aborted) fail(explain(e))
      })
    return () => {
      abort.abort()
      if (file) URL.revokeObjectURL(file)
    }
  }, [])
  return (
    <figure className="panel pack-photo">
      <div>
        {error ? (
          <Notice tone="error">{error}</Notice>
        ) : url ? (
          <img src={url} alt="A red Pulp can stands in the lower opening of a rendered cooler." />
        ) : (
          <Spinner label="Checking example…" />
        )}
      </div>
      <figcaption>
        <h3>What’s in slot B?</h3>
        <p>
          In this render, Astra and a colour rule both saw Berry in B. Try an independent check with a
          fictional label for the can and a plan for this exercise.
        </p>
      </figcaption>
    </figure>
  )
}
function Past({ v }: { v: PackVisit }) {
  return (
    <section className="panel pack-stack">
      <div>
        <h2>Reading history</h2>
        <p>Device time in UTC · Latest first. A second code on the same slot keeps the conflict open.</p>
      </div>
      <div className="pack-log">
        {v.checks
          .map(({ slot, recorded, source, observed }, i) => (
            <div key={i}>
              <b>
                {i + 1} · {slot}
              </b>
              <span>{methods[source]}</span>
              <span className="mono">{observed ?? '—'}</span>
              <time dateTime={recorded}>{recorded.slice(0, 19).replace('T', ' ')}</time>
            </div>
          ))
          .reverse()}
      </div>
    </section>
  )
}
export function PackStudy() {
  const [v, visit] = useState<PackVisit | undefined>(practiceVisit)
  const [current, select] = useState(0)
  const [loaded, origin] = useState(false)
  const [pending, lock] = useState(false)
  const [serial, restart] = useState(0)
  const [dirty, mark] = useState(false)
  const [error, fail] = useState('')
  const [busy, wait] = useState(false)
  const [resume, ask] = useState<() => void>()
  const input = useRef<HTMLInputElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const protect = !!(!v?.practice && (dirty || pending))
  const needsConfirmation = useRef(protect)
  useLayoutEffect(() => {
    needsConfirmation.current = protect
  }, [protect])
  useDraftGuard(protect, (next) => ask(() => next))
  const guard = (next: () => void) => (needsConfirmation.current ? ask(() => next) : next())
  const pos = (n: number) => {
    select(n)
    lock(false)
    requestAnimationFrame(() => {
      const area = stage.current
      if (!area) return
      area.focus({ preventScroll: true })
      const top = area.getBoundingClientRect().top
      if (top < 0 || top > innerHeight / 2) area.scrollIntoView({ block: 'start' })
    })
  }
  const start = (data?: PackVisit, source: 'new' | 'draft' | 'file' = 'new') => {
    mark(source === 'draft')
    origin(source === 'file')
    fail('')
    restart((s) => s + 1)
    visit(data)
    pos(Math.max(0, data?.plan.slots.findIndex((s) => !data.checks.some((c) => c.slot === s.id)) ?? 0))
  }
  async function open(file: File) {
    if (busy || pending) return
    wait(true)
    fail('')
    try {
      const data = await readVisit(file)
      guard(() => start(data, 'file'))
    } catch (e) {
      fail(explain(e))
    } finally {
      wait(false)
    }
  }
  function save() {
    if (!v) return
    downloadJson(receipt(v), v.practice ? 'sightline-pack-practice.json' : 'sightline-pack-check.json')
    mark(false)
  }
  const slots = v?.plan.slots.map((s) => summary(v, s.id)) ?? []
  const next = slots.findIndex((s, i) => s.state === 'pending' && i !== current)
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href="#/actions?study=products&n=14">
          <ArrowLeft />
          Compare products
        </a>
        <a className="text-btn" href="#/actions?study=inspection">
          Review a visit <ArrowRight />
        </a>
      </div>
      <div className="act-row pack-top">
        <h2>Check a pack</h2>
        <div className="pack-buttons">
          <div className="switcher" role="group" aria-label="Pack check mode">
            <button
              disabled={busy}
              aria-pressed={!!v?.practice}
              onClick={() => !v?.practice && guard(() => start(practiceVisit()))}
            >
              Practice
            </button>
            <button disabled={busy} aria-pressed={!v?.practice} onClick={() => v?.practice && start()}>
              Your shelf
            </button>
          </div>
          <input
            ref={input}
            disabled={busy || pending}
            aria-label="Open pack check"
            type="file"
            accept=".json,application/json"
            hidden
            onChange={(e) => {
              const f = e.currentTarget.files?.[0]
              e.currentTarget.value = ''
              if (f) void open(f)
            }}
          />
          <button className="btn" disabled={busy || pending} onClick={() => input.current?.click()}>
            {busy ? (
              <Spinner label="Opening…" />
            ) : (
              <>
                <FolderOpen />
                Open JSON
              </>
            )}
          </button>
          {v && (
            <button className="btn" disabled={pending || busy} onClick={save}>
              <Download />
              Save JSON
            </button>
          )}
          {v?.practice
            ? v.checks.length > 0 && (
                <button className="btn" disabled={busy} onClick={() => start(practiceVisit())}>
                  <RotateCcw />
                  Restart
                </button>
              )
            : v && (
                <button className="btn" disabled={busy} onClick={() => guard(() => start())}>
                  <Plus />
                  New list
                </button>
              )}
        </div>
      </div>
      {error && (
        <Notice tone="error" bringIntoView>
          {error}
        </Notice>
      )}
      {loaded && (
        <Notice>
          Opened a {v?.practice ? 'practice' : 'shelf'} file. Earlier readings and device times are
          unverified. Check the fixture and plan revision before continuing.
        </Notice>
      )}
      <div className="pack-stage" ref={stage} tabIndex={-1} inert={busy} aria-busy={busy}>
        {v ? (
          <div className={'pack-main' + (v.practice ? ' practice' : '')}>
            <PackScanner
              key={serial + ':' + current}
              v={v}
              s={v.plan.slots[current]}
              progress={lock}
              save={(data) => {
                visit(data)
                mark(true)
              }}
              next={next === -1 ? undefined : () => pos(next)}
            />
            {v.practice ? (
              <Aside />
            ) : (
              <div className="panel pack-stack pack-queue">
                <div>
                  <h2 className="inline">
                    <MapPin />
                    {v.plan.fixture}
                  </h2>
                  <p>
                    {v.plan.revision} · {slots.filter((s) => s.state === 'pending').length} unchecked of{' '}
                    {slots.length}
                  </p>
                </div>
                <div>
                  {slots.map(({ slot, state }, i) => (
                    <button
                      key={i}
                      disabled={busy || pending}
                      aria-current={i === current ? 'true' : undefined}
                      onClick={() => pos(i)}
                    >
                      <b>{slot}</b>
                      <span data-state={state}>{messages[state][0]}</span>
                    </button>
                  ))}
                </div>
                <p>
                  Confirm the slot at the fixture before reading a pack. This list uses the plan you
                  supplied. It cannot check for newer revisions.
                </p>
              </div>
            )}
          </div>
        ) : (
          <PackSetup
            key={serial}
            mark={() => mark(true)}
            progress={lock}
            begin={(plan) => start({ plan, practice: false, checks: [] }, 'draft')}
          />
        )}
      </div>
      {v && v.checks.length > 0 && <Past v={v} />}
      <p className="pack-notes">
        This tab holds the list until you leave. Save JSON to hand off the fixture, plan, any selected
        survey counts and confirmed readings. A code identifies a product type. It can’t establish
        placement, who touched it or what sold.
      </p>
      <details className="panel pack-study">
        <summary>How well did the reader work on real phone photos?</summary>
        <p>
          The reader matched {scans.all.six.hit} of {scans.all.labelled} labelled photos. Extra angles
          and contrast adjustments recovered {scans.all.gained} matches over a single pass and lost one
          when two codes came back. The single pass matched {scans.all.first.hit}.
        </p>
        <p>
          The two camera groups differed sharply. The reader matched {scans.one.six.hit} of{' '}
          {scans.one.labelled} in the first and {scans.two.six.hit} of {scans.two.labelled} in the
          second. It returned no single incorrect code on this test. A missed second label can still
          leave a plausible answer. Always confirm the digits.
        </p>
        <p>
          <a
            className="text-btn"
            href="https://artelab.dista.uninsubria.it/downloads/datasets/barcode/medium_barcode_1d/medium_barcode_1d.html"
            target="_blank"
            rel="noreferrer"
          >
            ArteLab Medium Barcode 1D
          </a>{' '}
          · Università degli Studi dell’Insubria ·{' '}
          <a
            className="text-btn"
            href="https://creativecommons.org/licenses/by/3.0/"
            target="_blank"
            rel="noreferrer"
          >
            CC BY 3.0
          </a>
          . We compared our readings to the supplied labels. Only {scans.all.distinct} distinct product
          codes. Three photos lacked a label. This test is separate from the product recognition study.
        </p>
      </details>
      {resume && (
        <Confirm
          title="Leave this pack check?"
          explain="Unsaved slots and readings will be lost. Cancel to finish and save your JSON first."
          action="Discard changes"
          onClose={() => ask(undefined)}
          onAccept={async () => resume()}
        />
      )}
    </>
  )
}
