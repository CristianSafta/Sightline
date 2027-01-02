import { api, type Box, type Layout } from './api'
import { initial } from './Calibration'
import { suggestHead } from './headBatch'
import { prepareShot, type PhotoResult, type Shot } from './photo'
import { makeGuide, validatePhotoResult } from './photoBatch'
import { validPins, type Pins } from './visitReview'

export type OpeningGuide = { shot: Shot; layout: Layout; guide: string }
export type OpeningReading = { look: 'A' | 'B' | 'U'; cost: number | null; reason: string }

// Two centers only give a rough shelf extent. Keep the grid on the shelf side
// of the head and require a visual check of the marked picture before sending.
export function openingGrid(pins: Pins, head: Box, width: number, height: number): Layout | undefined {
  if (!validPins(pins)) return
  const { A, B } = pins
  const gap = B.y - A.y
  const spacing = (gap * height) / width
  const left = Math.min(A.x, B.x)
  const right = Math.max(A.x, B.x)
  if (right - left > spacing) return
  const pad = 1.25 * spacing
  const top = Math.max(0, A.y - gap / 2)
  const bottom = Math.min(1, B.y + gap / 2)
  let x1 = Math.max(0, left - pad)
  let x2 = Math.min(1, right + pad)
  if (right < head[0]) x2 = Math.min(x2, head[0] - 0.01)
  else if (left > head[2]) x1 = Math.max(x1, head[2] + 0.01)
  else return
  if (x1 > left || x2 < right || (x2 - x1) * (bottom - top) < 0.011) return
  return {
    rows: 2,
    cols: 1,
    names: {},
    head,
    corners: [
      [x1, top],
      [x2, top],
      [x2, bottom],
      [x1, bottom],
    ],
  }
}

export async function prepareOpening(png: Blob, pins: Pins, signal: AbortSignal): Promise<OpeningGuide> {
  const shot = await prepareShot(new File([png], 'opening.png', { type: 'image/png' }))
  signal.throwIfAborted()
  const { head } = await suggestHead(shot, initial(), signal)
  if (!head) throw Error('A single head could not be located in picture 1.')
  const layout = openingGrid(pins, head, shot.width, shot.height)
  if (!layout) throw Error('The two shelf rows could not be marked reliably in picture 1.')
  const { guide } = await makeGuide(shot, layout, signal)
  return { shot, layout, guide }
}

// Only one fixed, server-defined photo cue qualifies. The Photos tool also
// allows head-only estimates, which are insufficient for Shopper counts.
export function eyeReading({
  zone,
  reason,
  cost_usd,
}: Pick<PhotoResult, 'zone' | 'reason' | 'cost_usd'>): OpeningReading {
  const eyes = reason === 'Visible eye and head direction suggest this zone.'
  const look = eyes && zone === 'A1' ? 'A' : eyes && zone === 'B1' ? 'B' : 'U'
  return { look, cost: cost_usd, reason }
}

export async function checkOpening(
  { shot, layout }: OpeningGuide,
  revision: number,
  signal: AbortSignal,
) {
  const state = await api<{ source: string; revision: number }>(
    '/api/openai/connection',
    'GET',
    undefined,
    signal,
  )
  if (state.source === 'none' || state.revision !== revision)
    throw Error('The OpenAI connection changed. Reopen the clip to start a new review.')
  signal.throwIfAborted()
  const answer = await api<PhotoResult>(
    '/api/photos/predict',
    'POST',
    {
      image: shot.image,
      layout,
      permission: true,
      method: 'astra',
      consent: true,
      revision,
      answer: '',
    },
    signal,
  )
  validatePhotoResult(answer, layout, 'astra')
  return eyeReading(answer)
}
