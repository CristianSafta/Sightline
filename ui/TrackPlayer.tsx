import { useEffect, useId, useState, useRef } from 'react'
import { ChevronLeft, ChevronRight, Pause, Play, ScanLine } from 'lucide-react'
import { LocalImage, reveal } from './clipMedia'
import {
  boxStyle,
  describe,
  gapText,
  marker,
  peek,
  picks,
  seconds,
  shift,
  strategies,
  strategyNames,
  type Box,
  type Strategy,
} from './trackView'
import type { TrackSession } from './trackVideo'

type Props = { session: TrackSession; detail: Box; mode: Strategy; setMode: (next: Strategy) => void }

function Plot({ session, index }: { session: TrackSession; index: number }) {
  const { samples } = session
  const last = samples.length - 1
  // The scrubber advances by sample. Playback uses real presentation times.
  const pos = (i: number) => (1000 * i) / last
  const offsets = samples.map(({ observation: s }) =>
    s.status === 'observed' ? Math.hypot(s.dx, s.dy) : null,
  )
  const high = Math.max(0.001, ...offsets.map((d) => d ?? 0))
  let line = ''
  const gaps = []
  for (const [i, d] of offsets.entries()) {
    const x = pos(i)
    if (d === null) {
      const l = i ? (pos(i - 1) + x) / 2 : x
      const r = i < last ? (x + pos(i + 1)) / 2 : x
      gaps.push(<rect key={i} x={l} y="0" width={r - l} height="46" fill="#f8d995" />)
    } else {
      const y = 42 - (38 * d) / high
      line += (offsets[i - 1] == null ? 'M' : 'L') + x + ' ' + y + 'h.01'
    }
  }
  return (
    <svg viewBox="0 0 1000 46" preserveAspectRatio="none" aria-hidden="true">
      {gaps}
      <path
        d={line}
        stroke="var(--blue)"
        fill="none"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="2"
        vectorEffect="non-scaling-stroke"
      />
      <line x1={pos(index)} y1="0" x2={pos(index)} y2="46" stroke="#153765" strokeWidth="2.5" />
    </svg>
  )
}

export function TrackPlayer({ session, detail, mode, setMode }: Props) {
  const { samples, width, height } = session
  const { peak, firstGap, missing, counts } = peek(session)
  const last = samples.length - 1
  const [index, select] = useState(peak)
  const [markers, mark] = useState(false)
  const [from, play] = useState<number | null>(null)
  const playing = from !== null
  const picture = useRef<HTMLDivElement>(null)
  const jump = (i: number, show = false) => {
    play(null)
    select(i)
    if (show) reveal(picture.current)
  }
  const sample = samples[index]
  const current = sample.observation
  const status = gapText(current.status)
  const point = marker(session, detail, current)
  const pick = picks(session, mode)
  const axis = useId()
  useEffect(() => {
    if (from === null) return
    let raf = 0,
      at = from
    const start = performance.now()
    const tick = (now: number) => {
      const time = samples[from].actualSeconds + (now - start) / 1000
      while (at < last && samples[at + 1].actualSeconds <= time) at++
      select(at)
      if (at === last) play(null)
      else raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [samples, last, from])
  const change = (next: Strategy) => {
    play(null)
    setMode(next)
  }
  const seen = (i: number) => samples[i].observation
  return (
    <>
      <div className="act-main track-review">
        <figure className="panel act-stage">
          <header className="act-row">
            <h2>
              {seconds(sample.actualSeconds)}{' '}
              <small>
                · {index + 1} / {samples.length}
              </small>
            </h2>
            <button className="btn small" aria-pressed={markers} onClick={() => mark(!markers)}>
              <ScanLine />
              Marker
            </button>
          </header>
          <div className="track-bg" ref={picture}>
            <div
              className="track-image"
              style={{
                aspectRatio: width + '/' + height,
                maxWidth: Math.min(1400, Math.round((462 * width) / height)) + 'px',
              }}
            >
              <LocalImage
                key={index}
                png={sample.sharp ?? sample.png}
                alt={'Sample ' + (index + 1) + '. ' + status + '.'}
              />
              {markers && point && <span className="track-box" style={boxStyle(session, point)} />}
            </div>
          </div>
          <div className="track-scrub">
            <div className="act-row">
              <div className="inline">
                <button
                  className="btn small"
                  aria-label="Previous sample"
                  disabled={index === 0}
                  onClick={() => jump(index - 1)}
                >
                  <ChevronLeft />
                </button>
                <button
                  className="btn small"
                  aria-label={playing ? 'Pause samples' : 'Play samples'}
                  onClick={() => {
                    if (playing) play(null)
                    else {
                      const i = index === last ? 0 : index
                      select(i)
                      play(i)
                    }
                  }}
                >
                  {playing ? <Pause /> : <Play />}
                </button>
                <button
                  className="btn small"
                  aria-label="Next sample"
                  disabled={index === last}
                  onClick={() => jump(index + 1)}
                >
                  <ChevronRight />
                </button>
              </div>
              <span className="track-displacement" data-gap={!point}>
                {point ? describe(shift(session, current)) : status}
              </span>
            </div>
            <div className="track-plot">
              <Plot session={session} index={index} />
              <input
                type="range"
                aria-label="Clip sample"
                min="1"
                max={samples.length}
                value={index + 1}
                aria-valuetext={seconds(sample.actualSeconds) + ', ' + status}
                aria-describedby={axis}
                onChange={(e) => jump(e.currentTarget.valueAsNumber - 1)}
              />
            </div>
            <div className="act-row track-axis" id={axis}>
              <span>Shift from start · frame fractions</span>
              <span>Gap · no match</span>
            </div>
          </div>
        </figure>
        <aside className="panel track-outcome">
          <header>
            <span className="tiny">Local print tracker</span>
            <h2>
              {counts.observed} of {samples.length} matched
            </h2>
          </header>
          <div className="track-events">
            {[
              { i: 0, title: 'Start' },
              { i: peak, title: 'Largest shift' },
              ...(firstGap === null ? [] : [{ i: firstGap, title: 'First gap' }]),
              { i: last, title: 'Last sample' },
            ].map(({ i, title }) => (
              <button
                key={title}
                onClick={() => jump(i, true)}
                aria-label={title}
                aria-pressed={index === i}
              >
                <b>{title}</b>
                <time>{seconds(samples[i].actualSeconds)}</time>
                <span>
                  {seen(i).status === 'observed'
                    ? describe(shift(session, seen(i)))
                    : gapText(seen(i).status)}
                </span>
              </button>
            ))}
          </div>
          <div className="track-info">
            {missing > 0 ? (
              <p>
                <b>{missing === 1 ? 'One gap sample' : missing + ' gap samples'}</b> · {counts.missing}{' '}
                weak and {counts.ambiguous} ambiguous. A turn or a moving hand can hide the print.
              </p>
            ) : (
              <p>
                <b>All samples matched.</b> A similar label can still draw the marker to the wrong
                product.
              </p>
            )}
            <p>
              {counts.observed < 2
                ? 'Only one sample matched. Choose a clearer detail or try another clip.'
                : !marker(session, detail, seen(last))
                  ? 'The final position is unresolved. Check the last picture.'
                  : peak === 0
                    ? 'The print stayed near its start in all matched views. Movement could fall between samples.'
                    : 'Check the label against the shelf in the original views. A shift in the image alone cannot establish removal or a sale.'}
            </p>
          </div>
        </aside>
      </div>
      <section className="panel track-five">
        <div className="act-row">
          <div>
            <h2>Five pictures to compare</h2>
            <p>
              {mode === 'motion'
                ? 'The endpoints, the largest shift and a gap when present. Remaining views add space or time between samples.'
                : 'The first and last samples and three at regular sample intervals.'}
            </p>
          </div>
          <div className="act-segments" role="group" aria-label="Picture selection">
            {strategies.map((id) => (
              <button key={id} aria-pressed={mode === id} onClick={() => change(id)}>
                {strategyNames[id]}
              </button>
            ))}
          </div>
        </div>
        <div className="track-thumbs">
          {pick.map((i, j) => (
            <button
              key={i}
              aria-label={'Show picture ' + (j + 1)}
              aria-pressed={index === i}
              onClick={() => jump(i, true)}
            >
              <LocalImage png={samples[i].sharp ?? samples[i].png} />
              <span>
                <b>{j + 1}</b>
                {seconds(samples[i].actualSeconds)}
              </span>
            </button>
          ))}
        </div>
        <p className="tiny">
          Analysis at {width} × {height}, about 12 samples per second. Times come from decoded frames.{' '}
          {session.renderScale && session.renderScale > 1
            ? 'The selected pictures use sharper frames verified against those samples. '
            : ''}
          A marker can be wrong. A gap leaves the product position open.
        </p>
      </section>
    </>
  )
}
