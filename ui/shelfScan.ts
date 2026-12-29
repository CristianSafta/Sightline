import {
  edgePictures,
  edgeTrace,
  passages,
  previewGray,
  type Edge,
  type Gray,
  type ShelfSide,
} from './edgeMotion'

type Sample = { png: Blob; actualSeconds: number }
export type Sequence = { clock: number[]; previews: Gray[] }
export type ShelfMotion = { picked: number[]; clipped: boolean }

export function limitsForEdge(width: number, height: number, side: ShelfSide) {
  const d = side === 'top' || side === 'bottom' ? height : width
  if (![width, height].every((n) => Number.isInteger(n) && n >= 60 && n <= 160)) return null
  const lower = Math.ceil((100 * 24) / (d - 1)),
    upper = Math.floor((100 * (d - 34)) / (d - 1))
  return side === 'top' || side === 'left'
    ? ([lower, upper] as const)
    : ([100 - upper, 100 - lower] as const)
}

/** Use the same local previews the operator can inspect. Do not open the source again. */
export async function readShelfPreviews(
  samples: Sample[],
  signal: AbortSignal,
  progress?: (fraction: number) => void,
): Promise<Sequence> {
  if (samples.length < 5 || samples.length > 241) throw Error('Use a visit of up to 20 seconds.')
  const clock = samples.map((x) => x.actualSeconds)
  if (
    clock.some(
      (t, i) => !Number.isFinite(t) || t < 0 || (i > 0 && (t <= clock[i - 1] || t - clock[i - 1] > 0.2)),
    )
  )
    throw Error('Use a continuous sequence of pictures.')
  if (typeof createImageBitmap === 'undefined')
    throw Error('This browser cannot read the local previews.')
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d', { alpha: false, willReadFrequently: true })
  if (!ctx) throw Error('This browser cannot read the local previews.')
  const previews: Gray[] = []
  for (let i = 0; i < samples.length; i++) {
    signal.throwIfAborted()
    const picture = await createImageBitmap(samples[i].png)
    try {
      signal.throwIfAborted()
      const { width, height } = picture
      if (!i) {
        if (!limitsForEdge(Math.floor(width / 2), Math.floor(height / 2), 'top'))
          throw Error(
            'The short side of each preview needs at least 120 pixels. Try marking the hand instead.',
          )
        canvas.width = width
        canvas.height = height
      }
      if (width !== canvas.width || height !== canvas.height)
        throw Error('Preview dimensions changed during the clip.')
      ctx.drawImage(picture, 0, 0)
      previews.push(previewGray(ctx.getImageData(0, 0, width, height)))
    } finally {
      picture.close()
    }
    if ((i + 1) % 8 === 0 || i + 1 === samples.length) progress?.((i + 1) / samples.length)
  }
  signal.throwIfAborted()
  return { clock, previews }
}

export function suggestViews({ clock, previews }: Sequence, edge: Edge): ShelfMotion[] {
  return passages(edgeTrace(previews, edge), clock).map((pair) => edgePictures(pair, clock))
}
