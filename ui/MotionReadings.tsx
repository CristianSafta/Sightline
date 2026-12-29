import { useState } from 'react'
import { ArrowRight, Download, ExternalLink } from 'lucide-react'
import { downloadJson } from './portable'
import {
  filterEffect,
  inspecting,
  labels,
  names,
  outcomes,
  rate,
  replies,
  signed,
  summarizeEndings,
  type Action,
  type BudgetStudy,
  type Choice,
  type Matrix,
  type PairResult,
} from './readingBudget'
import { SuggestionStudy } from './SuggestionStudy'
import './motionReadings.css'

const route = '#/shopper?view=evidence&study=motion'
const links = [
  ['all', 'All suggestions'],
  ['budget', 'Pick one'],
  ['filter', 'Filter with Astra'],
  ['ending', 'Read the ending'],
] as const
type Study = { data: BudgetStudy }

function Difference({ label, pair }: { label: string; pair: PairResult }) {
  return (
    <div className="se-note mr-difference">
      <b>{label}</b>
      <p>
        {pair.gain} gained · {pair.loss} lost · {pair.together} correct both ways · {pair.neither} missed
        by both
      </p>
      {pair.delta !== null && (
        <p>
          Difference of {signed(pair.delta)} percentage points. Resampling the 18 people gives a 95%
          interval from {signed(pair.low)} to {signed(pair.high)}.
        </p>
      )}
      {pair.missing > 0 && <p>{pair.missing} of 20,000 draws had no cases.</p>}
    </div>
  )
}
function Nav({ view }: { view: string }) {
  return (
    <nav aria-label="Motion questions" className="mr-nav">
      {links.map(([id, name]) => (
        <a
          href={route + (id === 'all' ? '' : '&test=' + id)}
          key={id}
          aria-current={id === view ? 'page' : undefined}
        >
          {name}
        </a>
      ))}
    </nav>
  )
}
function Bar({ parts }: { parts: readonly (readonly [string, number])[] }) {
  return (
    <>
      <div className="ss-stack" aria-hidden="true">
        {parts.map(([name, n], i) =>
          n ? <i key={name} className={'ss-' + i} style={{ flexGrow: n }} /> : null,
        )}
      </div>
      <dl>
        {parts.map(([name, n], i) => (
          <div key={name}>
            <dt>
              <i className={'ss-' + i} />
              {name}
            </dt>
            <dd>{n}</dd>
          </div>
        ))}
      </dl>
    </>
  )
}
function Options({ data }: Study) {
  const [arm, set] = useState<Exclude<Choice, 'gate' | 'matched'>>('strongest')
  const [group, narrow] = useState(false)
  const t = data.totals
  const rows = group ? data.multiple : data.methods
  const chosen = rows[arm]
  const info = {
    first: 'Take the earliest pair of movements in each clip.',
    strongest:
      'Rank by the weaker of the two motion peaks. Keep the strongest pair, breaking ties in favor of the earlier one.',
    last: 'Take the last pair of movements, even if another gesture looked stronger.',
    all: 'Keep every suggestion. Each gesture can earn credit only once. Duplicate suggestions use extra reviews.',
    oracle:
      'Use the labels to choose a correct proposal when possible. This is the ceiling for one per clip with these timings. A live reviewer cannot use this shortcut.',
  }
  const options = ['all', 'first', 'strongest', 'last', 'oracle'] as const
  return (
    <div className="ss-grid">
      <article className="sh-sheet se-article">
        <div className="sh-choices ss-switch" role="group" aria-label="Clips to include">
          <button aria-pressed={!group} onClick={() => narrow(false)}>
            All {t.clips} clips
          </button>
          <button aria-pressed={group} onClick={() => narrow(true)}>
            {t.multiple} with several suggestions
          </button>
        </div>
        <div role="group" className="ss-rows" aria-label="Pick one strategy">
          <div>
            <span>Keep</span>
            <span>Gestures caught</span>
            <span>Reviews</span>
          </div>
          {options.map((k) => (
            <button key={k} aria-pressed={k === arm} onClick={() => set(k)}>
              <span>{names[k]}</span>
              <span>
                <span className="ss-track">
                  <i style={{ width: (100 * rows[k].hits) / Math.max(1, rows.all.hits) + '%' }} />
                </span>
                <b>{rows[k].hits}</b>
              </span>
              <span>{rows[k].offers}</span>
            </button>
          ))}
        </div>
        <p>
          Of {t.clips} short clips, {t.empty} had no suggestion and {t.single} had one. First and
          strongest chose the same pictures on {t.sameMultiple} of the {t.multiple} with multiple
          suggestions.
        </p>
        <Difference
          label="Strongest minus first · All eligible gestures"
          pair={data.comparisons.strongestFirst}
        />
      </article>
      <article className="sh-sheet se-article ss-budget" aria-live="polite">
        <div className="sh-kicker">
          {names[arm]} · {group ? 'Multiple suggestions' : 'All clips'}
        </div>
        <h3>
          <strong>{chosen.hits}</strong> gestures in {chosen.offers} reviews
        </h3>
        <p>{info[arm]}</p>
        <Bar
          parts={[
            ['Both movements and earlier shelf inspection', chosen.opening],
            ['Both movements only', chosen.hits - chosen.opening],
            ['Duplicate of a credited gesture', chosen.duplicates],
            ['No match at the two cues', chosen.extra - chosen.duplicates],
          ]}
        />
        <div className="ss-cost">
          <span>
            <b>{chosen.anywhere}</b>both movements anywhere in pictures 2–5
          </span>
          <span>
            <b>{chosen.inclusive}</b>in pictures 2 and 4 if edges count
          </span>
        </div>
        <p>
          {rate(chosen.hits, chosen.offers)} of reviews earn credit.{' '}
          {group
            ? 'Only clips with more than one suggestion count here.'
            : 'That covers ' +
              rate(chosen.hits, t.eligible) +
              ' of all ' +
              t.eligible +
              ' gestures, including those crossing a cut.'}
        </p>
      </article>
    </div>
  )
}
function Filter({ data }: Study) {
  const [plan, pick] = useState<'strongest' | 'gate' | 'matched'>('gate')
  const { gate, matched, strongest } = data.methods
  const impact = filterEffect(data.methods)
  const count = data.methods[plan]
  const captions = {
    strongest: 'Give a human the strongest movement pair in every nonempty clip.',
    gate: 'Show Astra the five pictures first. Pass on a set only when it says both movements are visible at the two cues.',
    matched:
      'Keep the highest motion scores across all strongest selections. We used the number that Astra kept, known only after the experiment.',
  }
  return (
    <div className="ss-grid">
      <article className="sh-sheet se-article ss-budget">
        <div className="ss-rows" role="group" aria-label="Filter strategy">
          <div>
            <span>Strategy</span>
            <span>Gestures caught</span>
            <span>Reviews</span>
          </div>
          {(['strongest', 'gate', 'matched'] as const).map((k) => {
            const row = data.methods[k]
            return (
              <button key={k} aria-pressed={plan === k} onClick={() => pick(k)}>
                <span>{names[k]}</span>
                <span>
                  <span className="ss-track">
                    <i style={{ width: (100 * row.hits) / Math.max(1, strongest.hits) + '%' }} />
                  </span>
                  <b>{row.hits}</b>
                </span>
                <span>{row.offers}</span>
              </button>
            )
          })}
        </div>
        <p>{captions[plan]}</p>
        <div className="mr-filter" aria-live="polite">
          <Bar
            parts={[
              ['Gestures caught', count.hits],
              ['Extra reviews', count.extra],
              ['Gestures discarded', strongest.hits - count.hits],
              ['Extra reviews avoided', strongest.extra - count.extra],
            ]}
          />
        </div>
        <Difference
          label="Astra minus ranking · Same number of reviews"
          pair={data.comparisons.gateMatched}
        />
      </article>
      <article className="sh-sheet se-article ss-budget">
        <div className="sh-kicker">Recorded Astra answers · {strongest.offers} sets</div>
        <div className="ss-cost mr-coverage">
          <span>
            <b>{impact.keep}</b>of the useful suggestions
            <br />
            {gate.hits} of {strongest.hits} kept
          </span>
          <span>
            <b>{rate(gate.hits, data.totals.eligible)}</b>of all eligible gestures
            <br />
            {gate.hits} of {data.totals.eligible} covered
          </span>
        </div>
        <p>
          Filtering avoids {impact.avoided} extra reviews and loses {impact.dropped}{' '}
          {impact.dropped === 1 ? 'useful set' : 'useful sets'}.
        </p>
        <table className="mr-grid">
          <thead>
            <tr>
              <th scope="col">Astra said</th>
              <th scope="col">Sets</th>
              <th scope="col">Useful</th>
              <th scope="col">Extra</th>
            </tr>
          </thead>
          <tbody>
            {(['yes', 'no', 'unknown', 'invalid'] as const).map((k, i) => {
              const r = data.gate[k]
              return (
                <tr key={k}>
                  <th scope="row">{['Yes', 'No', 'Unclear', 'Failed check'][i]}</th>
                  <td>{r.offers}</td>
                  <td>{r.hits}</td>
                  <td>{r.offers - r.hits}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <div className="se-note">
          <b>
            {data.recommend
              ? 'The filter passed both checks on this camera'
              : 'Keep the human review option'}
          </b>
          <p>
            Require at least 90% of the strongest strategy’s hits ({gate.hits} of {strongest.hits}) and
            more hits than ranking alone ({gate.hits} versus {matched.hits}).
          </p>
          <p>
            This check budgeted {5 * strongest.offers} picture views for Astra. It must review each set
            before it can reject any of them.
          </p>
        </div>
      </article>
    </div>
  )
}

function CountTable({ row, context, still }: { row: Action; context: Matrix; still: Matrix }) {
  return (
    <table className="mr-grid">
      <thead>
        <tr>
          <th scope="col">Astra answer</th>
          <th scope="col">Last only</th>
          <th scope="col">All five</th>
        </tr>
      </thead>
      <tbody>
        {replies.map((key) => (
          <tr key={key} data-hit={key === row}>
            <th scope="row">{outcomes[key]}</th>
            <td>{still[row][key]}</td>
            <td>{context[row][key]}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
function Endings({ data }: Study) {
  const [narrow, select] = useState(true)
  const [label, pick] = useState<Action>('product')
  const actions = narrow ? inspecting : labels
  const results = [data.terminal.still, data.terminal.context].map((t) => summarizeEndings(t, actions))
  const count = results[0].total
  return (
    <div className="ss-grid">
      <article className="sh-sheet se-article ss-budget">
        <div className="sh-choices ss-switch" role="group" aria-label="Scored endings">
          <button
            aria-pressed={narrow}
            onClick={() => {
              select(true)
              if (label !== 'product' && label !== 'shelf') pick('product')
            }}
          >
            Product or shelf
          </button>
          <button aria-pressed={!narrow} onClick={() => select(false)}>
            All clear labels
          </button>
        </div>
        <div className="ss-cost" aria-live="polite">
          {results.map((x, i) => (
            <span key={i}>
              <b>
                {x.correct} / {count}
              </b>
              correct with {i ? 'all five pictures' : 'just the last picture'}
            </span>
          ))}
        </div>
        <table className="mr-grid mr-errors">
          <thead>
            <tr>
              <th scope="col">Result</th>
              <th scope="col">Last only</th>
              <th scope="col">All five</th>
            </tr>
          </thead>
          <tbody>
            {(
              [
                ['Wrong action', 'wrong'],
                ['Unclear', 'unsure'],
                ['Failed check', 'failed'],
                ['Correct product calls', 'product'],
                ['False product calls', 'falseProduct'],
                ['Product called shelf', 'productAsShelf'],
                ['Shelf called product', 'shelfAsProduct'],
              ] as const
            ).map(([name, k]) => (
              <tr key={k}>
                <th scope="row">{name}</th>
                <td>{results[0][k]}</td>
                <td>{results[1][k]}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          Product calls and confusions overlap the totals above. A false call means the reference shows a
          different activity.
        </p>
        <Difference
          label="All five minus last only"
          pair={narrow ? data.comparisons.inspecting : data.comparisons.all}
        />
      </article>
      <article className="sh-sheet se-article">
        <div className="se-controls">
          <b>Reference action</b>
          <select
            aria-label="True action in last picture"
            value={label}
            onChange={(e) => pick(e.target.value as Action)}
          >
            {actions.map((key) => (
              <option key={key} value={key}>
                {outcomes[key]}
              </option>
            ))}
          </select>
        </div>
        <p>
          Read down each column for the same {summarizeEndings(data.terminal.context, [label]).total}{' '}
          endings. Green marks the matching answer.
        </p>
        <CountTable row={label} {...data.terminal} />
        <div className="se-note">
          <b>Every strongest selection went to both readers</b>
          <p>
            We left out {data.excluded} of {data.budget.parts} endings with uncertain reference timing.
            An unclear answer with a clear reference still counts as a miss.
          </p>
          <p>Inspecting a product already in hand does not show when it left the shelf.</p>
        </div>
      </article>
    </div>
  )
}
export function MotionReadings({ data, test }: { data: BudgetStudy; test: string | null }) {
  const view = links.find(([id]) => id === test)?.[0] ?? 'all'
  const question = {
    budget: [
      'Which reach is worth checking first?',
      'With room for one suggestion per clip, should we pick the first movement, the last or the strongest pair?',
    ],
    filter: [
      'Which ' + data.methods.gate.offers + ' sets should a person review?',
      'Astra screened five pictures per clip. Compare its selections with the same number chosen by movement strength.',
    ],
    ending: [
      'What was the shopper inspecting at the end?',
      'Two readers saw the identical final picture. Only one also saw the four earlier views. Compare their answers.',
    ],
    all: ['', ''],
  }[view]
  return (
    <>
      <Nav view={view} />
      {view === 'all' ? (
        <SuggestionStudy />
      ) : (
        <section className="se-block ss-study mr-study" aria-label="One suggestion per clip">
          <div className="se-intro">
            <div>
              <div className="sh-kicker">
                MERL Shopping · {data.totals.people} people · {data.totals.clips} new clips
              </div>
              <h2>{question[0]}</h2>
              <p>{question[1]}</p>
            </div>
            <a className="btn small-btn" href="#/shopper?view=try&clip=A-reachB">
              Try the motion picker <ArrowRight />
            </a>
          </div>
          {view === 'budget' ? (
            <Options data={data} />
          ) : view === 'filter' ? (
            <Filter data={data} />
          ) : (
            <Endings data={data} />
          )}
          <div className="se-controls">
            <p>
              {view === 'ending'
                ? 'The last picture could show any of six actions. Both readers had the same options. The subsets use the reference labels.'
                : 'A hit needs picture 2 inside a reach and 4 inside its withdrawal, both at least two frames from the edges. No earlier inspection required.'}{' '}
              One staged shelf.{' '}
              <a
                className="text-btn"
                href="https://www.merl.com/research/highlights/merl-shopping-dataset"
                target="_blank"
                rel="noreferrer"
              >
                Source <ExternalLink size={13} />
              </a>
            </p>
            <button className="text-btn" onClick={() => downloadJson(data, 'Sightline-triage.json')}>
              <Download size={15} />
              Study counts
            </button>
          </div>
        </section>
      )}
    </>
  )
}
