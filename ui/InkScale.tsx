import { useState } from 'react'
import { Ruler } from 'lucide-react'
import type { MarkResult } from './markerGeometry'
import { cardScale, type CardScale } from './qrScale'
import { demoLens } from './pose'
import { Notice } from './kit'
import './inkScale.css'

const dimension = (n: number) => n.toFixed(1) + ' mm'
const percent = (n: number) => (n >= 0.05 ? '+' : '') + (Math.abs(n) < 0.05 ? 0 : n).toFixed(1) + '%'
const corners = { TL: 'Top left', TR: 'Top right', BR: 'Bottom right', BL: 'Bottom left' }

function Reading({ result }: { result: CardScale }) {
  return (
    <>
      <div className="ink-reading" aria-live="polite">
        <div>
          <span>Along width</span>
          <b>{dimension(result.alongWidth)}</b>
          <strong>{percent(result.widthError)}</strong>
        </div>
        <div>
          <span>Along height</span>
          <b>{dimension(result.alongHeight)}</b>
          <strong>{percent(result.heightError)}</strong>
        </div>
      </div>
      <p className="ink-limit">
        Check the actual print size and keep all four cards flush. Printing too small can hide a shelf
        entered too large.
      </p>
      <details className="ink-cards">
        <summary>All four cards · Largest edge difference {result.worst.toFixed(1)}%</summary>
        <table aria-label="Measured QR fields">
          <thead>
            <tr>
              <th scope="col">Card</th>
              <th scope="col">Median side</th>
              <th scope="col">Shortest</th>
              <th scope="col">Longest</th>
            </tr>
          </thead>
          <tbody>
            {result.cards.map((card) => (
              <tr key={card.id}>
                <th scope="row">{corners[card.id]}</th>
                <td>{card.median.toFixed(1)}</td>
                <td>{Math.min(...card.edges).toFixed(1)}</td>
                <td>{Math.max(...card.edges).toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          All lengths in millimetres. Across 16 edges, the median side is {dimension(result.median)}.
          Each axis above uses the median of four cards. A median can hide one badly mounted card.
        </p>
        <p>
          Check scale with a tape measure. Print size, card tilt, lens distortion and edge detection all
          affect this comparison. It cannot verify camera position or lens settings.
        </p>
      </details>
    </>
  )
}

function Example({ scan, oversized }: { scan: MarkResult; oversized: boolean }) {
  const [larger, change] = useState(oversized)
  const factor = larger ? 1.05 : 1
  const width = demoLens.width * factor,
    height = demoLens.height * factor
  const result = cardScale(scan, { width, height }, 126)
  if (!result)
    return (
      <Notice tone="warn">The centres are visible, but these edges cannot support a size check.</Notice>
    )
  return (
    <section className="ink-test" aria-label="Check the scale">
      <div className="section-top wrap">
        <h3>
          <Ruler />
          Check the scale
        </h3>
        <div className="switcher" role="group" aria-label="Test shelf dimensions">
          <button type="button" aria-pressed={!larger} onClick={() => change(false)}>
            Measured shelf
          </button>
          <button type="button" aria-pressed={larger} onClick={() => change(true)}>
            Preview +5%
          </button>
        </div>
      </div>
      <p>
        Each printed QR square is <b>126 mm</b> across. If the shelf measures {width.toFixed(3)} ×{' '}
        {height.toFixed(3)} m, the same scan gives these side lengths.
      </p>
      <Reading result={result} />
    </section>
  )
}

function Operator({ scan }: { scan: MarkResult }) {
  const [wide, setWide] = useState('')
  const [high, setHigh] = useState('')
  const [side, setSide] = useState('')
  const width = Number(wide),
    height = Number(high),
    ink = Number(side)
  const complete = !!(wide.trim() && high.trim() && side.trim())
  const valid =
    width >= 0.1 && width <= 20 && height >= 0.1 && height <= 20 && ink > 0 && Number.isFinite(ink)
  const result = complete && valid ? cardScale(scan, { width, height }, ink) : null
  return (
    <details className="ink-test operator">
      <summary>Check shelf dimensions against the cards</summary>
      <p>
        Measure between card centres in metres. Measure across the <b>printed QR square</b> in
        millimetres, excluding its white border. At actual size it should be 126 mm. Use four matching,
        flat prints.
      </p>
      <div className="ink-input">
        <label>
          Width (m)
          <input
            type="number"
            inputMode="decimal"
            step="any"
            min={0.1}
            max={20}
            value={wide}
            onChange={(e) => setWide(e.target.value)}
          />
        </label>
        <label>
          Height (m)
          <input
            type="number"
            inputMode="decimal"
            step="any"
            min={0.1}
            max={20}
            value={high}
            onChange={(e) => setHigh(e.target.value)}
          />
        </label>
        <label>
          QR side (mm)
          <input
            type="number"
            inputMode="decimal"
            step="any"
            min={0}
            value={side}
            onChange={(e) => setSide(e.target.value)}
          />
        </label>
      </div>
      {complete &&
        (!valid ? (
          <Notice tone="warn">
            Each shelf dimension must be 0.1 to 20 m. Enter a positive QR side in millimetres.
          </Notice>
        ) : result ? (
          <>
            <p>
              Based on these dimensions, the scan gives the following QR lengths. Differences are
              relative to your measured print.
            </p>
            <Reading result={result} />
          </>
        ) : (
          <Notice tone="warn">
            This scan cannot support an edge measurement. Check the prints and measure the shelf
            independently.
          </Notice>
        ))}
      <p className="tiny">
        Only the four centre marks carry over. Measurements and the setup photo stay in this dialog.
      </p>
    </details>
  )
}

export function InkScale({
  scan,
  demo,
  oversized = false,
}: {
  scan: MarkResult
  demo: boolean
  oversized?: boolean
}) {
  return demo ? <Example scan={scan} oversized={oversized} /> : <Operator scan={scan} />
}
