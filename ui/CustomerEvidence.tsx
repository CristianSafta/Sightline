import { useMemo, useState } from 'react'
import {
  ArrowDown,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  RotateCcw,
  Shuffle,
} from 'lucide-react'
import { downloadJson } from './portable'
import { EvidenceTabs, EvidenceStudy } from './EvidenceControls'
import ordered from '../docs/attention-order.json'
import study from '../docs/after.json'
import chains from '../docs/action-chains.json'
import { classify, nameOf, scores, type Reader, type Scale } from './attentionOrder'

function Source({ url, children }: { url: string; children: string }) {
  return (
    <a href={url} className="text-btn" target="_blank" rel="noreferrer">
      {children} <ExternalLink size={13} />
    </a>
  )
}

function Rates({ items, max }: { items: [string, number, string][]; max: number }) {
  return (
    <div className="se-rates">
      {items.map(([name, v, s]) => (
        <div key={name}>
          <span>{name}</span>
          <i>
            <b style={{ width: (100 * v) / max + '%' }} />
          </i>
          <strong>
            {v}
            <span> {s}</span>
          </strong>
        </div>
      ))}
    </div>
  )
}

function After() {
  const [sample, setSample] = useState<'all' | 'first' | 'later'>('all')
  const a = study[sample]
  const [reader, setReader] = useState<'still' | 'context'>('context')
  const results = a[reader]
  const labels = ['product', 'shelf', 'reach', 'withdraw', 'inside', 'other'] as const
  const words = ['Product', 'Shelf', 'Reach', 'Withdraw', 'Hand in', 'Other']
  return (
    <section className="se-block" id="after">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">02 &nbsp; • &nbsp; MERL Shopping</div>
          <h2>What are they inspecting after a reach?</h2>
          <p>
            A person draws their hand back. One second later, are they inspecting something in their hand
            or looking over the shelf? For each recording we picked one of each. The model had to get
            both right.
          </p>
        </div>
        <button className="btn small-btn" onClick={() => downloadJson(study, 'Sightline-after.json')}>
          <Download /> Study counts
        </button>
      </div>
      <div className="se-layout">
        <article className="sh-sheet se-article">
          <div className="se-controls">
            <b>Both moments correct</b>
            <select
              aria-label="Recording group"
              value={sample}
              onChange={(e) => setSample(e.target.value as typeof sample)}
            >
              <option value="all">All 20 pairs</option>
              <option value="first">First recordings</option>
              <option value="later">Later recordings</option>
            </select>
          </div>
          <Rates
            items={[
              ['One photo', a.still.complete, '/ ' + a.n],
              ['Four photos', a.context.complete, '/ ' + a.n],
            ]}
            max={a.n}
          />
          <p className="se-note">
            The two readers end on <b>exactly the same picture.</b> The four-photo reader sees three
            earlier views, half a second apart.
          </p>
          <dl className="se-small-grid">
            {(
              [
                ['Both readers', 'both'],
                ['Four only', 'context'],
                ['One only', 'still'],
                ['Neither', 'neither'],
              ] as const
            ).map(([text, field]) => (
              <div key={field}>
                <dt>{text}</dt>
                <dd>{field in a.full_pairs ? (a.full_pairs as Record<string, number>)[field] : 0}</dd>
              </div>
            ))}
          </dl>
          <p>
            Across all 11 people, the gain was 20 percentage points on pairs. The 95% interval from
            resampling people spans 0 to 40 points. A different group could show less benefit.
          </p>
        </article>
        <article className="sh-sheet se-article">
          <div className="se-controls">
            <b>Individual answers</b>
            <div className="sh-choices">
              {(['still', 'context'] as const).map((v, i) => (
                <button key={v} aria-pressed={reader === v} onClick={() => setReader(v)}>
                  {i ? 'Four photos' : 'One photo'}
                </button>
              ))}
            </div>
          </div>
          <div className="se-score">
            <strong>
              {results.correct} <span>/ {a.n * 2}</span>
            </strong>{' '}
            moments correct
          </div>
          <table className="se-confusion">
            <thead>
              <tr>
                <th scope="col">Astra said</th>
                <th scope="col">In hand</th>
                <th scope="col">On shelf</th>
              </tr>
            </thead>
            <tbody>
              {labels.map((id, i) => (
                <tr key={id}>
                  <th scope="row">{words[i]}</th>
                  {(['product', 'shelf'] as const).map((k) => (
                    <td
                      key={k}
                      className={
                        id === k ? 'se-hit' : k === 'shelf' && id === 'product' ? 'se-error' : ''
                      }
                    >
                      {(results.confusion[k] as Record<string, number>)[id] ?? 0}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="se-warn">
            Across all recordings, both methods mistook 4 of 20 shelf inspections for an in-hand
            inspection. Seeing a held item cannot tell us when it was picked up.
          </p>
        </article>
      </div>
      <details className="sh-detail">
        <summary>Sampling, trained comparison and credit</summary>
        <p>
          We screened 405 withdrawals across 28 overhead recordings in the publisher’s test split.
          Activity labels determined the times. Each of 20 eligible recordings contributed one inspection
          of each type. The 40 decisions used 80 isolated GPT-6.3 Astra sessions and 200 picture views.
          All answered. The camera and participants recur in earlier experiments. These staged, balanced
          examples cannot measure store frequencies or automatic event detection.
        </p>
        <p>
          We checked the publisher’s trained model only where eight plausible timestamp mappings agreed
          on both members of a pair. On those six pairs it got four fully correct. The still reader got
          four and the four-picture reader got five. The trained model has access to later frames.
        </p>
        <p>
          <Source url="https://www.merl.com/research/highlights/merl-shopping-dataset">
            MERL Shopping Dataset
          </Source>{' '}
          © 2016 Mitsubishi Electric Research Laboratories.{' '}
          <Source url="https://doi.org/10.1109/CVPR.2016.216">
            Singh, Marks, Jones, Tuzel and Shao, CVPR 2016
          </Source>
          . Only aggregate results are included.
        </p>
      </details>
    </section>
  )
}

function Sequence() {
  const [level, setLevel] = useState<Scale>('row')
  const [reader, setReader] = useState<Reader>('astra')
  const [pick, select] = useState({ session: 3, index: 2 })
  const [draw, setDraw] = useState(0)
  const results = useMemo(() => scores(reader, level, draw), [reader, level, draw])
  const { session, index } = pick
  const row = ordered.runs[session]
  const prediction = results.runs[session]
  const pair = classify(row, prediction, level, index)
  const totals = ordered.summary[level]
  const mode = reader === 'astra' ? 'Astra' : 'Local'
  const filtered = results.pairs.filter((p) => p.claim && !p.correct && p.eligible)
  function next(items: typeof filtered) {
    const chosen =
      items.find((p) => p.session > session || (p.session === session && p.index > index)) ?? items[0]
    if (chosen) select({ session: chosen.session, index: chosen.index })
  }
  const series = [
    ['Reference', row.target],
    [mode, row[reader]],
    ...(draw ? [['Shuffled', prediction]] : []),
  ]
  return (
    <section className="se-block">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">01 &nbsp; • &nbsp; Retail Gaze</div>
          <h2>Can we tell where attention went next?</h2>
          <p>
            Eleven people followed instructions in a supermarket. For each pair of samples, both targets
            had to match in order. Try shuffling the model’s shelf answers. Its heatmap stays exactly the
            same.
          </p>
        </div>
        <button
          className="btn small-btn"
          onClick={() => downloadJson(ordered, 'Sightline-attention.json')}
        >
          <Download /> Sequence data
        </button>
      </div>
      <article className="sh-sheet se-article">
        <div className="se-controls">
          <div className="sh-choices">
            {(['row', 'cell'] as const).map((v, i) => (
              <button key={v} aria-pressed={level === v} onClick={() => setLevel(v)}>
                {i ? 'Six cells' : 'Two rows'}
              </button>
            ))}
          </div>
          <div className="sh-choices">
            {(['astra', 'local'] as const).map((v, i) => (
              <button key={v} aria-pressed={reader === v} onClick={() => setReader(v)}>
                {i ? 'Local vision' : 'Astra'}
              </button>
            ))}
          </div>
          <div className="se-shuffle">
            {!!draw && (
              <button className="text-btn" onClick={() => setDraw(0)}>
                <RotateCcw /> Restore order
              </button>
            )}
            <button className="btn primary small-btn" onClick={() => setDraw((d) => d + 1)}>
              <Shuffle /> {draw ? 'Shuffle again' : 'Shuffle answers'}
            </button>
          </div>
        </div>
        <div className="se-results" aria-live="polite">
          <div>
            <div className="sh-kicker">{draw ? 'Shuffle ' + draw : mode + ' in order'}</div>
            <div className="se-score">
              <strong>
                {results.exact} <span>/ {totals.on}</span>
              </strong>{' '}
              pairs correct
            </div>
          </div>
          <div>
            <div className="sh-kicker">Both targets when they change</div>
            <div className="se-score">
              <strong>
                {results.moves} <span>/ {totals.event}</span>
              </strong>{' '}
              shifts correct
            </div>
          </div>
          <p>
            {draw ? (
              <>
                {mode} originally got <b>{totals[reader].exact} pairs</b> and{' '}
                <b>{totals[reader].event_exact} shifts</b> right. Every sequence still has the same
                counts per cell.
              </>
            ) : level === 'cell' ? (
              <>
                Keeping only the cell totals would give about{' '}
                <b>{ordered.summary.cell[reader].shuffle_mean.toFixed(1)}</b> correct shifts on average
                under a random ordering.
              </>
            ) : (
              <>
                Scoring the six smaller cells instead gives{' '}
                <b>{ordered.summary.cell[reader].exact} correct pairs</b> on the same 370 examples.
              </>
            )}
          </p>
        </div>
        <div className="se-controls">
          <div className="se-mini">
            <button
              className="icon"
              aria-label="Previous sequence"
              disabled={!session}
              onClick={() => select({ session: session - 1, index })}
            >
              <ChevronLeft />
            </button>
            <select
              aria-label="Sequence"
              value={session}
              onChange={(e) => select({ session: Number(e.target.value), index })}
            >
              {ordered.runs.map((_, i) => (
                <option key={i} value={i}>
                  Sequence {i + 1} / 42
                </option>
              ))}
            </select>
            <button
              className="icon"
              aria-label="Next sequence"
              disabled={session === 41}
              onClick={() => select({ session: session + 1, index })}
            >
              <ChevronRight />
            </button>
          </div>
          <div className="se-mini">
            <button className="text-btn" onClick={() => next(filtered)}>
              Find a wrong shift <ArrowRight size={14} />
            </button>
            <button
              className="text-btn"
              onClick={() => {
                setLevel('cell')
                next(results.repeated)
              }}
            >
              Find a hidden change <ArrowRight size={14} />
            </button>
          </div>
        </div>
        <div className="se-tape">
          <div className="se-marks">
            <small>Sample</small>
            {series.map(([title]) => (
              <b key={title}>{title}</b>
            ))}
          </div>
          {Array.from({ length: 16 }, (_, i) => (
            <button
              key={i}
              className={'se-step' + (i === index || i === index + 1 ? ' se-on' : '')}
              aria-label={'Select samples ' + (Math.min(i, 14) + 1) + ' and ' + (Math.min(i, 14) + 2)}
              aria-pressed={i === index}
              onClick={() => select({ session, index: Math.min(i, 14) })}
            >
              <small>{i + 1}</small>
              {series.map(([title, s]) => {
                const name = nameOf(s[i], level)
                return (
                  <span key={title} data-zone={name[0]}>
                    {name}
                  </span>
                )
              })}
            </button>
          ))}
        </div>
        <div className="se-controls">
          <small>A = upper · B = lower · Off = outside · ? = withheld · – = no reference</small>
          <label className="se-index">
            Pair{' '}
            <select
              aria-label="Sample pair"
              value={index}
              onChange={(e) => select({ session, index: Number(e.target.value) })}
            >
              {Array.from({ length: 15 }, (_, i) => (
                <option key={i} value={i}>
                  {i + 1} → {i + 2}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="se-note" aria-live="polite">
          <b>
            {pair.eligible
              ? pair.correct
                ? 'Both targets match.'
                : !pair.supplied
                  ? 'No complete shelf answer.'
                  : 'The targets differ.'
              : pair.absent
                ? 'Reference missing.'
                : 'Outside the scored display.'}{' '}
          </b>
          Reference {pair.ref.join(' → ')}. {draw ? 'Shuffled' : mode} {pair.answer.join(' → ')}.{' '}
          {pair.gap === '!'
            ? 'Another labelled target appears in between. Matching endpoints hide a change.'
            : pair.gap === '?'
              ? 'Some intermediate labels are missing.'
              : pair.gap === '='
                ? 'The available intermediate labels agree. These samples cannot establish dwell time.'
                : 'Each column is a retained observation. The spacing does not measure seconds.'}
        </div>
        <p>
          <b>Check the denominator.</b> Of {results.calls} claimed shifts, {results.moves} matched both
          targets, {results.wrong} named the wrong endpoints, {results.extra} showed no change in the
          reference, {results.off} involved a target outside the display and {results.unscored} lack a
          complete reference.
        </p>
      </article>
      <details className="sh-detail">
        <summary>Where 370 pairs came from and what gets lost</summary>
        <p>
          42 sequences × 16 selected images give 630 neighboring pairs. Both targets are labelled in 505
          pairs. Both lie on the display in 370. Missing answers count as misses there. Astra supplied
          two shelf answers on 340 pairs, the local head tracker with Gaze-LLE on 198. Of the 184 pairs
          where both did, Astra matched 150 row pairs and 70 cell pairs. Local vision matched 137 and 41.
        </p>
        <p>
          Astra was right on 226 of 370 yes-or-no cell changes. Always saying “change” would score 225.
          It identified all three cells of just 5 of 34 returns to an earlier cell. Also, in 50 of the
          145 pairs with equal cell endpoints, a different label appears in between. The study measures
          ordered samples, with no claims about dwell, preference or comparison shopping.
        </p>
        <p>
          We reused the frozen readings from the earlier test. Shuffling is an illustration. It keeps
          every off-display and withheld answer fixed, even where the label is missing. The average under
          random order uses exact probabilities.{' '}
          <Source url="https://doi.org/10.1109/DASA54658.2022.9765224">
            Retail Gaze, Senarath et al.
          </Source>{' '}
          ·{' '}
          <a className="text-btn" href="#/benchmark">
            Gaze benchmarks
          </a>
        </p>
      </details>
    </section>
  )
}

function Chains() {
  const [pos, choose] = useState(2)
  const row = chains.windows[pos]
  const [start, change] = useState<'inspections' | 'reaches'>('inspections')
  const denominator = chains[start]
  return (
    <section className="se-block">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">03 &nbsp; • &nbsp; MERL training labels</div>
          <h2>Which events are we counting?</h2>
          <p>
            In 60 staged recordings, changing the starting point changes the rate. Switch between all
            shelf inspections and all reaches. The number of linked events is identical.
          </p>
        </div>
        <button className="btn small-btn" onClick={() => downloadJson(chains, 'Sightline-chains.json')}>
          <Download /> Sequence counts
        </button>
      </div>
      <article className="sh-sheet se-article">
        <div className="se-controls">
          <div className="sh-choices">
            <button aria-pressed={start === 'inspections'} onClick={() => change('inspections')}>
              Start with inspections
            </button>
            <button aria-pressed={start === 'reaches'} onClick={() => change('reaches')}>
              Start with reaches
            </button>
          </div>
          <label className="se-index">
            Frame difference
            <select
              aria-label="Frame difference"
              value={pos}
              onChange={(e) => choose(Number(e.target.value))}
            >
              {chains.windows.map((w, i) => (
                <option key={i} value={i}>
                  {w.min}–{w.max} frames{w.min === 0 ? ' · allow overlap' : ''}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="se-countline" aria-live="polite">
          <div className="se-score">
            <strong>{((row.linked * 100) / denominator).toFixed(1)}%</strong>
          </div>
          <p>
            <b>
              {row.linked} of {denominator.toLocaleString('en-US')}
            </b>{' '}
            {start === 'inspections'
              ? 'shelf inspections led directly to a reach.'
              : 'reaches followed a shelf inspection.'}
          </p>
        </div>
        <div className="se-chain" aria-hidden="true">
          {[row.product, row.shelf, row.other].map((n, i) => (
            <i key={i} style={{ width: (100 * n) / row.linked + '%' }} />
          ))}
        </div>
        <div className="se-outcomes">
          {['Item inspected', 'Shelf inspected', 'Other or incomplete'].map((label, i) => (
            <div key={label}>
              <b>{[row.product, row.shelf, row.other][i]}</b>
              <span>{label}</span>
            </div>
          ))}
        </div>
        <p>
          Of the {row.linked} linked pairs, {row.product} continued through a hand withdrawal to
          inspecting a product in hand. {row.shelf} ended with shelf inspection instead. An item in hand
          may have come from elsewhere.
        </p>
        <details className="sh-detail">
          <summary>Why does a single frame matter?</summary>
          <p>
            We use adjacent actions in the publisher’s labels. A difference of 1 means consecutive
            frames. At 0, the two labels share a boundary frame. Allowing that overlap changes the number
            of chains ending in product inspection from 111 to 175 at the 30-frame limit.
          </p>
          <p>
            Each transition must meet the same rule. An optional hand-in-shelf interval can come between
            reaching and withdrawing. These are label counts for 20 participants. They provide no
            independent gaze points, product identities or sales. No model supplied these labels.
          </p>
        </details>
      </article>
    </section>
  )
}

export function CustomerEvidence({ study, test }: { study: string | null; test: string | null }) {
  if (
    study &&
    ['gaze', 'lift', 'timing', 'before', 'after', 'workcell', 'motion', 'shelf'].includes(study)
  )
    return (
      <div className="se-page">
        <EvidenceTabs study={study} />
        <EvidenceStudy study={study} test={test} />
      </div>
    )
  return (
    <div className="se-page">
      <EvidenceTabs study={study} />
      <div className="se-field">
        <div>
          <div className="sh-kicker">A supermarket field study &nbsp; • &nbsp; 1,670 shoppers</div>
          <h2>More looks, fewer touches</h2>
          <p>
            Observers saw more people look at a chocolate display in the dairy aisle, yet more touched a
            product in the chocolate aisle. Different shoppers passed each location.{' '}
            <Source url="https://mgmt.au.dk/fileadmin/MGMT/Subsites/Projekter/Commercial_and_Retail/Documents/Steinmann_et_al._2021_Chapter_TheIn-StoreLocationOfPromotion.pdf#page=5">
              Steinmann et al.
            </Source>
          </p>
        </div>
        <table>
          <thead>
            <tr>
              <th scope="col">Aisle</th>
              <th scope="col">People</th>
              <th scope="col">Looked</th>
              <th scope="col">Touched</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Dairy</th>
              <td>807</td>
              <td>
                <b>≈ 25%</b>
              </td>
              <td>8.2%</td>
            </tr>
            <tr>
              <th scope="row">Chocolate</th>
              <td>863</td>
              <td>18%</td>
              <td>
                <b>11.1%</b>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div className="se-controls se-nav">
        <p>
          The retail tests cover looks and actions separately.{' '}
          <a className="text-btn" href="#/shopper?view=evidence&study=gaze">
            See both together in a lab <ArrowRight size={13} />
          </a>
        </p>
        <button
          className="text-btn"
          onClick={() => document.querySelector('#after')?.scrollIntoView({ block: 'start' })}
        >
          Skip to hand activity <ArrowDown />
        </button>
      </div>
      <Sequence />
      <After />
      <Chains />
    </div>
  )
}
