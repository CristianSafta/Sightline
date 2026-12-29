import { useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Box,
  CheckCircle2,
  Download,
  FileUp,
  MapPin,
  ScanLine,
  TriangleAlert,
} from 'lucide-react'
import type { ActionRoute } from './Actions'
import { explain } from './api'
import { downloadJson } from './portable'
import { Notice, Spinner } from './kit'
import {
  locate,
  maxLookupBytes,
  readMapJson,
  reasons,
  validate,
  type LocationResult,
  type Mapping,
} from './domain'
import { DomainPhoto, ImportedShelf } from './DomainCamera'
import { PortalAudit } from './PortalAudit'
import { RobotStudy } from './RobotStudy'
import { StoreMap } from './StoreMap'
import {
  situations,
  parseDomain,
  domainUrl,
  exampleLookup,
  type Product,
  type Situation,
} from './domainExamples'
import proof from '../docs/domain-proof.json'
import batch from '../docs/batch-replay.json'
import './domain.css'

const source =
  'https://github.com/aukilabs/auki_robotics_cactus_search/blob/ada5deaa13f93bcfbe7e6c0d3dc1ed1ff1e793b3/python/cactus_search/api_client.py#L82-L156'
const navDocs =
  'https://github.com/aukilabs/auki_robotics_map_utils/blob/aeae71da614171449efa90d38caa840d9330f7f6/README.md#L93-L104'
function meters(x: number | undefined) {
  return x === undefined ? '—' : Number(x.toFixed(4)).toString()
}
function Insight({ result: r }: { result: LocationResult }) {
  if (r.decision === 'witness')
    return (
      <>
        <b>Four corners still align.</b> The round marker is a test point 24 cm into the aisle. The
        square puts it behind the display. Their projections are{' '}
        {Math.round(proof.points[4].flip_error_px)} pixels apart.
      </>
    )
  if (r.decision === 'incomplete')
    return (
      <>
        The response has X and Z but no Y. A client that fills missing values with zero would put the
        product at floor height.
      </>
    )
  if (r.decision === 'binding')
    return (
      <>
        The position comes from revision r6. The measured shelf uses r7. Confirm which plan is active
        before joining them.
      </>
    )
  if (r.decision === 'boundary')
    return (
      <>The orange dot sits 10 mm from the divider. The 15 mm margin crosses both rows. Neither wins.</>
    )
  if (!r.zone)
    return (
      <>
        The robot can stop at the same place to inspect both rows. Only the original product location can
        resolve the height here.
      </>
    )
  return (
    <>
      The target is in <strong>{r.zone}</strong>. Switch products to move the point by 38 cm. The robot’s
      floor destination stays fixed.
    </>
  )
}
function Numbers({ data, result, demo }: { data: Mapping; result: LocationResult; demo: boolean }) {
  const q = data.lookup,
    nav = q.on_navmesh
  const raw = Object.hasOwn(data.positions, q.sku) ? data.positions[q.sku] : null
  const selected = result.zone
  const history = demo && selected ? batch.report.zones.find((z) => z.id === selected) : undefined
  const name = !selected ? 'Check required' : 'Zone ' + selected
  return (
    <aside className="panel domain-decision">
      <div className="domain-label">
        <Box />
        {q.fixture} · {q.revision}
      </div>
      <div className="domain-verdict" data-ready={!!selected} aria-live="polite" aria-atomic="true">
        <h2>
          {selected ? <CheckCircle2 /> : <TriangleAlert />}
          {name}
        </h2>
        <p>{reasons[result.decision]}</p>
      </div>
      <dl>
        <div>
          <dt>Product SKU</dt>
          <dd>{q.sku}</dd>
        </div>
        <div>
          <dt>Product X, Y, Z</dt>
          <dd>
            {raw ? (
              <>
                {meters(raw.x)}, <strong>{meters(raw.y)}</strong>, {meters(raw.z)} m
              </>
            ) : (
              'Missing'
            )}
          </dd>
        </div>
        <div>
          <dt>Robot stop X, Z</dt>
          <dd>{nav ? meters(nav.x) + ', ' + meters(nav.z) + ' m' : 'Not supplied'}</dd>
        </div>
        <div>
          <dt>Shelf X, Y, Z</dt>
          <dd>{result.shelf_m ? result.shelf_m.map(meters).join(', ') + ' m' : 'Withheld'}</dd>
        </div>
        <div>
          <dt>Margin</dt>
          <dd>{meters(result.margin_m * 1000)} mm</dd>
        </div>
      </dl>
      {history && (
        <div className="domain-history">
          <p>
            <b>Astra · Two-row example</b>
            <br />
            {history.count} of {batch.report.photos} photos mapped to this row. No individual product was
            identified.
          </p>
          <a
            className="text-btn"
            href={history.count ? '#/photos/sample?group=A1&photo=1' : '#/photos/sample?photo=4'}
          >
            {history.count ? 'See those photos' : 'Why zero?'} <ArrowRight />
          </a>
        </div>
      )}
      <button className="btn" onClick={() => downloadJson(result, 'sightline-location-result.json')}>
        <Download />
        Save result JSON
      </button>
    </aside>
  )
}
function Audit() {
  const qr = proof.runs.qr
  return (
    <details className="panel domain-audit">
      <summary>How the example was checked</summary>
      <div className="domain-readout">
        <div>
          <strong>{qr.max_projection_error_px.toFixed(2)} px</strong>
          <p>Largest projection difference from the render camera</p>
        </div>
        <div>
          <strong>{qr.max_domain_error_mm.toFixed(2)} mm</strong>
          <p>Largest distance from a known 3D point</p>
        </div>
        <div>
          <strong>{(qr.min_missing_conversion_error_mm / 1000).toFixed(2)} m</strong>
          <p>Smallest error after skipping the camera axis conversion</p>
        </div>
      </div>
      <p>
        The sample image is from the eight-photo study. Auki PnP Lab fits the camera in this browser
        using the corners found by QR Lab. The two points are invented product locations, one per row.
        They do not identify the object a shopper looked at.
      </p>
      <p>
        OpenCV used the exact projected corners of a simulated 16 cm marker. Replacing them with corners
        read from a rendered label raised the worst error from 0.60 to 1.79 mm. Two of 64 variations
        missed by over a metre. No store or robot is connected.
      </p>
      <div className="act-row">
        <a href="#/photos/sample?study=scale" className="text-btn">
          Test a scale error <ArrowRight />
        </a>
        <button className="text-btn" onClick={() => downloadJson(proof, 'sightline-domain-proof.json')}>
          <Download />
          Five-point check
        </button>
      </div>
    </details>
  )
}
function DataNotes() {
  return (
    <details className="panel domain-audit">
      <summary>Use a saved position response</summary>
      <p>
        Download an example input. It contains a Sightline survey and lookup context, plus a raw product
        position map in the{' '}
        <a href={source} target="_blank" rel="noreferrer" className="text-btn">
          Cactus client format
        </a>
        . Replace both the measured display and the lookup before opening your file. Include no
        credentials. Use non-personal identifiers.
      </p>
      <p>
        Declare a right-handed domain measured in metres. Supply the display corners from top left
        clockwise and an independently measured point at least 10 cm toward the aisle. Use shelf
        coordinates starting at the lower left with X right, Y up and Z toward you. Only use a position
        measured at the front of the display. Leave its reference unknown if unsure.
      </p>
      <p>
        Use the original SKU-keyed response, before a client substitutes zeros for missing axes. The
        optional{' '}
        <a href={navDocs} target="_blank" rel="noreferrer" className="text-btn">
          navigation point
        </a>{' '}
        is for context. The calculation never uses it. A fixture name, revision, domain ID and
        measurement margin must be supplied independently. A retail SKU may differ from a barcode.
      </p>
      <p>
        Files up to 128 KiB stay in this tab. No authentication or live plan check occurs. A result
        export includes IDs, the selected product position and the shelf decision. It excludes other
        products, photos, robot instructions and customer observations.
      </p>
    </details>
  )
}
export function DomainStudy({ query, replaceView }: ActionRoute) {
  const { sku, situation } = parseDomain(query)
  const [file, show] = useState<Mapping>()
  const [busy, wait] = useState(false)
  const [error, fail] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const trial = exampleLookup(sku, situation)
  const data = file ?? trial
  const result = locate(data)
  function reveal() {
    requestAnimationFrame(() => {
      const node = stage.current
      if (!node) return
      node.focus({ preventScroll: true })
      if (innerWidth <= 900 || node.getBoundingClientRect().top < 0)
        node.scrollIntoView({ block: 'start' })
    })
  }
  function choose(next: Product, kind: Situation) {
    show(undefined)
    fail('')
    replaceView(domainUrl(next, kind))
    reveal()
  }
  async function load(f: File) {
    if (busy) return
    wait(true)
    fail('')
    try {
      if (f.size > maxLookupBytes) throw Error('Choose a location JSON up to 128 KiB.')
      const next = validate(readMapJson(new Uint8Array(await f.arrayBuffer())))
      show(next)
      reveal()
    } catch (e) {
      fail('File not opened. ' + explain(e))
    } finally {
      wait(false)
    }
  }
  const address = '#/actions?study=location'
  const link = '#/actions?' + domainUrl(sku, situation)
  if (query.get('lab') === 'robot') return <RobotStudy back={link + '&lab=1'} />
  if (query.get('lab') === '1') return <PortalAudit back={link} />
  if (query.get('survey') === '1')
    return <StoreMap back={link} initial={file} {...{ query, replaceView }} />
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href={address}>
          <ArrowLeft />
          Identify a fixture
        </a>
        {(!file || result.zone) && (
          <a className="text-btn" href={link + '&survey=1' + (file ? '&source=file' : '')}>
            Place survey counts <ArrowRight />
          </a>
        )}
        {!file && (
          <a className="text-btn domain-proof-link" href={link + '&lab=1'}>
            Why a marker missed by a metre <ArrowRight />
          </a>
        )}
      </div>
      <div className="domain-stage" ref={stage} tabIndex={-1}>
        <div className="domain-head">
          <div>
            <h2>{file ? 'Check a saved product position' : 'Two shelf heights, one robot stop'}</h2>
            <p>
              {file
                ? 'Local file · ' +
                  (file.synthetic ? 'Marked synthetic' : 'Unverified') +
                  ' · ' +
                  data.lookup.domain_id
                : 'Simulated Cactus lookup · Auki QR Lab corners · PnP Lab runs in this browser'}
            </p>
          </div>
          {file ? (
            <button className="btn" disabled={busy} onClick={() => choose(sku, situation)}>
              Close file
            </button>
          ) : (
            <div className="domain-tools">
              <button
                className="btn domain-flip"
                disabled={busy}
                onClick={() => choose(sku, situation === 'mirror' ? 'valid' : 'mirror')}
              >
                <ScanLine />
                {situation === 'mirror' ? 'Restore measured depth' : 'Reverse depth'}
              </button>
              <div className="switcher" role="group" aria-label="Example product">
                {(['top', 'bottom'] as const).map((k) => (
                  <button
                    key={k}
                    disabled={busy}
                    aria-pressed={sku === k}
                    onClick={() => choose(k, situation)}
                  >
                    {k === 'top' ? 'Upper pack' : 'Lower pack'}
                  </button>
                ))}
              </div>
              <select
                aria-label="Location test"
                disabled={busy}
                value={situation}
                onChange={(e) => choose(sku, e.target.value as Situation)}
              >
                {Object.entries(situations).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
        <div className="domain-main">
          <figure className="panel domain-display">
            {file ? <ImportedShelf {...{ data, result }} /> : <DomainPhoto result={result} />}
            <figcaption aria-live="polite">
              <MapPin />
              <p>
                {file ? (
                  <>
                    Grid diagram ·{' '}
                    {result.zone
                      ? 'A point from the file maps to ' + result.zone + '.'
                      : 'No zone assigned.'}{' '}
                    Check that the physical fixture matches this record.
                  </>
                ) : (
                  <Insight result={result} />
                )}
              </p>
            </figcaption>
          </figure>
          <Numbers {...{ data, result }} demo={!file} />
        </div>
      </div>
      {error && (
        <Notice tone="error" bringIntoView>
          {error} The previous view is still on screen.
        </Notice>
      )}
      <div className="domain-trace act-row">
        {file ? (
          <span className="tiny">Tab only · No upload</span>
        ) : (
          <a className="text-btn" href="#/actions?study=inspection&guide=1">
            Review a shelf visit <ArrowRight />
          </a>
        )}
        <div className="domain-files">
          {!file && (
            <a className="text-btn" href="#/actions?study=packs">
              Check a pack <ArrowRight />
            </a>
          )}
          <button
            className="btn"
            onClick={() =>
              downloadJson(file ? exampleLookup('top', 'valid') : trial, 'sightline-location-input.json')
            }
          >
            <Download />
            Example input
          </button>
          <input
            ref={input}
            hidden
            type="file"
            accept="application/json,.json"
            disabled={busy}
            aria-label="Location JSON file"
            onChange={(e) => {
              const f = e.currentTarget.files?.[0]
              e.currentTarget.value = ''
              if (f) void load(f)
            }}
          />
          <button className="btn" disabled={busy} onClick={() => input.current?.click()}>
            {busy ? (
              <Spinner label="Checking…" />
            ) : (
              <>
                <FileUp />
                Open location JSON
              </>
            )}
          </button>
        </div>
      </div>
      {!file && <Audit />}
      <DataNotes />
    </>
  )
}
