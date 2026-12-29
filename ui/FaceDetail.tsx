import { useState } from 'react'
import { ArrowRight, Check, Download, ExternalLink, HelpCircle, X } from 'lucide-react'
import data from '../docs/referent-stress.json'
import { type Episode, episodeLink } from './customer'
import { downloadJson } from './portable'
import './faceDetail.css'

const settings = data.sample.settings
type Setting = keyof typeof settings
type Condition = keyof typeof data.answers
type Case = keyof typeof data.answers.native
type Mark = 'right' | 'wrong' | 'unclear'
const cases = (Object.keys(settings) as Setting[]).sort((a, b) => Number(a) - Number(b))
const sizes = ['Wide', 'Medium', 'Close']
const methods = [
  ['native', 'Original', 'Original photo'],
  ['half', 'Half detail', '2 × 2 blocks'],
  ['quarter', 'Quarter detail', '4 × 4 blocks'],
  ['lower', 'Lower face covered', 'Lower face covered'],
  ['eyes', 'Eyes covered', 'Eye region covered'],
] as const
const notes: Record<Condition, string> = {
  native: 'The whole 448 × 448 photograph was visible. The median face was about 72 pixels wide.',
  half: 'Each 2 × 2 block on the face became one colour. That leaves about 36 samples across a typical face.',
  quarter:
    'Each 4 × 4 block on the face became one colour. That leaves about 18 samples across a typical face.',
  lower:
    'A grey strip covered part of the lower face. Its size matched the strip used to hide the eyes.',
  eyes: 'A grey strip covered the eye region, including some nearby features. The rest of the picture stayed sharp.',
}
const filters = [
  ['all', 'All 18 pairs'],
  ['front', 'Front view'],
  ['left', 'Left view'],
  ['right', 'Right view'],
  ['1', 'Wide spacing'],
  ['2', 'Medium spacing'],
  ['3', 'Close spacing'],
  ['ordinary', 'Omit pair 13'],
] as const
const selected = (filter: string) =>
  cases.filter((k) => {
    const s = settings[k]
    return (
      filter === 'all' ||
      (filter === 'ordinary' ? k !== '13' : s.view === filter || String(s.spacing) === filter)
    )
  })

function response(k: Setting, method: Condition, aligned: boolean) {
  const { first, head } = settings[k]
  const target = aligned ? head : head === 'A' ? 'B' : 'A'
  const answer = data.answers[method][(k + head + target) as Case]
  const outcome: Mark = answer === 'U' ? 'unclear' : answer === target ? 'right' : 'wrong'
  const side = (a: string) => (a === 'U' ? 'Unclear' : first === a ? 'Right' : 'Left')
  return { outcome, head: side(head), target: side(target), answer: side(answer) }
}

function score(items: Setting[], method: Condition) {
  const { labels } = data.summary[method]
  const same = items.map((k) => response(k, method, true))
  const opposite = items.map((k) => response(k, method, false))
  const all = same.concat(opposite)
  const count = (label: string) => items.filter((k) => labels[k] === label).length
  return {
    same,
    opposite,
    head: all.filter((r) => r.head === r.answer).length,
    answered: all.filter((r) => r.outcome !== 'unclear').length,
    solved: count('tracks'),
    unread: count('incomplete'),
  }
}

function Targets({ items, title }: { items: ReturnType<typeof response>[]; title: string }) {
  const correct = items.filter((r) => r.outcome === 'right').length
  return (
    <div className="fd-target">
      <div className="sh-line">
        <span>{title}</span>
        <strong>
          {correct}/{items.length}
        </strong>
      </div>
      <div className="fd-row" aria-hidden="true">
        {items.map((r, i) => (
          <i
            key={i}
            data-result={r.outcome}
            title={'Target ' + r.target.toLowerCase() + ' · ' + r.answer.toLowerCase()}
          >
            {r.outcome === 'right' ? <Check /> : r.outcome === 'wrong' ? <X /> : <HelpCircle />}
          </i>
        ))}
      </div>
    </div>
  )
}

function Pairs({ items, method }: { items: Setting[]; method: Condition }) {
  return (
    <details className="sh-detail fd-table">
      <summary>Read the answers for each pair</summary>
      <p>
        For each pair the actor received one head instruction and two eye targets. Left and right are
        positions in the picture. The numbers identify this study’s settings.
      </p>
      <table>
        <thead>
          <tr>
            <th scope="col">Pair</th>
            <th scope="col">View · gap</th>
            <th scope="col">Head</th>
            <th scope="col">Eyes left</th>
            <th scope="col">Eyes right</th>
          </tr>
        </thead>
        <tbody>
          {items.map((k) => {
            const s = settings[k]
            const a = response(k, method, true),
              b = response(k, method, false)
            return (
              <tr key={k}>
                <th scope="row">{k}</th>
                <td>
                  {s.view} · {sizes[s.spacing - 1].toLowerCase()}
                </td>
                <td>{a.head}</td>
                {(a.head === 'Left' ? [a, b] : [b, a]).map((r) => (
                  <td key={r.target} data-result={r.outcome}>
                    {r.answer}
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
    </details>
  )
}

export function FaceDetail({ start }: { start: Episode }) {
  const [method, choose] = useState<Condition>('quarter')
  const [filter, pick] = useState('all')
  const items = selected(filter)
  const active = score(items, method)
  const n = items.length
  const misses = 2 * n - active.answered
  const label = methods.find(([k]) => k === method)![2]
  return (
    <div className="gc-study fd-study">
      <section className="sh-sheet gc-results">
        <div className="sh-line">
          <div>
            <div className="sh-kicker">GPT-6.3 Astra · 36 new photos · One actor</div>
            <h2>When do the eyes change the answer?</h2>
          </div>
          <label className="fd-filter">
            Compare
            <select value={filter} onChange={(e) => pick(e.target.value)}>
              {filters.map(([id, title]) => (
                <option key={id} value={id}>
                  {title}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p>
          The actor was asked to keep his head aimed at one object and look at each of two objects in
          turn. Astra saw one photo at a time and could answer “unclear”.
        </p>
        <div className="fd-grid">
          <div>
            <div className="sh-line fd-chart-title">
              <h3>Both targets right</h3>
              <small>Select a row</small>
            </div>
            <div className="fd-bars" role="group" aria-label="Face detail conditions">
              {methods.map(([key, name]) => {
                const { solved, unread } = score(items, key)
                return (
                  <button key={key} aria-pressed={key === method} onClick={() => choose(key)}>
                    <span>{name}</span>
                    <span className="fd-track" aria-hidden="true">
                      <i style={{ width: (100 * solved) / n + '%' }} />
                      <i style={{ width: (100 * unread) / n + '%' }} />
                    </span>
                    <b>
                      {solved}/{n}
                    </b>
                    <span className="ca-alt">
                      {' '}
                      · {unread} with unclear answers · {n - solved - unread} missed
                    </span>
                  </button>
                )
              })}
            </div>
            <div className="ca-key" aria-hidden="true">
              <span>Both right</span>
              <span>Unclear in pair</span>
              <span>Missed</span>
            </div>
          </div>
          <div className="fd-answer" aria-live="polite">
            <div className="sh-kicker">
              {label} · {2 * n} pictures
            </div>
            <h3>Did Astra follow the eyes?</h3>
            <Targets title="Head and eyes agree" items={active.same} />
            <Targets title="Head and eyes disagree" items={active.opposite} />
            <p>
              Each mark is one photo. Astra picked an object <b>{active.answered} times</b> and{' '}
              {misses === 0
                ? 'never said “unclear”.'
                : misses === 1
                  ? 'said “unclear” once.'
                  : 'said “unclear” ' + misses + ' times.'}{' '}
              Its choice matched the head instruction <b>{active.head} times</b>.
            </p>
          </div>
        </div>
        <div className="fd-find">
          <p>{notes[method]} The objects and the question stayed the same.</p>
          <p>
            <b>Before using a shelf camera</b>, test with people looking away from their head direction.
            At quarter detail Astra answered all 36 pictures and solved just one pair.
          </p>
        </div>
        <Pairs items={items} method={method} />
        <details className="sh-detail">
          <summary>What changed between these tests?</summary>
          <p>
            We used 18 new settings from the same tabletop study, with two named targets at each. We gave
            no examples. The original photographs contain small differences in pose. The actor followed
            instructions without an eye tracker. These counts cannot establish a minimum face width for a
            store.
          </p>
          <p>
            With the eyes covered, Astra lost {data.comparisons.eyes_vs_lower.lost} pairs it had solved
            with the lower face covered and gained none. Quarter detail lost{' '}
            {data.comparisons.quarter_vs_native.lost} compared with the original and gained none. These
            are the two comparisons chosen in advance.
          </p>
          <p>
            At setting 13 a wooden fingertip extends into the face region. We left those pixels unchanged
            and shifted the lower strip to avoid it. Choose “Omit pair 13” to repeat the comparison
            without it.
          </p>
          <p>
            <a href="https://aclanthology.org/2026.findings-acl.504/" target="_blank" rel="noreferrer">
              Zhang et al. · Findings of ACL 2026 <ExternalLink size={13} />
            </a>
          </p>
        </details>
        <div className="sh-line">
          <a className="text-btn" href={episodeLink(start) + '&part=examples'}>
            Compare labelled examples <ArrowRight size={15} />
          </a>
          <a className="text-btn" href={episodeLink(start) + '&part=elevation'}>
            Test 50 people <ArrowRight size={15} />
          </a>
          <button
            className="btn small-btn"
            onClick={() => downloadJson(data, 'Sightline-face-detail.json')}
          >
            <Download />
            All 180 readings
          </button>
        </div>
      </section>
    </div>
  )
}
