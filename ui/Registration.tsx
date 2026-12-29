import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Check, Download, ImagePlus, QrCode } from 'lucide-react'
import { explain, type Point } from './api'
import { Dialog, Notice, Spinner } from './kit'
import { asset, portable } from './portable'
import {
  calibration,
  prepareMarks,
  sampleCardImage,
  scanFrame,
  type Scanned,
  type InputImage,
} from './markerScan'
import { marks } from './markerGeometry'
import { InkScale } from './InkScale'
import './registration.css'

type Props = {
  demo?: boolean
  oversized?: boolean
  media: { width: number; height: number }
  apply: (corners: Point[]) => void
  close: () => void
}
function reason(data: Scanned) {
  if (data.reason === 'duplicate')
    return 'Repeated code ' + data.duplicates.join(', ') + '. Use exactly one card for each corner.'
  if (data.reason === 'geometry')
    return 'The four marks do not make a consistent shelf. Check their positions and the camera angle.'
  const missing = marks.filter((k) => !data.found.includes(k))
  return (
    'Could not read ' + missing.join(', ') + '. Use a sharper setup photo or mark the corners by hand.'
  )
}
export function Registration({ media, demo = false, oversized = false, close, apply }: Props) {
  const [image, setImage] = useState<InputImage>()
  const [result, set] = useState<Scanned>()
  const [busy, start] = useState(demo)
  const [error, showError] = useState('')
  const controller = useRef<AbortController | null>(null)
  const run = async (file?: File) => {
    controller.current?.abort()
    const current = new AbortController()
    const { signal } = current
    controller.current = current
    start(true)
    showError('')
    setImage(undefined)
    set(undefined)
    try {
      if (!file && !demo) throw Error('Choose a setup image.')
      const shot = await prepareMarks(file ?? (await sampleCardImage(signal)), media)
      if (signal.aborted) return
      setImage(shot)
      const output = await scanFrame(shot, signal)
      if (!signal.aborted) set(output)
    } catch (e) {
      if (!signal.aborted) showError(explain(e))
    } finally {
      if (!signal.aborted) start(false)
    }
  }
  useEffect(() => {
    if (demo) void run()
    return () => controller.current?.abort()
  }, [demo])
  const corners = result?.corners
  return (
    <Dialog
      title="Place the grid with QR cards"
      close={close}
      className={demo ? 'registration reg-example' : 'registration'}
    >
      <div className="dialog-body stack-gap">
        <div className="section-top wrap">
          <h3>
            <QrCode /> Auki QR Lab
          </h3>
          <a className="text-btn" href={asset(calibration + 'cards.pdf')} download="Sightline-cards.pdf">
            <Download />
            Print four cards
          </a>
        </div>
        {demo ? (
          <p>
            This synthetic setup photo is separate from the study. Each card is centred on a shelf
            corner. The browser reads all four before estimating the camera position.
          </p>
        ) : (
          <p>
            Centre the printed cards on the four corners of an empty bay. Take a setup photo, then remove
            the cards for your study. Keep the camera position, zoom and crop unchanged.
          </p>
        )}
        <div className="reg-columns">
          <div className="reg-scan">
            {image && (
              <div
                className="reg-image"
                style={{
                  aspectRatio: image.width / image.height,
                  width: 'min(100%, ' + (image.width / image.height) * 42 + 'vh)',
                }}
              >
                <img src={image.preview} alt="Separate setup photo" />
                {result && (
                  <>
                    <svg aria-hidden="true" viewBox="0 0 1000 1000" preserveAspectRatio="none">
                      {corners && (
                        <polygon
                          points={corners.map(([x, y]) => [x * 1000, y * 1000].join(',')).join(' ')}
                          stroke="#8fffea"
                          fill="#0c72e024"
                          strokeWidth={2}
                          vectorEffect="non-scaling-stroke"
                        />
                      )}
                      {result.quads.map(
                        (q, i) =>
                          q && (
                            <polygon
                              key={i}
                              points={q.map(([x, y]) => [x * 1000, y * 1000].join(',')).join(' ')}
                              stroke="#00ccaa"
                              fill="none"
                              strokeWidth={2}
                              vectorEffect="non-scaling-stroke"
                            />
                          ),
                      )}
                    </svg>
                    {corners?.map(([x, y], i) => (
                      <i style={{ left: x * 100 + '%', top: y * 100 + '%' }} key={i} />
                    ))}
                  </>
                )}
              </div>
            )}
            {busy && <Spinner label="Reading corner marks on this device…" />}
            {result && (
              <div role="status" className="reg-tags">
                {marks.map((k) => (
                  <span
                    key={k}
                    className={
                      result.found.includes(k) && !result.duplicates.includes(k) ? 'detected' : ''
                    }
                  >
                    {result.found.includes(k) && !result.duplicates.includes(k) && <Check />}
                    {k}
                  </span>
                ))}
                <b>{result.found.length} / 4 read</b>
              </div>
            )}
          </div>
          {result && corners && <InkScale scan={result} demo={demo} oversized={oversized} />}
        </div>
        {corners ? (
          <p>
            {result?.attempts === 2 ? 'A second scan on an enlarged copy found all four cards. ' : ''}
            {demo
              ? 'The 3D view uses the four detected centres and resets the shelf to its measured size. All attention estimates stay fixed.'
              : 'Check that the overlay follows the shelf. After applying it, check the grid on the study image before continuing.'}
          </p>
        ) : (
          result && <Notice tone="warn">{reason(result)}</Notice>
        )}
        {!demo && (
          <label className="reg-input">
            <ImagePlus />
            {image ? 'Choose another setup photo' : 'Choose setup photo'}
            <input
              disabled={busy}
              type="file"
              accept="image/png,image/jpeg"
              aria-label="Choose setup photo"
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) void run(file)
              }}
            />
          </label>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        <p className="tiny">
          Use an authorized empty view. The setup image stays in this tab and is excluded from analysis.{' '}
          <a
            href={asset(portable ? '/notices.txt' : calibration + 'credits.txt')}
            download="QR-Lab-credits.txt"
          >
            Software credits
          </a>
        </p>
      </div>
      <div className="dialog-footer">
        <button className="btn" onClick={close}>
          Cancel
        </button>
        <button
          className="btn primary"
          disabled={!corners || busy}
          onClick={() => {
            if (corners) apply(corners)
          }}
        >
          {demo ? 'Use in 3D view' : 'Apply four corners'}
          <ArrowRight />
        </button>
      </div>
    </Dialog>
  )
}
