import { useState } from 'react'
import { ArrowRight, Download, ExternalLink } from 'lucide-react'
import full from '../docs/shelf-events.json'
import cut from '../docs/edge-browser.json'
import { downloadJson } from './portable'
import './suggestionStudy.css'

const n = full.counts.events
const duration = full.counts.frames / (30 * 60)
const arms = { ...full.arms, ...cut.arms }
type Arm = keyof typeof arms
const sets = [
  {
    name: 'Clips',
    arms: [
      ['chrome', 'Chrome'],
      ['cuts', 'Offline cuts'],
      ['full', 'Whole video'],
    ],
  },
  {
    name: 'Shelf line',
    arms: [
      ['edge36', '36%'],
      ['edge41', '41%'],
      ['edge46', '46%'],
      ['edge51', '51%'],
      ['edge56', '56%'],
    ],
  },
  {
    name: 'Other methods',
    arms: [
      ['edge46', 'Shelf line'],
      ['fixed', 'One second'],
      ['median', 'Training delay'],
      ['paired', 'Reverse pass'],
      ['specialist', 'Published model'],
    ],
  },
] as const

function interval(pair: (typeof full.comparisons)['paired-fixed']) {
  return [pair.interval.low, pair.interval.high].map((p) => p.toFixed(1).replace('-', '−')).join(' to ')
}

function Explain({ item }: { item: Arm }) {
  const change = cut.comparison['chrome-full']
  const compare = full.comparisons['paired-fixed']
  const line = item.startsWith('edge')
  if (item === 'chrome')
    return (
      <>
        Chrome sampled <b>{cut.clips.chrome.pictures.toLocaleString('en-US')} pictures</b> across{' '}
        {cut.clock.clips} short clips. {cut.clips.chrome.empty} clips had no suggestion.{' '}
        {cut.clips.chrome.multiple} had several. We counted them all. A person can pick one in the app.
      </>
    )
  if (item === 'cuts')
    return (
      <>
        The software used the same {cut.clock.clips} clips in both runs. Chrome and OpenCV sampled
        exactly the same timestamps throughout {cut.clock.clock_equal} clips. They shared{' '}
        {cut.clock.agreed} identical five-picture sets.
      </>
    )
  if (item === 'full')
    return (
      <>
        With the whole video, the algorithm could look across cuts. It gained {change.loss} complete
        gestures and lost {change.gain} compared with Chrome. The 95% interval for Chrome minus whole is{' '}
        {interval(change)} percentage points across resampled people.
      </>
    )
  if (line)
    return (
      <>
        The shelf is at the top. We placed its edge <b>{item.slice(-2)}% down</b> from the top. The
        detector pairs motion toward the shelf with a later movement away in the same area. We selected
        46% using development footage.
      </>
    )
  if (item === 'specialist')
    return (
      <>
        We used the published action model’s saved predictions. On {full.no_warnings.recordings}{' '}
        recordings without a timing warning it kept all three phases on {full.no_warnings.success} of{' '}
        {full.no_warnings.events} gestures. Those predictions only cover this dataset.
      </>
    )
  if (item === 'fixed')
    return (
      <>
        A local detector flags a possible reach. Look for the returning hand one second later. This gives
        the same {full.alerts.forward} suggestions as the reverse pass, with different pictures.
      </>
    )
  if (item === 'median')
    return (
      <>
        The same reach detector sets the first hand time. Look 43 frames later for the withdrawal. That
        is the median delay from 38 gestures in eight development recordings.
      </>
    )
  return (
    <>
      Run the same detector backwards to find the returning hand. Compared with one second, it gains{' '}
      {compare.gain} cases and loses {compare.loss}. The 95% interval for the difference runs from{' '}
      {interval(compare)} points.
    </>
  )
}

export function SuggestionStudy() {
  const [group, setGroup] = useState(0)
  const [arm, select] = useState<Arm>('chrome')
  const [metric, change] = useState<'prior_both' | 'both' | 'exact'>('prior_both')
  const { cost, score } = arms[arm]
  const focus = sets[group]
  const summary = [
    ['Inspection and both movements', score.prior_both],
    ['Linked reach with a missing phase', score.found - score.prior_both],
    ['Other annotated reaches', cost.matches - score.found],
    ['No new reach at the cue', cost.failed],
  ] as const
  return (
    <section className="se-block ss-study" aria-label="Automatic shelf motion study">
      <div className="se-intro">
        <div>
          <div className="sh-kicker">MERL Shopping · 15 people · {duration.toFixed(1)} minutes</div>
          <h2>How much video would someone have to check?</h2>
          <p>
            Start with all 28 recordings, including quiet stretches. Can five pictures show a shelf
            inspection, a reach and its withdrawal together?
          </p>
        </div>
        <a className="btn small-btn" href="#/shopper?view=try&clip=A-reachB">
          Try the motion picker <ArrowRight />
        </a>
      </div>
      <div className="ss-grid">
        <article className="sh-sheet se-article">
          <div className="ss-switch sh-choices" role="group" aria-label="Motion comparisons">
            {sets.map(({ name }, k) => (
              <button
                key={name}
                aria-pressed={k === group}
                onClick={() => {
                  setGroup(k)
                  select(k === 0 ? 'chrome' : 'edge46')
                }}
              >
                {name}
              </button>
            ))}
          </div>
          <div className="se-controls">
            <b>Gestures captured</b>
            <select
              aria-label="Required phases"
              value={metric}
              onChange={(e) => change(e.target.value as typeof metric)}
            >
              <option value="prior_both">All three phases</option>
              <option value="both">Both hand movements</option>
              <option value="exact">All three in slots 1, 2, 4</option>
            </select>
          </div>
          <div className="ss-rows" role="group" aria-label="Select a method">
            <div>
              <span>Method</span>
              <span>Captured</span>
              <span>Reviews</span>
            </div>
            {focus.arms.map(([key, name]) => {
              const data = arms[key]
              return (
                <button key={key} aria-pressed={arm === key} onClick={() => select(key)}>
                  <span>{name}</span>
                  <span>
                    <span className="ss-track">
                      <i style={{ width: (100 * data.score[metric]) / n + '%' }} />
                    </span>
                    <b>
                      {data.score[metric]} / {n}
                    </b>
                  </span>
                  <span>{data.cost.offers}</span>
                </button>
              )
            })}
          </div>
          <p>
            {metric === 'both'
              ? 'Need a reach and its own withdrawal among the last four pictures.'
              : metric === 'exact'
                ? 'Picture 1 must show a shelf inspection, 2 the reach and 4 its withdrawal.'
                : 'Picture 1 must show a shelf inspection. Pictures 2 to 5 must show both hand movements from that gesture.'}{' '}
            Each must fall at least two frames inside its label.
          </p>
          <div className="se-note">
            <Explain item={arm} />
          </div>
        </article>
        <article className="sh-sheet se-article ss-budget" aria-live="polite">
          <div className="sh-kicker">{focus.arms.find(([k]) => k === arm)?.[1]} · All three phases</div>
          <h3>
            <strong>{cost.offers}</strong> suggestions to check
          </h3>
          <p>
            Across {full.counts.reaches} labelled reaches, {n} had a preceding inspection and linked
            withdrawal. Only those could score all three.
          </p>
          <div className="ss-stack" aria-hidden="true">
            {summary.map(([name, count], i) => (
              <i key={name} className={'ss-' + i} style={{ flexGrow: count }} />
            ))}
          </div>
          <dl>
            {summary.map(([name, count], i) => (
              <div key={name}>
                <dt>
                  <i className={'ss-' + i} />
                  {name}
                </dt>
                <dd>{count}</dd>
              </div>
            ))}
          </dl>
          <div className="ss-cost">
            <span>
              <b>{(cost.failed / duration).toFixed(1)}</b> extra cues per minute
            </span>
            <span>
              <b>{(cost.span_steps / 1800).toFixed(1)} min</b> total playback
            </span>
          </div>
          <p>
            Playback adds each proposed span once, including overlaps. Actual review time depends on the
            person. The counts above use all three phases for every method.
          </p>
        </article>
      </div>
      <div className="se-controls">
        <p>
          Single staged shelf. A shelf inspection label cannot tell us which product drew the eyes. These
          scores measure timing.{' '}
          <a
            href="https://www.merl.com/research/highlights/merl-shopping-dataset"
            className="text-btn"
            target="_blank"
            rel="noreferrer"
          >
            Source <ExternalLink size={13} />
          </a>
        </p>
        <div className="ss-download">
          <button onClick={() => downloadJson(cut, 'Sightline-edge-browser.json')} className="text-btn">
            <Download /> Clip counts
          </button>
          <button onClick={() => downloadJson(full, 'Sightline-shelf-events.json')} className="text-btn">
            <Download /> Full results
          </button>
        </div>
      </div>
    </section>
  )
}
