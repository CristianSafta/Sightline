import { useState, type CSSProperties } from 'react'
import {
  ArrowRight,
  ChartNoAxesColumn,
  ChevronDown,
  EyeOff,
  CircleHelp,
  MapPin,
  MousePointerClick,
  ScanSearch,
  X,
} from 'lucide-react'
import { type Study, type Run, runName } from './api'
import { type PlayerControls, type Selection } from './Player'
import {
  clamp,
  clock,
  contiguous,
  keyColor,
  focusWindow,
  middle,
  percent,
  refName,
  unscoredShelfTime,
  seconds,
  zoneName,
} from './utils'

type FocusProps = { study: Study; run: Run; select: Selection; controls: PlayerControls }

export function Attention({ study, run, select, controls }: FocusProps) {
  const [share, setShare] = useState(false)
  const { media, layout } = study
  const metrics = run.metrics!
  const d = metrics.durations
  const ranked = Object.keys(study.polygons).sort((a, b) => d[b] - d[a])
  const total = media.duration_ms
  const unresolved = d.unknown === total
  const ids = [
    ['On shelf', metrics.on_shelf_ms, 'on'],
    ['Off shelf', d.off, 'away'],
    ['Unknown', d.unknown, 'unknown'],
  ] as const
  const value = (ms: number) => (share ? percent(ms / total, (100 * ms) % total ? 1 : 0) : seconds(ms))
  const highlight = select.hover ?? select.active
  const current = run.result!.observations[focusWindow(study, controls.time)]
  return (
    <section className="panel attention">
      <div className="section-top">
        <h2>Attention by zone</h2>
        <div className="switcher" role="group" aria-label="Duration display">
          <button onClick={() => setShare(false)} aria-pressed={!share}>
            Time
          </button>
          <button onClick={() => setShare(true)} aria-pressed={share} title="Share of the whole clip">
            %
          </button>
        </div>
      </div>
      <div className="breakdown">
        <div className="split-values">
          {ids.map(([title, duration, id]) => (
            <button
              key={id}
              disabled={id === 'on'}
              className={highlight === (id === 'away' ? 'off' : id) ? 'focused' : ''}
              onClick={() => select.onSelect(id === 'away' ? 'off' : id)}
            >
              <span>
                <span className={'legend-key ' + id} />
                {title}
              </span>
              <b>{value(duration)}</b>
            </button>
          ))}
        </div>
        <div className="stack">
          {ids.map(([_, duration, id]) => (
            <div key={id} className={id} style={{ width: percent(duration / total, 3) }} />
          ))}
        </div>
      </div>
      {unresolved ? (
        <div className="no-estimates" role="status">
          <EyeOff />
          <h3>No target could be resolved</h3>
          <p>
            Every sample is unknown. The shopper may have looked at the shelf, but there is too little
            evidence to assign time to any product.
          </p>
          <button className="text-btn" onClick={() => controls.jump(0)}>
            Inspect the first sample <ArrowRight />
          </button>
        </div>
      ) : (
        <>
          <div className="zone-heading">
            <span>Shelf zones</span>
            <span>{share ? 'Share of clip' : 'Looking time'}</span>
          </div>
          <div className="rank-list">
            {ranked.map((id) => (
              <button
                key={id}
                aria-label={id + ' ' + zoneName(layout, id) + ' ' + value(d[id])}
                aria-pressed={select.active === id}
                onClick={() => select.onSelect(id)}
                onPointerEnter={() => select.onHover(id)}
                onPointerLeave={() => select.onHover(null)}
                className={
                  'zone-row' +
                  (highlight === id ? ' focused' : '') +
                  (current.zone === id ? ' current' : '')
                }
                style={{ '--color': keyColor(id, layout) } as CSSProperties}
              >
                <span className="id-tag">{id}</span>
                <span className="zone-summary">
                  <span className="zone-title">{zoneName(layout, id)}</span>
                  <span className="bar">
                    <span style={{ width: percent(d[id] / Math.max(d[ranked[0]], 1), 3) }} />
                  </span>
                </span>
                <b>{value(d[id])}</b>
              </button>
            ))}
          </div>
          <div className="panel-foot">
            {select.active ? (
              <>
                <MapPin />
                <span>
                  {zoneName(layout, select.active)} · {value(d[select.active])}
                </span>
                <button
                  aria-label="Clear zone"
                  className="icon"
                  onClick={() => select.onSelect(select.active!)}
                >
                  <X />
                </button>
              </>
            ) : (
              <>
                <MousePointerClick />
                <span>Choose a zone to find its first appearance.</span>
              </>
            )}
          </div>
        </>
      )}
    </section>
  )
}

export function Timeline({
  study,
  run,
  select,
  controls,
  comparison,
  chooseComparison,
  review,
}: FocusProps & {
  comparison: string
  chooseComparison: (x: string) => void
  review: () => void
}) {
  const { time, jump } = controls
  const duration = study.media.duration_ms
  const obs = run.result!.observations
  const ix = focusWindow(study, time)
  const current = obs[ix]
  const others = study.runs.filter((r) => r.status === 'done' && r.id !== run.id)
  const other = others.find((r) => r.id === comparison)
  const label = other ? runName(other) : refName(study)
  const compare = other?.result?.observations.map((o) => o.zone) ?? study.reference
  const [a, b] = contiguous(study, run, ix, compare)
  const currentTarget = compare[ix]
  const matches = currentTarget === current.zone
  const [inspect, setInspect] = useState<{ ix: number; row: number } | null>(null)
  const lanes = [obs.map((o) => o.zone), compare]
  const focus = select.hover ?? select.active
  const ticks = Array.from({ length: 6 }, (_, i) => (i * duration) / 5)
  const annotated = compare.some((x) => x !== null)
  return (
    <section className="panel timeline">
      <div className="section-top">
        <h2>Timeline</h2>
        {others.length > 0 ? (
          <label className="compare-to">
            Compare with
            <span className="select-box">
              <select
                aria-label="Compare with"
                value={other?.id ?? 'reference'}
                onChange={(e) => chooseComparison(e.target.value)}
              >
                <option value="reference">{refName(study)} labels</option>
                {others.map((r, i) => (
                  <option value={r.id} key={r.id}>
                    {runName(r)} · {r.bundled ? 'Sample' : 'Run ' + (others.length - i)}
                  </option>
                ))}
              </select>
              <ChevronDown size={13} />
            </span>
          </label>
        ) : (
          <button className="text-btn" onClick={review}>
            <ScanSearch size={15} />
            {study.reference_kind === 'scripted' ? 'Inspect samples' : 'Review labels'}
          </button>
        )}
      </div>
      <div className="lanes">
        <div className="lane-names">
          <span>{runName(run)}</span>
          <span>{label}</span>
        </div>
        <div className="lane-track" onPointerLeave={() => setInspect(null)}>
          <div className="ticks">
            {ticks.map((t) => (
              <span key={t}>{clock(t, duration % 5000 === 0 ? 0 : 1)}</span>
            ))}
          </div>
          {lanes.map((values, lane) => (
            <div className="lane" key={lane}>
              {lane === 1 && !annotated ? (
                <button className="add-labels" onClick={review}>
                  + Add reference labels
                </button>
              ) : (
                values.map((id, i) => {
                  const [start, end] = study.windows[i]
                  const text = zoneName(study.layout, id)
                  return (
                    <button
                      aria-label={(lane === 0 ? 'Estimate' : label) + ' at ' + clock(start) + ' ' + text}
                      key={i}
                      onClick={() => jump(i)}
                      onPointerEnter={() => setInspect({ ix: i, row: lane })}
                      tabIndex={ix === i ? 0 : -1}
                      onKeyDown={(e) => {
                        if (
                          e.ctrlKey ||
                          e.altKey ||
                          e.metaKey ||
                          !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)
                        )
                          return
                        e.preventDefault()
                        const next =
                          e.key === 'Home'
                            ? 0
                            : e.key === 'End'
                              ? values.length - 1
                              : clamp(i + (e.key === 'ArrowRight' ? 1 : -1), 0, values.length - 1)
                        jump(next)
                        const cell = e.currentTarget.parentElement?.children[next]
                        if (cell instanceof HTMLButtonElement) cell.focus({ preventScroll: true })
                      }}
                      className={
                        (id === 'unknown' ? 'unknown ' : '') +
                        (i === 0 || id !== values[i - 1] ? 'first ' : '') +
                        (i === values.length - 1 || id !== values[i + 1] ? 'last ' : '') +
                        (ix === i ? 'playing' : '')
                      }
                      style={{
                        width: percent((end - start) / duration, 5),
                        opacity: focus && id !== focus ? 0.24 : 1,
                        backgroundColor: keyColor(id, study.layout),
                      }}
                    />
                  )
                })
              )}
            </div>
          ))}
          <div className="playhead" style={{ left: percent(time / duration, 5) }} />
          {inspect && (
            <div
              className="lane-tip"
              style={{
                left: percent(
                  Math.max(0.17, Math.min(0.83, middle(study.windows[inspect.ix]) / duration)),
                  3,
                ),
              }}
            >
              {clock(study.windows[inspect.ix][0])} ·{' '}
              {zoneName(study.layout, lanes[inspect.row][inspect.ix])}
            </div>
          )}
        </div>
      </div>
      <div className="instant">
        <div className="section-top small">
          <h3>
            <span className="dot" style={{ background: keyColor(current.zone, study.layout) }} />
            {zoneName(study.layout, current.zone)}{' '}
            <span className="muted mono">
              {clock(a)} – {clock(b)}
            </span>
          </h3>
          {currentTarget && (
            <span
              className={
                'match ' +
                (currentTarget === 'unknown' || current.zone === 'unknown'
                  ? 'neutral'
                  : matches
                    ? 'agree'
                    : 'differ')
              }
            >
              {currentTarget === 'unknown' || current.zone === 'unknown'
                ? 'Inconclusive'
                : matches
                  ? 'Match'
                  : 'Different'}
            </span>
          )}
        </div>
        <p>{current.reason}</p>
        {currentTarget && !matches && (
          <span className="alt-label">
            {label} target · {zoneName(study.layout, currentTarget)}
          </span>
        )}
      </div>
    </section>
  )
}

export function Quality({
  run,
  study,
  open,
  review,
}: {
  run: Run
  study: Study
  open: () => void
  review: () => void
}) {
  const m = run.metrics!
  const unscored = unscoredShelfTime(m)
  const scripted = study.reference_kind === 'scripted'
  return (
    <section className="panel quality">
      <div className="section-top">
        <h2>{scripted ? 'Scripted targets' : 'Model check'}</h2>
        <button className="icon" aria-label="How scoring works" onClick={open}>
          <CircleHelp />
        </button>
      </div>
      {m.scored > 0 ? (
        <>
          <div className="quality-pair">
            <div>
              <span>Scorable samples</span>
              <b>
                {m.scored} / {study.windows.length}
              </b>
              <small>
                {m.answered} answered · {percent(m.coverage)} coverage
              </small>
            </div>
            <div>
              <span>Correct answers</span>
              <b>{m.answered ? m.correct + ' / ' + m.answered : '—'}</b>
              <small>{m.answered ? percent(m.accuracy) + ' accuracy' : 'No answered cases'}</small>
            </div>
          </div>
          <p>
            {scripted ? 'Scored against the animation script.' : 'Scored against your current labels.'}
            {unscored > 0
              ? ' Shelf totals include ' +
                seconds(unscored) +
                ' from ' +
                (scripted ? 'transitions.' : 'unscored samples.')
              : m.answered
                ? ' Unclear labels are excluded.'
                : ' Accuracy is undefined with no answers.'}
          </p>
          <button className="text-btn" onClick={open}>
            View comparison <ArrowRight size={15} />
          </button>
        </>
      ) : (
        <>
          <div className="empty-small">
            <ChartNoAxesColumn />
            <p>Label the clip to measure accuracy and coverage for this run.</p>
          </div>
          <button className="text-btn" onClick={review}>
            Review clip <ArrowRight size={15} />
          </button>
        </>
      )}
    </section>
  )
}
