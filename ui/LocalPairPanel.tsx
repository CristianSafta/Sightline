import { Download, ScanLine } from 'lucide-react'
import type { Layout } from './api'
import type { LocalPair } from './useLocalPair'
import type { PhotoItem } from './photo'
import { pairReport, scorePairs, type Resolution } from './pairPolicy'
import { PairScores } from './PairScores'
import { Notice } from './kit'
import { downloadJson } from './portable'

type Props = {
  items: PhotoItem[]
  grid: Layout
  targets: readonly string[]
  pair: LocalPair
  available?: boolean
  level: Resolution
  choose: (value: Resolution) => void
  trace: (selection: { title: string; indices: number[]; paired: true }) => void
}

export function LocalPairPanel({ items, grid, targets, pair, trace, available, level, choose }: Props) {
  const {
    remaining,
    completed,
    current,
    total,
    running,
    stopping,
    cancelled,
    unavailable,
    error,
    results,
  } = pair
  const manual = items.find((item) => item.result)?.result
  const local = results.find((v) => v)
  const observations = items.map((item, i) => ({
    target: targets[i],
    manual: item.result?.zone ?? null,
    local: results[i]?.zone ?? null,
  }))
  const report = local && manual && pairReport(grid, observations, { manual, local })
  if (!total) return null
  return (
    <section className="pair-panel" aria-label="Local comparison">
      <div className="section-top wrap">
        <h3>Compare the same photos</h3>
        {report && (
          <button
            type="button"
            className="text-btn"
            disabled={running}
            onClick={() => downloadJson(report, 'sightline-camera-paired.json')}
          >
            <Download /> Paired JSON
          </button>
        )}
      </div>
      <p>
        Gaze-LLE uses each imported photo and its confirmed head box on this computer. The target and
        imported answer stay out of the request. No API charges.
      </p>
      {running ? (
        <div className="pair-running">
          <span role="status">
            Photo {current! + 1} · {completed} / {total} paired
            {stopping && ' · Stopping after this photo…'}
          </span>
          <button type="button" className="btn" onClick={pair.stop}>
            {stopping ? 'Cancel current photo' : 'Stop after this photo'}
          </button>
        </div>
      ) : remaining && !available ? (
        <Notice tone="warn">
          The local model is unavailable. Completed comparisons are still here.
        </Notice>
      ) : remaining ? (
        <button type="button" className="btn" onClick={pair.run}>
          <ScanLine />
          Run Gaze-LLE on {remaining} imported {remaining === 1 ? 'photo' : 'photos'}
        </button>
      ) : null}
      {cancelled !== null && (
        <Notice>
          Stopped waiting for Photo {cancelled + 1}. The local model may still be processing it. Retry to
          include this photo.
        </Notice>
      )}
      {!running && unavailable.length > 0 && (
        <Notice tone="warn">
          Still unpaired · {unavailable.map((index) => 'Photo ' + (index + 1)).join(', ')}. Check the
          original files and confirmed head boxes, then retry. Completed pairs are kept.
        </Notice>
      )}
      {error && <Notice tone="error">{error} Retry to continue with the remaining photos.</Notice>}
      {report && !running && (
        <>
          <p role="status">
            <b>
              {report.completed} of {report.selected} paired
            </b>{' '}
            · {report.missing_manual} without an import · {report.missing_local} awaiting Gaze-LLE
          </p>
          <PairScores
            level={level}
            choose={choose}
            selected={report.selected}
            rows={grid.rows}
            cols={grid.cols}
            joint={report.joint}
            selectedOutside={report.selected_by_target.off}
            reader="Imported"
            inspect={(kind, resolution) => {
              const [key, title] = (
                {
                  removed: ['wrongRemoved', 'Mistakes withheld'],
                  lost: ['correctLost', 'Correct answers lost'],
                  shared: ['sharedWrongShelf', 'Same wrong shelf call'],
                } as const
              )[kind]
              const indices = observations.flatMap(({ target, manual, local }, i) => {
                if (!manual || !local) return []
                const { diagnostics } = scorePairs(
                  grid,
                  [{ target, manual, local, count: 1 }],
                  resolution,
                )
                return diagnostics[key] ? [i] : []
              })
              trace({ title: title + ' · ' + resolution, indices, paired: true })
            }}
          />
          <small>
            {local.model} · {local.version}. Paired JSON contains combined counts at the original grid
            size. Imports cannot verify who supplied the answers. Check JSON below still covers imports
            alone.
          </small>
        </>
      )}
    </section>
  )
}
