import { useState } from 'react'
import { ArrowRight, Download } from 'lucide-react'
import type { Layout } from './api'
import { cameraCoverage, type CameraScore } from './cameraCheck'
import { checkName } from './CheckTargets'
import { Dialog, Notice } from './kit'
import { selectionCounts, selectionSummary, type PhotoItem } from './photo'
import { PhotoTrace } from './PhotoTrace'
import { LocalPairPanel } from './LocalPairPanel'
import type { LocalPair } from './useLocalPair'
import type { Resolution } from './pairPolicy'
import { downloadJson } from './portable'
import { downloadGrid } from './shelfGrid'
import './cameraCoverage.css'

type Props = {
  items: PhotoItem[]
  targets: readonly string[]
  grid: Layout
  close: () => void
  back: () => void
  example?: boolean
  pair?: LocalPair
  available?: boolean
}

const ratio = (n: number, d: number) => (d ? n + ' / ' + d : 'Untested')

function Coverage({ report, grid }: { report: ReturnType<typeof cameraCoverage>; grid: Layout }) {
  const { score, selected_by_target: selected, pending_by_target: pending } = report
  return (
    <section className="camera-coverage" aria-label="Selection coverage">
      <div className="section-top wrap">
        <h3>Skipped or pending by target</h3>
        <button
          className="text-btn"
          onClick={() => downloadJson(report, 'sightline-camera-coverage.json')}
        >
          <Download /> Coverage JSON
        </button>
      </div>
      <ul>
        {Object.entries(pending).map(([id, count]) =>
          count ? (
            <li key={id}>
              <span>{id === 'unknown' ? 'No known target' : checkName(grid, id)}</span>
              <b>
                {count} of {selected[id]}
              </b>
            </li>
          ) : null,
        )}
      </ul>
      {!!selected.off && (
        <p>
          {score.outside.scorable ? (
            <>
              Recorded false shelf calls among outside photos ·{' '}
              <b>{ratio(score.falseShelf, score.outside.scorable)} completed</b> ·{' '}
              <b>{ratio(score.falseShelf, selected.off)} selected</b>
            </>
          ) : (
            'False shelf calls are untested. No outside photo has a result.'
          )}
        </p>
      )}
      <small>
        Missing results receive no score. Coverage JSON includes the score and the selected and missing
        counts for every target.
      </small>
    </section>
  )
}

function nextTest(s: CameraScore, grid: Layout) {
  if (s.pending)
    return 'Partial check. Missing results can change the picture. Review the skipped and waiting photos.'
  if (!s.scorable) return 'No known targets were scored. Repeat with recorded instructions.'
  if (!s.outside.scorable) return 'Add instructed looks outside the bay to measure false shelf calls.'
  if (!s.shelf.scorable)
    return 'Include known shelf targets to check which zones this view can distinguish.'
  if (s.falseShelf)
    return 'Some looks outside were counted on the shelf. Test more looks away before comparing products.'
  const missing = s.zones.find((z) => z.id !== 'off' && z.intended && !z.matched)
  if (missing)
    return (
      'No intended look at ' +
      checkName(grid, missing.id) +
      ' was recovered. Repeat with new volunteers before trusting a zero here.'
    )
  const absent = s.zones.filter((z) => !z.intended)
  if (absent.length)
    return (
      'Untested zones include ' +
      absent
        .slice(0, 3)
        .map((z) => z.id)
        .join(', ') +
      '. Include these targets in a new check.'
    )
  return 'Repeat with separate volunteers at the same camera position. Compare missed targets and false calls before deciding how much detail to show.'
}

export function CameraResults({ items, targets, grid, close, back, example, pair, available }: Props) {
  const [trace, open] = useState<{ title: string; indices: number[]; paired?: boolean }>()
  const running = pair?.running
  const [level, choose] = useState<Resolution>('cell')
  if (trace)
    return (
      <PhotoTrace
        items={items}
        grid={grid}
        check={{ ...trace, targets }}
        paired={trace.paired ? pair?.results : undefined}
        close={() => open(undefined)}
      />
    )
  const anchor = items.find((item) => item.result)!
  const first = anchor.result!
  const pairs = items.map((item, i) => ({ target: targets[i], prediction: item.result?.zone ?? null }))
  const coverage = cameraCoverage(grid, pairs)
  const { score: s, selected_known: known } = coverage
  const selection = selectionCounts(items)
  const observation = {
    schema: 'sightline-camera-check-v1',
    source: example ? 'synthetic' : 'operator',
    rows: grid.rows,
    cols: grid.cols,
    method: first.method,
    model: first.model,
    version: first.version,
    selection,
    score: s,
  }
  const { shelf, outside } = s
  const links = (title: string, test: (target: string, prediction: string) => boolean) => {
    const indices = pairs.flatMap(({ target: t, prediction: p }, i) =>
      t !== 'unknown' && p && test(t, p) ? [i] : [],
    )
    return { title, indices }
  }
  const metrics: [string, string, (t: string, p: string) => boolean][] = [
    ['correct', 'Correct estimates', (t, p) => t === p],
    ['wrong', 'Wrong estimates', (t, p) => t !== p && p !== 'unknown'],
    ['unknown', 'Withheld estimates', (_, p) => p === 'unknown'],
  ]
  const analyzed = s.total - s.pending
  return (
    <Dialog
      title="Camera check results"
      close={pair?.running ? pair.stop : close}
      className="shelf-report camera-results"
    >
      <div className="dialog-body stack-gap">
        <div>
          <div className="section-top wrap">
            <h3>{example ? 'Synthetic targets' : 'Volunteer instructions'}</h3>
            <span className="badge">
              {s.pending ? 'Partial check' : 'Camera check'} · {grid.rows} × {grid.cols}
            </span>
          </div>
          <p>
            {first.model} · {first.version}
          </p>
          <small>{selectionSummary({ photos: analyzed, selection })}</small>
        </div>
        {pair && !example && first.method === 'manual' && (
          <LocalPairPanel {...{ items, grid, targets, pair, available, level, choose }} trace={open} />
        )}
        <div>
          <h3>
            Scored {s.pending ? s.scorable + ' of ' : ''}
            {known} {known === 1 ? 'photo' : 'photos'} with known targets
          </h3>
          <div className="camera-metrics">
            {metrics.map(([label, title, test]) => {
              const link = links(title, test)
              const count = link.indices.length
              return (
                <button key={label} disabled={!count || running} onClick={() => open(link)}>
                  <strong>{count}</strong> {label} {!!count && <ArrowRight />}
                </button>
              )
            })}
          </div>
          {!!s.unscorable && (
            <p>
              {s.unscorable} {s.unscorable === 1 ? 'photo had' : 'photos had'} no scorable target.
              Excluded from the scores below.
            </p>
          )}
        </div>
        <div>
          <div className="camera-rates">
            <div>
              <span>Shelf answered</span>
              <strong>{ratio(shelf.scorable - shelf.withheld, shelf.scorable)}</strong>
            </div>
            <div>
              <span>Outside answered</span>
              <strong>{ratio(outside.scorable - outside.withheld, outside.scorable)}</strong>
            </div>
            <div>
              <span>False shelf calls</span>
              <strong>{ratio(s.falseShelf, outside.scorable)}</strong>
            </div>
          </div>
          <p>
            These rates use completed photos only. Answered includes mistakes. False shelf calls count
            outside targets assigned to any shelf zone.
          </p>
        </div>
        {!!s.pending && <Coverage report={coverage} grid={grid} />}
        <div className="camera-table">
          <h3>Did the same photos match?</h3>
          <p>
            Choose a count to inspect its photos. Intended and assigned can agree even when the photos
            differ.
          </p>
          <table>
            <thead>
              <tr>
                <th scope="col">Zone</th>
                <th scope="col">Intended</th>
                <th scope="col">Assigned</th>
                <th scope="col">Right</th>
                <th scope="col">Unknown</th>
              </tr>
            </thead>
            <tbody>
              {s.zones.map(({ id, intended, predicted, matched, withheld }) => {
                const label = checkName(grid, id)
                const counts: [number, string, (target: string, prediction: string) => boolean][] = [
                  [intended, 'Intended', (t) => t === id],
                  [predicted, 'Assigned', (_, p) => p === id],
                  [matched, 'Right', (t, p) => t === id && p === id],
                  [withheld, 'Unknown', (t, p) => t === id && p === 'unknown'],
                ]
                return (
                  <tr key={id}>
                    <th scope="row">
                      {label}
                      {!intended && <small>Untested</small>}
                    </th>
                    {counts.map(([count, kind, test]) => {
                      const title = kind + ' · ' + label
                      return (
                        <td key={kind}>
                          {count ? (
                            <button
                              aria-label={title + ' · ' + count}
                              disabled={running}
                              onClick={() => open(links(title, test))}
                            >
                              {count}
                            </button>
                          ) : (
                            <span>0</span>
                          )}
                        </td>
                      )
                    })}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <Notice tone={s.wrong || s.withheld || s.pending ? 'warn' : 'info'}>{nextTest(s, grid)}</Notice>
        <small>
          {example ? 'These targets come from the animation. ' : 'The operator supplied the targets. '}
          Instructions cannot verify actual eye movement. This check stays out of the survey library.
          Check JSON contains aggregate scores and the target-by-estimate table. No pictures or
          filenames. Use Grid JSON to keep the shelf corners and image size for the next set.
        </small>
      </div>
      <div className="dialog-footer">
        <button className="btn" onClick={back} disabled={running}>
          {example ? 'Back to counts' : 'Back to photos'}
        </button>
        <button
          className="btn"
          onClick={() => downloadGrid(grid, { width: anchor.width!, height: anchor.height! })}
        >
          <Download /> Grid JSON
        </button>
        <button
          className="btn primary"
          onClick={() => downloadJson(observation, 'sightline-camera-check.json')}
        >
          <Download /> Check JSON
        </button>
      </div>
    </Dialog>
  )
}
