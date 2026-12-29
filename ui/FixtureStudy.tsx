import { useRef, useState } from 'react'
import {
  ArrowDown,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  ScanLine,
  ShieldQuestion,
  Unlink,
} from 'lucide-react'
import type { ActionRoute } from './Actions'
import { downloadJson } from './portable'
import {
  adjacent,
  compare,
  connections,
  decisionNames,
  denotation,
  fixtures,
  pairFor,
  scenarios,
  type IdentityCase,
  type Pair,
} from './fixturePair'
import './fixtures.css'

const pairName = (p: Pair) => p.views.join(' → ')
const expression = {
  same: 'Both views carry the same sticker code. Treat this as a possible return to the same location. Check the assigned store and fixture IDs before combining results.',
  different:
    'The sticker codes differ. Keep the two observations separate even when all selection numbers and product labels agree.',
  unreadable:
    'At least one sticker could not be read. Verify the location or capture a fresh anchor before comparing observations.',
}
const availability = {
  same: 'Matching labels',
  different: 'Labels differ',
  none: 'No label on either side',
  one: 'Label on one side only',
}
const palette = [
  '#e58744',
  '#006a84',
  '#f0af43',
  '#7c66bd',
  '#2f7cd2',
  '#5d9f91',
  '#b34851',
  '#de6e82',
  '#37909e',
  '#72ac42',
  '#725b43',
  '#75809c',
]
function Diagram({ view }: { view: string }) {
  const slots = new Map(fixtures.views[view].boxes.map((b) => [b.slot, b.label]))
  return (
    <div className="fixture-schematic" aria-hidden="true">
      {fixtures.rows.map((row, i) => (
        <div key={i}>
          {row.map((k) => {
            const label = slots.get(k)
            return (
              <i
                key={k}
                data-missing={!label}
                style={{
                  background: label ? palette[Number(label.slice(1)) % palette.length] : undefined,
                }}
              ></i>
            )
          })}
        </div>
      ))}
    </div>
  )
}
function Challenge({ explore }: { explore: (p: Pair) => void }) {
  const [guess, answer] = useState<IdentityCase | null>(null)
  const revealed = guess !== null
  const choices = [
    ['V12', scenarios[0]],
    ['V06', scenarios[1]],
  ] as const
  return (
    <section className="panel fixture-challenge">
      <div className="act-row">
        <div>
          <h2>Which view belongs to the same machine?</h2>
          <p>V09 is the reference. Choose from the product labels and the aligned positions below.</p>
        </div>
        <span className="badge">HoloSelecta · Field photographs</span>
      </div>
      <div className="fixture-choices">
        <div className="fixture-source">
          <header>
            <h3>Reference · V09</h3>
          </header>
          <Diagram view="V09" />
          <div>
            <strong>{fixtures.views.V09.boxes.length} labelled positions</strong>
            <p>
              Each bar represents a product annotation. An outline means the label is missing. Colours
              help compare patterns.
            </p>
          </div>
        </div>
        {choices.map(([id, name]) => {
          const p = pairFor(name)
          const matches = p.shared - p.different_labels.length
          return (
            <div key={id} className="fixture-example" data-mark={revealed ? p.sticker : ''}>
              <header>
                <h3>View {id}</h3>
                {guess === id && <small>Your choice</small>}
              </header>
              <Diagram view={id} />
              <div>
                <strong>
                  {matches} of {p.shared} shared labels match
                </strong>
                <p>
                  {p.projected_nearest} slots aligned · {p.only_first.length + p.only_second.length}{' '}
                  missing on one side
                </p>
              </div>
              {revealed ? (
                <button className="text-btn" onClick={() => explore(p)}>
                  {id === 'V12' ? <Unlink /> : <Check />}
                  {id === 'V12' ? 'Different markings' : 'Matching markings'} <ArrowDown />
                </button>
              ) : (
                <button className="btn" onClick={() => answer(id)}>
                  Choose {id}
                  <ArrowRight />
                </button>
              )}
            </div>
          )
        })}
      </div>
      {!revealed ? (
        <div className="act-row">
          <button className="btn primary" onClick={() => answer('none')}>
            <ShieldQuestion />
            Need location evidence
          </button>
          <span className="tiny">Illustrated annotations · Product identities use aliases</span>
        </div>
      ) : (
        <div className="fixture-answer" role="status">
          <div>
            <h3>
              {guess === 'none'
                ? 'The product evidence is insufficient.'
                : guess === 'V06'
                  ? 'V06 is the stronger candidate.'
                  : 'The closest label match points to a different machine.'}
            </h3>
            <p>
              V06 and V09 share both a glass sticker and a separate equipment marking. V12 differs on
              both, despite matching every labelled position. Slot 44 has a visible pack in V06 that
              lacks an annotation. A missing annotation can hide stock.
            </p>
          </div>
          <button className="btn" onClick={() => answer(null)}>
            Try again
          </button>
        </div>
      )}
    </section>
  )
}

function Registration({ pair, aligned, focus }: { pair: Pair; aligned: boolean; focus: number }) {
  const points = connections(pair, aligned)
  const w = 450,
    h = 600
  const selected = points.find((k) => k.slot === focus)
  return (
    <figure className="fixture-visual">
      <svg
        role="img"
        aria-label={
          'Annotated shelf positions in ' +
          pairName(pair) +
          '. ' +
          (aligned ? 'After' : 'Before') +
          ' projecting the first view into the second.'
        }
        viewBox="-20 -16 490 632"
      >
        <defs>
          <pattern id="fixture-dots" width="22" height="22" patternUnits="userSpaceOnUse">
            <circle r="1.2" cx="6" cy="6" fill="#dce3f0" />
          </pattern>
        </defs>
        <rect x="0" y="0" width={w} height={h} fill="url(#fixture-dots)" rx={10} />
        {points.map((p) => (
          <line
            key={p.slot}
            x1={p.x * w}
            y1={p.y * h}
            x2={p.to.x * w}
            y2={p.to.y * h}
            stroke={p.correct ? '#65a39b' : '#c0792a'}
            opacity=".65"
            strokeWidth={p.slot === focus ? 3.8 : 1.65}
          />
        ))}
        {points.map((p) => (
          <g key={p.slot}>
            <circle
              cx={p.to.x * w}
              cy={p.to.y * h}
              r={8}
              fill="white"
              stroke="#10857a"
              strokeWidth={2.8}
            />
            <circle cx={p.x * w} cy={p.y * h} r={5.5} fill="#2354e7" stroke="white" strokeWidth="1.3" />
          </g>
        ))}
        {selected && (
          <g transform={`translate(${selected.to.x * w},${selected.to.y * h})`}>
            <circle r="15" stroke="#172032" fill="none" strokeWidth="2.5" />
            <rect x="-20" y="-42" rx="6" width="40" height="24" fill="#172032" />
            <text y="-24" textAnchor="middle" fontWeight="620" fontSize="16" fill="white">
              {focus}
            </text>
          </g>
        )}
      </svg>
      <figcaption>
        <span>
          {pair.views[0]} {aligned ? 'projected' : 'raw'}
        </span>
        <span>{pair.views[1]} target</span>
        <span>Wrong nearest slot</span>
      </figcaption>
    </figure>
  )
}

function LocationTest({
  pair,
  aligned,
  change,
}: {
  pair: Pair
  aligned: boolean
  change: (p: Pair, b: boolean) => void
}) {
  const [target, select] = useState<number>(44)
  const count = aligned ? pair.projected_nearest : pair.raw_nearest
  const error = aligned ? pair.projected_median_px : pair.raw_median_px
  const [first, second] = pair.views
  const status = compare(first, second)
  const slot = denotation(pair, target)
  const chassis = pair.views.map((k) => fixtures.views[k].chassis)
  const shared = connections(pair, aligned).find((k) => k.slot === target)
  const switcher = ['Before', 'After'] as const
  return (
    <>
      <header className="act-row">
        <div>
          <h2>Can the positions line up in two different places?</h2>
          <p>Compare the same numbered selections before and after aligning the price rails.</p>
        </div>
        <div className="fixture-pager">
          <button
            className="icon"
            aria-label="Previous pair"
            onClick={() => change(adjacent(pair, -1), aligned)}
          >
            <ChevronLeft />
          </button>
          <select
            aria-label="View pair"
            value={pair.views.join('-')}
            onChange={(e) => change(pairFor(e.target.value), aligned)}
          >
            {fixtures.comparisons.map((p) => (
              <option key={pairName(p)} value={p.views.join('-')}>
                {pairName(p)}
              </option>
            ))}
          </select>
          <button
            className="icon"
            aria-label="Next pair"
            onClick={() => change(adjacent(pair, 1), aligned)}
          >
            <ChevronRight />
          </button>
        </div>
      </header>
      <div className="fixture-shortcuts">
        {scenarios.map((k, i) => (
          <button key={k} className="text-btn" onClick={() => change(pairFor(k), i !== 2)}>
            {['Conflicting markers', 'Likely repeat', 'Large camera shift', 'Unreadable sticker'][i]}{' '}
            <ArrowRight />
          </button>
        ))}
      </div>
      <div className="fixture-match">
        <Registration pair={pair} aligned={aligned} focus={target} />
        <div className="fixture-data">
          <div className="act-row">
            <h3>Camera alignment</h3>
            <div role="group" className="act-segments" aria-label="Camera alignment">
              {switcher.map((name, i) => (
                <button key={name} aria-pressed={aligned === !!i} onClick={() => change(pair, !!i)}>
                  {name}
                </button>
              ))}
            </div>
          </div>

          <dl className="fixture-numbers" aria-live="polite">
            <div>
              <dt>Right slot</dt>
              <dd>
                {count}/{pair.shared}
              </dd>
            </div>
            <div>
              <dt>Median error</dt>
              <dd>{error.toFixed(1)} px</dd>
            </div>
            <div>
              <dt>Equal labels</dt>
              <dd>
                {pair.shared - pair.different_labels.length}/{pair.shared}
              </dd>
            </div>
          </dl>
          <p>
            Lines join matching selection numbers. The nearest product in {second} can be a different
            selection. Errors use the original 3456 × 4608 pixels.
          </p>
          <section className="fixture-slot">
            <div className="act-row">
              <h3>
                <ScanLine />
                Inspect a selection
              </h3>
              <select
                aria-label="Selection number"
                value={target}
                onChange={(e) => select(Number(e.target.value))}
              >
                {fixtures.rows.flat().map((n) => (
                  <option key={n} value={n}>
                    Slot {n}
                  </option>
                ))}
              </select>
            </div>
            <div aria-live="polite">
              <b>
                {first} · {slot.a?.label ?? 'No label'}
              </b>{' '}
              →{' '}
              <b>
                {second} · {slot.b?.label ?? 'No label'}
              </b>
              <p>
                {availability[slot.kind]}.{' '}
                {shared
                  ? shared.correct
                    ? 'The nearest slot is correct.'
                    : 'A different slot is closer.'
                  : 'The diagram can only connect slots labelled in both pictures. An unlabelled slot might contain a product.'}
              </p>
            </div>
          </section>
          <div className="fixture-flags">
            <div>
              <span>Sticker</span>
              <strong>
                {pair.sticker === 'same'
                  ? 'Matches'
                  : pair.sticker === 'different'
                    ? 'Different'
                    : 'Unresolved'}
              </strong>
            </div>
            <div>
              <span>Equipment marking</span>
              <strong>
                {chassis.every(Boolean)
                  ? chassis[0] === chassis[1]
                    ? 'Matches'
                    : 'Different'
                  : 'Unchecked'}
              </strong>
            </div>
          </div>
          <div className="fixture-decision" data-result={status} aria-live="polite">
            <h3>{decisionNames[status]}</h3>
            <p>{expression[status]}</p>
          </div>
        </div>
      </div>
    </>
  )
}

function StudySummary() {
  const { source, by_sticker: sc } = fixtures
  return (
    <section className="panel fixture-report">
      <div className="act-row">
        <div>
          <h2>What 12 views can tell us</h2>
          <p>66 comparisons share the same 12 images. Each count treats a pair as one comparison.</p>
        </div>
        <button className="btn" onClick={() => downloadJson(fixtures, 'Sightline-fixtures.json')}>
          <Download />
          View data
        </button>
      </div>
      <div className="fixture-findings">
        <div>
          <b>
            {sc.same.raw_nearest} → {sc.same.projected_nearest}
          </b>
          <p>
            Correct nearest slots out of {sc.same.shared} after alignment on the {sc.same.pairs} pairs
            with matching stickers.
          </p>
        </div>
        <div>
          <b>
            {sc.different.all_shared_labels_equal} of {sc.different.pairs}
          </b>
          <p>
            Pairs with different stickers that still matched every shared label. All {sc.different.pairs}{' '}
            aligned every shared position.
          </p>
        </div>
        <div>
          <b>{sc.unreadable.pairs} pairs</b>
          <p>At least one sticker was unreadable. A good fit alone cannot establish identity.</p>
        </div>
      </div>
      <details>
        <summary>How to read the evidence</summary>
        <p>
          We compared all pairs of 12 selected HoloSelecta photographs, fit a perspective transform from
          price rail features and manually mapped the dataset’s product boxes to numbered selections.
          Lines use annotation centres. Each correct nearest match refers to the same slot number in the
          two views. Alignment helps match positions. It cannot name a fixture.
        </p>
        <p>
          The view diagrams summarize 524 annotation boxes. Each product code stands for the full
          annotation text, which sometimes disagrees with the visible pack. A separate visual check of
          printed equipment markings in V06, V07, V09 and V12 agreed with the sticker groups. The machine
          register and expected shelf plans were unavailable. No placement change is established.
        </p>
        <p>
          An Auki deployment could use a mapped fixture ID, camera pose and observation time to bind the
          evidence. The study uses sticker comparisons as a proxy. The measurements were computed locally
          without Astra.
        </p>
      </details>
      <small>
        Derived from{' '}
        <a href={source.url} target="_blank" rel="noreferrer">
          {source.title}
        </a>{' '}
        by {source.authors.join(', ')} ·{' '}
        <a href={source.license} target="_blank" rel="noreferrer">
          CC BY 4.0
        </a>
        . {source.changes}
      </small>
    </section>
  )
}

export function FixtureStudy({ query, replaceView }: ActionRoute) {
  const pair = pairFor(query.get('pair'))
  const aligned = query.get('align') !== 'no'
  const ref = useRef<HTMLElement>(null)
  const change = (p: Pair, state: boolean) =>
    replaceView(
      new URLSearchParams({
        study: 'location',
        pair: p.views.join('-'),
        align: state ? 'yes' : 'no',
      }).toString(),
    )
  const explore = (p: Pair) => {
    change(p, true)
    window.requestAnimationFrame(() => {
      ref.current?.focus({ preventScroll: true })
      ref.current?.scrollIntoView({ block: 'start' })
    })
  }
  return (
    <>
      <div className="act-row path-nav">
        <span>Same machine or just the same labels?</span>
        <a href="#/actions?study=domain" className="text-btn">
          Map a product <ArrowRight />
        </a>
      </div>
      <Challenge explore={explore} />
      <section className="panel fixture-review" ref={ref} tabIndex={-1}>
        <LocationTest {...{ pair, aligned, change }} />
      </section>
      <StudySummary />
    </>
  )
}
