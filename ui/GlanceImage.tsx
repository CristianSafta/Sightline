import { useEffect, useRef, useState } from 'react'
import { RefreshCcw } from 'lucide-react'
import { checked } from './verifiedMedia'

type Still = { file: string; sha256: string; rgb: string; base?: string | null }
const W = 1280,
  H = 720

async function pixels(src: Still, signal: AbortSignal) {
  const file = await checked(src, signal)
  signal.throwIfAborted()
  const image = await createImageBitmap(file, { colorSpaceConversion: 'none', premultiplyAlpha: 'none' })
  try {
    signal.throwIfAborted()
    if (image.width !== W || image.height !== H) throw Error('Wrong resolution')
    const canvas = document.createElement('canvas')
    canvas.width = W
    canvas.height = H
    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    if (!ctx) throw Error('Canvas unavailable')
    ctx.drawImage(image, 0, 0)
    return ctx.getImageData(0, 0, W, H)
  } finally {
    image.close()
  }
}

// The second picture in an eye pair stores the signed RGB change as bytes.
// Wrap before assigning to the clamped canvas array. Verify all RGB bytes.
async function frame(src: Still, base: Still | undefined, signal: AbortSignal) {
  const [image, reference] = await Promise.all([
    pixels(src, signal),
    base ? pixels(base, signal) : undefined,
  ])
  signal.throwIfAborted()
  const rgb = new Uint8Array(3 * W * H)
  const data = image.data
  for (let i = 0, j = 0; i < data.length; i += 4) {
    for (let k = i; k < i + 3; k++) {
      if (reference) data[k] = (data[k] + reference.data[k]) & 255
      rgb[j++] = data[k]
    }
  }
  const hash = await crypto.subtle.digest('SHA-256', rgb)
  if (Array.from(new Uint8Array(hash), (v) => v.toString(16).padStart(2, '0')).join('') !== src.rgb)
    throw Error('Pixels do not match the recorded input.')
  return image
}

export function GlanceImage({
  src,
  base,
  label,
  zoom,
  guide,
  region,
}: {
  src: Still
  base?: Still
  label: string
  region?: readonly number[]
  zoom?: number[]
  guide?: { from: number[]; to: number[] }
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const crop = useRef<HTMLCanvasElement>(null)
  const [retry, attempt] = useState(0)
  const [status, set] = useState<null | 'error' | 'ready'>(null)
  const [x0, y0, x1, y1] = zoom ?? []
  const [rx = 0, ry = 0, width = W, height = H] = region ?? []
  useEffect(() => {
    const stop = new AbortController()
    set(null)
    frame(src, base, stop.signal)
      .then((image) => {
        stop.signal.throwIfAborted()
        const output = canvas.current
        const context = output?.getContext('2d')
        if (!output || !context) throw Error()
        context.putImageData(image, -rx, -ry)
        const detail = crop.current?.getContext('2d')
        if (detail) {
          detail.imageSmoothingEnabled = false
          detail.drawImage(
            output,
            Math.round((x0 + x1) / 2) - 55,
            Math.round((y0 + y1) / 2) - 25,
            110,
            50,
            0,
            0,
            330,
            150,
          )
        }
        set('ready')
      })
      .catch(() => {
        if (!stop.signal.aborted) set('error')
      })
    return () => stop.abort()
  }, [src, base, retry, x0, y0, x1, y1, rx, ry, width, height])
  return (
    <div
      className="gc-image"
      style={region ? { aspectRatio: width + '/' + height } : undefined}
      data-ready={status}
      aria-busy={!status}
    >
      <canvas ref={canvas} width={width} height={height} role="img" aria-label={label} />
      {zoom && (
        <canvas
          ref={crop}
          width={330}
          height={150}
          className="gc-zoom"
          role="img"
          aria-label="Magnified eye region"
        />
      )}
      {guide && status === 'ready' && (
        <svg aria-hidden="true" viewBox="0 0 1280 720">
          <path
            d={'M' + guide.from.join(' ') + 'L' + guide.to.join(' ')}
            stroke="#102037"
            strokeWidth="7"
            strokeOpacity=".6"
          />
          <path
            d={'M' + guide.from.join(' ') + 'L' + guide.to.join(' ')}
            stroke="#7dfada"
            strokeWidth="4"
            strokeDasharray="10 7"
          />
          <circle
            cx={guide.to[0]}
            cy={guide.to[1]}
            r="13"
            fill="#1c3e55"
            stroke="#7dfada"
            strokeWidth="4"
          />
        </svg>
      )}
      {!status && <span role="status">Checking picture…</span>}
      {status === 'error' && (
        <div role="alert">
          <span>Couldn’t verify this picture.</span>
          <button className="btn small-btn" onClick={() => attempt((x) => x + 1)}>
            <RefreshCcw />
            Retry
          </button>
        </div>
      )}
    </div>
  )
}
