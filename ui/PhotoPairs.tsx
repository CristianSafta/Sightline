import { useState } from 'react'
import { Download, Check, Minus, CircleHelp, ExternalLink } from 'lucide-react'
import study from '../docs/referent.json'
import { type Product, slots } from './customer'
import { downloadJson } from './portable'

const settings = study.sample.settings
const modes = [
  ['photo', 'Original'],
  ['close', 'Close-up'],
  ['examples', 'With examples'],
] as const
type Mode = (typeof modes)[number][0]
type Setting = keyof typeof settings
type Pair = `${Setting}${Product}`
type Case = keyof typeof study.answers.photo
const cases = Object.keys(settings) as Setting[]
const views = ['front', 'left', 'right']
const widths = ['Wide', 'Medium', 'Close']
const groups = ['SiteB', 'SiteH'].flatMap((site, i) =>
  views.map((view) => ({
    title: 'Site ' + (i + 1) + ' · ' + view,
    items: cases
      .filter((k) => settings[k].site === site && settings[k].view === view)
      .sort((a, b) => settings[a].spacing - settings[b].spacing),
  })),
)
function readings(mode: Mode, key: Pair) {
  return slots.map((s) => study.answers[mode][(key + s) as Case])
}
function status(mode: Mode, key: Pair) {
  const [a, b] = readings(mode, key)
  return a === 'U' || b === 'U'
    ? 'Unclear'
    : a === 'A' && b === 'B'
      ? 'Both right'
      : a === b
        ? 'Unchanged'
        : 'Reversed'
}
const side = (k: string, label: string) =>
  label === 'U' ? 'Unclear' : label === settings[k.slice(0, 2) as Setting].first ? 'Right' : 'Left'
function PairAnswers({ pair }: { pair: Pair }) {
  const k = pair.slice(0, 2) as Setting
  const s = settings[k]
  const dir = side(pair, pair[2])
  const keys = slots
    .map((v) => (pair + v) as Case)
    .sort((a, b) => side(a, a[3]).localeCompare(side(b, b[3])))
  const ids = keys.map((c) => s.ids[c.slice(2) as keyof typeof s.ids])
  return (
    <div className="ca-answer gc-tables" aria-live="polite">
      <div className="sh-kicker">
        Site {s.site === 'SiteB' ? 1 : 2} · {s.view} · {widths[s.spacing - 1]} spacing
      </div>
      <h3>Head aimed {dir.toLowerCase()} in both</h3>
      <table aria-label="Astra answers by target position">
        <thead>
          <tr>
            <th scope="col">Eye target</th>
            <th scope="col">Left</th>
            <th scope="col">Right</th>
          </tr>
        </thead>
        <tbody>
          {modes.map(([id, title]) => (
            <tr key={id}>
              <th scope="row">{title}</th>
              {keys.map((c) => {
                const a = study.answers[id][c]
                return (
                  <td key={c} data-call={a === 'U' ? 'unclear' : a === c[3] ? 'hit' : 'miss'}>
                    {side(pair, a)}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        Photos {ids[0]} and {ids[1]} in the study. Left and right are positions in the picture. Each
        answer came from a separate session.
      </p>
    </div>
  )
}

export function PhotoPairs() {
  const [mode, select] = useState<Mode>('close')
  const [pair, choose] = useState<Pair>('03A')
  const counts = study.summary[mode]
  const published = study.authors.selected
  const got = counts.eyes
  return (
    <section className="sh-sheet gc-results ca-photos">
      <div className="sh-line">
        <div>
          <div className="sh-kicker">72 photographs · Two sites · One actor</div>
          <h2>Which pairs changed?</h2>
        </div>
        <div className="sh-choices" role="group" aria-label="Photo condition">
          {modes.map(([id, title]) => (
            <button key={id} onClick={() => select(id)} aria-pressed={mode === id}>
              {title}
            </button>
          ))}
        </div>
      </div>
      <p>
        Each square represents two photos with different eye targets. In the left square, the actor was
        asked to point his head at the left object. In the right square, he faced the right object.
        Select a square to see the answers.
      </p>
      <div className="ca-inspect">
        <div className="ca-plot">
          <div
            className="ca-matrix"
            role="group"
            aria-label="Matched eye pairs by site, camera and spacing"
          >
            <div className="ca-axis">
              <span>Camera</span>
              {widths.map((w) => (
                <span key={w}>{w}</span>
              ))}
            </div>
            {groups.map((row) => (
              <div className="ca-axis" key={row.title}>
                <span>{row.title}</span>
                {row.items.map((id) => (
                  <div className="ca-duo" key={id}>
                    {['Left', 'Right'].map((dir) => {
                      const h = slots.find((v) => side(id, v) === dir)!
                      const code: Pair = `${id}${h}`
                      const result = status(mode, code)
                      const label =
                        row.title +
                        ' · ' +
                        widths[settings[id].spacing - 1] +
                        ' · head ' +
                        dir.toLowerCase() +
                        ' · ' +
                        result
                      return (
                        <button
                          key={code}
                          data-status={result}
                          title={label}
                          aria-pressed={pair === code}
                          aria-label={label}
                          onClick={() => choose(code)}
                        >
                          {result === 'Both right' ? (
                            <Check />
                          ) : result === 'Unclear' ? (
                            <CircleHelp />
                          ) : (
                            <Minus />
                          )}
                        </button>
                      )
                    })}
                  </div>
                ))}
              </div>
            ))}
          </div>
          <div className="ca-legend" aria-live="polite">
            <span>
              <Check />
              {got.tracks} both right
            </span>
            <span>
              <Minus />
              {got.same} unchanged
            </span>
            <span>
              <CircleHelp />
              {got.incomplete} unclear
            </span>
          </div>
        </div>
        <PairAnswers pair={pair} />
      </div>
      <div className="gc-repeat">
        <h3>
          {counts.correct} of 72 pictures correct · {counts.answered} answered
        </h3>
        <p>
          {counts.opposed} of 36 were correct when the head and eyes pointed at different objects. All
          four combinations were right at {counts.complete} of 18 settings.{' '}
          {mode === 'photo'
            ? 'All six errors came from the second site.'
            : mode === 'close'
              ? 'Compared with the original, five pairs improved and two were lost. Three pairs included an unclear answer.'
              : 'All 69 decisions from the close-ups stayed the same. Examples resolved three unclear answers across two settings.'}
        </p>
      </div>
      <details className="sh-detail">
        <summary>Where the photos come from, and what this tells us</summary>
        <p>
          Zhang and colleagues photographed one actor at a table. Our test covers three cameras and three
          spacings at both sites. It compares instructed directions. Small shifts between photographs are
          possible. There was no eye tracker. The objects are mostly separated horizontally. A real shelf
          can have dozens of targets, reflections and much smaller faces.
        </p>
        <p>
          Astra saw the 448 × 448 picture, then in separate tests the same picture with a larger face
          crop, or with that crop and two labelled examples. The reference photos show this person at the
          same table with a freely chosen head direction. The wording changes with the information
          provided. The actor’s photos stay in the authors’ dataset.
        </p>
        <p>
          Published replies on these same photos give {published.gaze_lle.complete} of 36 pairs to
          Gaze-LLE with head boxes. GPT-5.2 averaged {published.gpt_5_2.complete.toFixed(1)} of 36 across
          16 prompts. Different wording, opportunities to abstain and inputs make these descriptive
          comparisons. This study cannot establish accuracy on unseen shoppers.
        </p>
        <p>
          <a href="https://aclanthology.org/2026.findings-acl.504/" target="_blank" rel="noreferrer">
            Zhang et al. · Findings of ACL 2026 <ExternalLink size={13} />
          </a>
        </p>
      </details>
      <div className="sh-line">
        <span className="sh-kicker">First replies · All 216 presentations</span>
        <button
          className="btn small-btn"
          onClick={() => downloadJson(study, 'Sightline-photo-pairs.json')}
        >
          <Download /> Photo data
        </button>
      </div>
    </section>
  )
}
