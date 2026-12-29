import { useRef, useState, type FormEvent } from 'react'
import { Check, Download, FileUp, RotateCcw } from 'lucide-react'
import { explain } from './api'
import { readCounts, type Comparable } from './comparison'
import { locate, maxLookupBytes, readMapJson, reasons, validate, type Mapping } from './domain'
import { readGrid, type ShelfGrid } from './shelfGrid'
import { createPlan, readPlan, type FixturePlan } from './storePlan'
import { Notice, Spinner } from './kit'
import { downloadJson } from './portable'

type Props = {
  initial?: Mapping
  plan?: FixturePlan
  setPlan: (p?: FixturePlan) => void
  counts?: Comparable
  setCounts: (c?: Comparable) => void
}
function Pick({
  title,
  accept,
  disabled,
  ready,
}: {
  title: string
  accept: (f: File) => void
  disabled: boolean
  ready?: boolean
}) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <>
      <button
        type="button"
        disabled={disabled}
        className={'btn' + (ready ? '' : ' primary')}
        onClick={() => ref.current?.click()}
      >
        {ready ? <Check /> : <FileUp />}
        {title}
      </button>
      <input
        type="file"
        aria-label={title + ' file'}
        hidden
        ref={ref}
        accept=".json,application/json"
        disabled={disabled}
        onChange={(e) => {
          const file = e.currentTarget.files?.[0]
          e.currentTarget.value = ''
          if (file) accept(file)
        }}
      />
    </>
  )
}
async function raw(f: File) {
  if (f.size > maxLookupBytes) throw Error('Use a JSON file up to 128 KiB.')
  return readMapJson(new Uint8Array(await f.arrayBuffer()))
}

export function FixtureSetup({ initial, plan, setPlan, counts, setCounts }: Props) {
  const [location, setLocation] = useState<Mapping | undefined>(initial)
  const [grid, setGrid] = useState<ShelfGrid>()
  const [error, fail] = useState('')
  const [busy, wait] = useState(false)
  const [start, begin] = useState('')
  const [end, finish] = useState('')
  const [view, name] = useState('')
  const [display, layout] = useState('')
  const [label, caption] = useState('')
  const [declared, confirm] = useState(false)
  const target = location && locate(location)
  const agree =
    !!location &&
    !!target?.zone &&
    !!grid &&
    grid.rows === location.shelf?.rows &&
    grid.cols === location.shelf.columns
  async function load(action: () => Promise<void>) {
    if (busy) return
    wait(true)
    fail('')
    try {
      await action()
    } catch (e) {
      fail(explain(e))
    } finally {
      wait(false)
    }
  }
  function reset() {
    fail('')
    setCounts()
    setPlan()
    confirm(false)
  }
  function apply(e: FormEvent) {
    e.preventDefault()
    if (busy || !location || !grid || !agree) return
    fail('')
    try {
      setPlan(createPlan(location, grid, { start, end, view, display }, label))
    } catch (e) {
      fail(explain(e))
    }
  }
  return (
    <section className="panel store-setup">
      {plan ? (
        <div className="store-plan">
          <div className="store-setup-row">
            <div>
              <h3>
                {plan.location.lookup.fixture} · {plan.location.lookup.revision}
              </h3>
              <p>
                {plan.location.lookup.domain_id} · {plan.window.view} · {plan.window.display}
              </p>
              <p>
                {plan.window.start.replace('T', ' ')} to {plan.window.end.replace('T', ' ')} · Store time
              </p>
            </div>
            <div className="inline wrap">
              <button className="btn" onClick={() => downloadJson(plan, 'sightline-fixture-plan.json')}>
                <Download />
                Save plan
              </button>
              <button disabled={busy} className="btn" onClick={reset}>
                <RotateCcw />
                Change plan
              </button>
            </div>
          </div>
          <p>
            {plan.location.lookup.sku} maps to {locate(plan.location).zone} ·{' '}
            {plan.zone_name || 'Unnamed cell'} · {plan.grid.rows} × {plan.grid.cols} grid on{' '}
            {plan.grid.width} × {plan.grid.height} photos
          </p>
          <div className="store-setup-row">
            <label className="store-confirm">
              <input
                type="checkbox"
                checked={declared}
                disabled={busy}
                onChange={(e) => {
                  confirm(e.target.checked)
                  setCounts()
                  fail('')
                }}
              />
              <span>I checked the physical display, camera grid and active plan together.</span>
            </label>
            <Pick
              title="Open Counts JSON"
              disabled={busy || !declared}
              ready={!!counts}
              accept={(f) =>
                void load(async () => {
                  setCounts()
                  setCounts(await readCounts(f))
                })
              }
            />
          </div>
          {!counts && (
            <p>
              Use a photo survey saved with shelf setup and times. The plan is a declaration. Sightline
              cannot verify which store took a photo.
            </p>
          )}
        </div>
      ) : (
        <>
          <div className="store-setup-row">
            <div>
              <h3>Set the expected display before opening counts</h3>
              <p>
                Start from an independent shelf survey and the camera’s saved Grid JSON, or open a plan
                you already prepared.
              </p>
            </div>
            <Pick
              title="Open fixture plan"
              disabled={busy}
              ready
              accept={(f) =>
                void load(async () => {
                  setPlan(readPlan(await raw(f)))
                })
              }
            />
          </div>
          <form onSubmit={apply}>
            <div className="store-inputs">
              <div>
                <Pick
                  title="Location JSON"
                  disabled={busy}
                  ready={!!target?.zone}
                  accept={(f) =>
                    void load(async () => {
                      setLocation(undefined)
                      const v = validate(await raw(f))
                      const where = locate(v)
                      if (!where.zone) throw Error('No assignment. ' + reasons[where.decision])
                      setLocation(v)
                    })
                  }
                />
                <p>
                  {target?.zone && location
                    ? location.lookup.fixture +
                      ' · ' +
                      location.lookup.revision +
                      ' · ' +
                      location.lookup.sku +
                      ' → ' +
                      target.zone
                    : 'Measured display and product position'}
                </p>
              </div>
              <div>
                <Pick
                  title="Grid JSON"
                  disabled={busy}
                  ready={!!grid}
                  accept={(f) =>
                    void load(async () => {
                      setGrid(undefined)
                      setGrid(await readGrid(f))
                    })
                  }
                />
                <p>
                  {grid
                    ? grid.width +
                      ' × ' +
                      grid.height +
                      ' px · ' +
                      grid.rows +
                      ' × ' +
                      grid.cols +
                      ' cells'
                    : 'Save this grid in New photo survey'}
                </p>
              </div>
            </div>
            {grid && target?.zone && !agree && (
              <Notice tone="warn">
                The camera grid and measured display need the same number of rows and columns.
              </Notice>
            )}
            {agree && (
              <div className="store-inputs">
                <label>
                  Fixed view
                  <input
                    value={view}
                    onChange={(e) => name(e.target.value)}
                    required
                    maxLength={60}
                    placeholder="Camera and bay name"
                  />
                </label>
                <label>
                  Product layout
                  <input
                    value={display}
                    onChange={(e) => layout(e.target.value)}
                    required
                    maxLength={60}
                    placeholder="Layout name in the survey"
                  />
                </label>
                <label>
                  Plan active from
                  <input
                    type="datetime-local"
                    value={start}
                    onChange={(e) => begin(e.target.value)}
                    required
                  />
                </label>
                <label>
                  Plan active until
                  <input
                    type="datetime-local"
                    value={end}
                    onChange={(e) => finish(e.target.value)}
                    required
                  />
                </label>
                <label>
                  Expected name of {target?.zone}
                  <input
                    value={label}
                    onChange={(e) => caption(e.target.value)}
                    placeholder="Leave empty for an unnamed cell"
                    maxLength={40}
                  />
                </label>
                <p>
                  Use the exact names from setup and the store’s local clock. The entire survey must fall
                  inside this interval. Give each revision a distinct layout name.
                </p>
              </div>
            )}
            <div className="store-setup-row">
              <p>
                All files stay in this tab. The plan retains one SKU, its location, your survey geometry,
                names and dates. Use non-personal identifiers.
              </p>
              <button className="btn primary" disabled={!agree || busy} type="submit">
                Use this plan
              </button>
            </div>
          </form>
        </>
      )}
      {busy && <Spinner label="Checking file…" />}
      {error && (
        <Notice bringIntoView tone="error">
          {error}
        </Notice>
      )}
    </section>
  )
}
