import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Box, CheckCircle2, Download, MapPin, TriangleAlert } from 'lucide-react'
import { explain } from './api'
import type { ActionRoute } from './Actions'
import { Notice, Spinner } from './kit'
import { validateCounts, type Comparable } from './comparison'
import { locate, type Mapping } from './domain'
import { downloadJson } from './portable'
import { photoShelfMap } from './photoShelf'
import { placedGlb } from './placedGlb'
import { ShelfOrbit } from './ShelfOrbit'
import { FixtureSetup } from './FixtureSetup'
import {
  placeCounts,
  readPlan,
  storePose,
  storeRecord,
  surfaceProbes,
  type Match,
  type FixturePlan,
  type PlacedSurvey,
} from './storePlan'
import plans from '../docs/fixture-plans.json'
import visits from '../docs/visits.json'
import './storeMap.css'

function ShowMap({ data: p, sample }: { data: PlacedSurvey; sample: boolean }) {
  const { report: r, faces, target, plan } = p
  const { fixture, revision, domain_id } = plan.location.lookup
  const shelf = plan.location.shelf!
  const model = photoShelfMap(r, shelf.width_m, shelf.height_m, 'file')
  if (plan.location.synthetic) model.synthetic = true
  const [selected, pick] = useState(target)
  const focus = faces.some((f) => f.id === selected) ? selected : target
  const sel = faces.findIndex((f) => f.id === focus)
  const item = r.zones[sel]
  const here = focus === target
  const [busy, wait] = useState(false)
  const [error, fail] = useState('')
  const live = useRef(false)
  useEffect(() => {
    live.current = true
    return () => {
      live.current = false
    }
  }, [])
  async function savePanel() {
    if (busy) return
    wait(true)
    fail('')
    try {
      const blob = await placedGlb(model, storePose(p))
      if (!live.current) return
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = 'sightline-placed-shelf.glb'
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(a.href), 5000)
    } catch (e) {
      if (live.current) fail(explain(e))
    } finally {
      if (live.current) wait(false)
    }
  }
  return (
    <>
      <div className="store-board">
        <section className="panel store-scene">
          <div className="store-scene-title">
            <strong>
              <MapPin />
              {fixture} · {revision}
            </strong>
            <span>
              {r.period!.display} · {r.period!.start.replace('T', ' ')}
            </span>
          </div>
          <ShelfOrbit shelf={model} pose={null} selected={focus} pick={pick} />
          <div className="store-summary">
            <span>{r.on_shelf} on shelf</span>
            <span>{r.off} outside</span>
            <span>{r.unknown} unknown</span>
            <b>{r.photos} photos</b>
          </div>
        </section>
        <aside className="panel store-info">
          <div className="store-label">
            <CheckCircle2 />
            Plan and survey agree
          </div>
          <div aria-live="polite">
            <h2>
              {focus}
              {item.name && ' · ' + item.name}
            </h2>
            <div className="store-reading">
              <strong>
                {item.count} / {r.photos}
              </strong>{' '}
              photos assigned here
            </div>
            <p>Zone centre in {domain_id}</p>
            <code className="store-point">
              {faces[sel].centre_m.map((a) => Number(a.toFixed(4))).join(', ')} m
            </code>
          </div>
          <div className="store-callout">
            {here ? (
              <p>
                {sample
                  ? r.method === 'manual'
                    ? 'Astra left seven photos unresolved. Zero assignments cannot establish that the product went unnoticed.'
                    : p.target === 'A1'
                      ? 'Gaze-LLE counted one photo here. It picked photo 6 and missed the actual scripted look in photo 7.'
                      : 'The product moves 48 cm left in the second layout. Switch days to follow its destination.'
                  : 'The product location falls in this zone. The count covers the whole zone. It cannot identify an individual product.'}
              </p>
            ) : (
              <p>This is a different zone. The product position belongs to {target}.</p>
            )}
            {!here ? (
              <button className="text-btn" onClick={() => pick(target)}>
                Back to {target}
                <ArrowRight />
              </button>
            ) : (
              sample && (
                <a
                  className="text-btn"
                  href={
                    '#/photos/compare?example=move&trace=' +
                    (target === 'A2' ? 'first' : 'moved') +
                    '&reader=' +
                    r.method
                  }
                >
                  Trace the photo counts <ArrowRight />
                </a>
              )
            )}
          </div>
          <div className="store-actions">
            <button className="btn primary" onClick={() => void savePanel()} disabled={busy}>
              {busy ? (
                <Spinner label="Building…" />
              ) : (
                <>
                  <Box />
                  Placed GLB
                </>
              )}
            </button>
            <button
              className="btn"
              onClick={() => downloadJson(storeRecord(p), 'sightline-domain-photos.json')}
            >
              <Download />
              Map JSON
            </button>
          </div>
          {error && <Notice tone="error">{error}</Notice>}
        </aside>
      </div>
      <section className="panel store-details">
        <div>
          <h3>{sample ? 'Illustrative store coordinates' : 'Operator-supplied placement'}</h3>
          <p>
            {sample
              ? 'The app places actual saved counts from two synthetic surveys. Coordinates, product codes and dates are examples.'
              : 'File contents and physical location are unverified. A matching setup cannot detect a copied plan or a moved camera.'}{' '}
            No store service is connected.
          </p>
        </div>
        <details>
          <summary>What leaves this tab?</summary>
          <p>
            The GLB and Map JSON include domain, fixture, revision, zone geometry and aggregate counts.
            They omit pictures, observation times, individual answers, product codes and zone names. The
            map marks the lookup zone. Small counts and store coordinates may still be sensitive.
          </p>
          <p>
            The GLB parent places the panel in metres with a column-major matrix. Open it in a glTF
            viewer. The map lists the four corners of each zone and its centre. Both use the survey’s
            right-handed frame.
          </p>
        </details>
        <details>
          <summary>Check the surface coordinates</summary>
          <p>
            The probe file contains a test ray per zone. Each starts 24 cm from the shelf face and points
            back to its centre. Check the nearest intersection in an independently supplied mesh. These
            are geometry tests. They represent no shopper, camera or robot path.
          </p>
          <button
            className="text-btn"
            onClick={() => downloadJson(surfaceProbes(p), 'sightline-surface-probes.json')}
          >
            <Download />
            Surface probes JSON
          </button>
        </details>
      </section>
    </>
  )
}

function Outcome({
  plan,
  counts,
  sample,
  fix,
}: {
  plan: FixturePlan
  counts: Comparable
  sample: boolean
  fix?: () => void
}) {
  const result: Match = useMemo(() => placeCounts(plan, counts), [plan, counts])
  if (!result.ok)
    return (
      <section className="panel store-stop" role="status">
        <div>
          <TriangleAlert />
          <h2>Map withheld</h2>
        </div>
        <p>
          {plan.location.lookup.revision} expects “{plan.window.display}” on {plan.window.view}. The
          report uses “{counts.period.display}” on {counts.period.view}.
        </p>
        <ul>
          {result.issues.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
        <p>
          {sample
            ? 'The same camera saw the same shelf. Blood orange now occupies A1. Applying yesterday’s plan would attach today’s count to the wrong product.'
            : 'Check the original display record and survey before trying a different file.'}
        </p>
        {fix && (
          <button className="btn primary" onClick={fix}>
            Use the June 2 plan <ArrowRight />
          </button>
        )}
      </section>
    )
  return <ShowMap data={result.placed} sample={sample} />
}

function YourMap({ initial }: { initial?: Mapping }) {
  const [plan, setPlan] = useState<FixturePlan>()
  const [counts, setCounts] = useState<Comparable>()
  return (
    <>
      <FixtureSetup {...{ initial, plan, setPlan, counts, setCounts }} />
      {plan && counts && <Outcome {...{ plan, counts }} sample={false} />}
    </>
  )
}

function Sample({
  test,
  reader,
  update,
}: {
  test: string
  reader: string
  update: (params: { layout?: string; reader?: string }) => void
}) {
  const choose = (layout: string) => update({ layout })
  const select = (choice: string) => update({ reader: choice })
  const planIndex = test === 'moved' ? 1 : 0
  const reportIndex = (reader === 'gaze' ? 2 : 0) + (test === 'first' ? 0 : 1)
  const plan = useMemo(() => readPlan(plans[planIndex]), [planIndex])
  const counts = useMemo(() => validateCounts(visits.reports[reportIndex].report), [reportIndex])
  return (
    <>
      <div className="store-choose">
        <div>
          <h2>Blood orange moved one slot left</h2>
          <p>Two six-cell layouts · Synthetic photos · Fictional dates</p>
        </div>
        <div className="store-filters">
          <div className="switcher" role="group" aria-label="Survey reader">
            <button aria-pressed={reader === 'gaze'} onClick={() => select('gaze')}>
              Gaze-LLE
            </button>
            <button aria-pressed={reader === 'manual'} onClick={() => select('manual')}>
              Astra · Codex
            </button>
          </div>
          <select aria-label="Survey and plan" value={test} onChange={(e) => choose(e.target.value)}>
            <option value="first">June 1 · Original</option>
            <option value="moved">June 2 · Moved</option>
            <option value="stale">June 2 · Old plan</option>
          </select>
        </div>
      </div>
      <Outcome key={test + reader} plan={plan} counts={counts} sample fix={() => choose('moved')} />
      <details className="panel store-example">
        <summary>Reproduce this with files</summary>
        <p>
          Save the fixture plan and count report below. Choose Your survey, open the plan and check that
          the setup matches this example. Load the counts. Then try the June 1 plan with June 2 counts.
          Plan files contain a product position and survey details. Count files include labels, camera
          marks and times.
        </p>
        <div className="inline wrap">
          <button
            className="btn"
            onClick={() =>
              downloadJson(plan, 'sightline-plan-' + plan.location.lookup.revision + '.json')
            }
          >
            <Download />
            Example plan
          </button>
          <button
            className="btn"
            onClick={() => downloadJson(counts, 'sightline-counts-' + counts.period.display + '.json')}
          >
            <Download />
            Example counts
          </button>
        </div>
      </details>
    </>
  )
}

export function StoreMap({
  initial,
  back,
  query,
  replaceView,
}: ActionRoute & { initial?: Mapping; back: string }) {
  const own = query.get('source') === 'file'
  const chosen = query.get('layout')
  const test = chosen === 'first' || chosen === 'stale' ? chosen : 'moved'
  const reader = query.get('reader') === 'manual' ? 'manual' : 'gaze'
  function update(params: { layout?: string; reader?: string; source?: string }) {
    const target = new URLSearchParams(back.split('?')[1])
    target.set('survey', '1')
    target.set('layout', params.layout ?? test)
    target.set('reader', params.reader ?? reader)
    if (params.source === 'file') target.set('source', 'file')
    replaceView(target.toString())
  }
  const choose = (local: boolean) => update({ source: local ? 'file' : 'sample' })
  return (
    <>
      <div className="act-row store-nav">
        <a href={back} className="text-btn">
          <ArrowLeft />
          Map a product
        </a>
        <div className="switcher" role="group" aria-label="Survey source">
          <button aria-pressed={!own} onClick={() => choose(false)}>
            Moved product
          </button>
          <button aria-pressed={own} onClick={() => choose(true)}>
            Your survey
          </button>
        </div>
      </div>
      {own ? (
        <YourMap initial={initial && locate(initial).zone ? initial : undefined} />
      ) : (
        <Sample {...{ test, reader, update }} />
      )}
    </>
  )
}
