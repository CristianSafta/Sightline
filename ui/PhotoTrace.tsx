import { useEffect, useState } from 'react'
import { ArrowUpRight, ChevronLeft, ChevronRight } from 'lucide-react'
import { Editor } from './Calibration'
import type { Layout } from './api'
import { Dialog, Spinner, Notice } from './kit'
import { prepareShot, type PhotoItem, type PhotoResult, type Shot } from './photo'
import { zoneName } from './utils'

type Props = {
  items: PhotoItem[]
  grid: Layout
  close: () => void
  open?: (i: number) => void
  paired?: (PhotoResult | undefined)[]
} & (
  | { filter: string; check?: never }
  | { filter?: never; check: { indices: number[]; title: string; targets: readonly string[] } }
)
function name(grid: Layout, zone: string) {
  if (zone === 'shelf') return 'On shelf'
  if (zone === 'off') return 'Outside bay'
  return (zone.length === 2 ? zone + ' · ' : '') + zoneName(grid, zone)
}

function Frame({ item, grid, result }: { item: PhotoItem; grid: Layout; result: PhotoResult }) {
  const [shot, set] = useState<Shot | null>()
  useEffect(() => {
    let gone = false
    prepareShot(item.file)
      .then((s) => {
        if (!gone) set(s.digest === item.digest ? s : null)
      })
      .catch(() => {
        if (!gone) set(null)
      })
    return () => {
      gone = true
    }
  }, [item])
  if (shot === undefined) return <Spinner label="Opening marked photo…" />
  if (!shot)
    return (
      <Notice tone="warn">
        The original photo changed or is unavailable. Its estimate has been kept.
      </Notice>
    )
  return (
    <Editor
      media={shot}
      source={'data:image/jpeg;base64,' + shot.image}
      layout={{ ...grid, head: item.head! }}
      mode="head"
      pick={result.zone}
      point={result.point}
      changeMode={() => {}}
      setLayout={() => {}}
      readOnly
    />
  )
}

export function PhotoTrace({ items, grid, filter, close, open, check, paired }: Props) {
  const title = check ? check.title : name(grid, filter)
  const matches =
    check?.indices ??
    items.flatMap((item, i) => {
      const zone = item.result?.zone
      return zone && (filter === 'shelf' ? zone.length === 2 : filter === zone) ? [i] : []
    })
  const [at, show] = useState(0)
  const index = matches[at]
  const [showLocal, toggle] = useState(true)
  const item = items[index]
  const local = paired?.[index]
  const result = showLocal && local ? local : item.result!
  return (
    <Dialog title={title} className="shelf-report photo-trace" close={close}>
      <div className="dialog-body stack-gap">
        <div className="trace-controls">
          <button
            className="icon"
            aria-label="Previous matching photo"
            onClick={() => show(at - 1)}
            disabled={!at}
          >
            <ChevronLeft />
          </button>
          <select aria-label="Matching photo" value={at} onChange={(e) => show(Number(e.target.value))}>
            {matches.map((n, i) => (
              <option key={n} value={i}>
                Photo {n + 1} · {i + 1} of {matches.length} matching
              </option>
            ))}
          </select>
          <button
            className="icon"
            aria-label="Next matching photo"
            onClick={() => show(at + 1)}
            disabled={at + 1 === matches.length}
          >
            <ChevronRight />
          </button>
        </div>
        {local && (
          <div>
            <div className="switcher" role="group" aria-label="Estimate to highlight">
              <button aria-pressed={showLocal} onClick={() => toggle(true)}>
                Gaze-LLE
              </button>
              <button aria-pressed={!showLocal} onClick={() => toggle(false)}>
                Imported
              </button>
            </div>
            <p>
              Local · <b>{name(grid, local.zone)}</b> · Imported · <b>{name(grid, item.result!.zone)}</b>
            </p>
          </div>
        )}
        <Frame key={index} item={item} grid={grid} result={result} />
        <div role="status">
          <h3>
            Photo {index + 1} · {name(grid, result.zone)}
          </h3>
          {check && (
            <p>
              <strong>Intended target</strong> · {name(grid, check.targets[index])}
            </p>
          )}
          <p>{result.reason}</p>
          <small>
            {result.model} · {local ? 'Paired' : check ? 'Check' : 'Counts'} JSON contains no source
            photo.
          </small>
        </div>
      </div>
      <div className="dialog-footer">
        <button className="btn" onClick={close}>
          {check ? 'Back to check' : 'Back to counts'}
        </button>
        {open && (
          <button className="btn primary" onClick={() => open(index)}>
            View in survey <ArrowUpRight />
          </button>
        )}
      </div>
    </Dialog>
  )
}
