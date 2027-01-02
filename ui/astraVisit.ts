import { api } from './api'
import { openingDetail } from './openingDetail'
import { exactFrames, validPicks, validPins, type Exact, type Proposal, type Pins } from './visitReview'
import { looks, reaches, items, type Visit } from './visitReport'

type Usage = { input_tokens?: number; output_tokens?: number; cost_usd?: number }
type Receipt = { model: string; usage: Usage }
type Target = { x: number; y: number; name: string }
type Reading = Receipt &
  Visit & {
    paired: boolean
    upper: Target
    lower: Target
    contact: number
    out: number
    back: number
  }
export type AutomaticVisit = {
  indices: number[]
  frames: Exact[]
  // Undefined means disabled. Null means the detector could not supply a useful crop.
  detail?: Blob | null
  pins?: Pins
  answer: Reading
  selection: Receipt & { revision: number }
}

// Cover the full clip while reserving slots for both local motion detectors.
// The proposal is never treated as a model answer.
export function candidates(strip: Pick<Proposal, 'samples' | 'proposal' | 'motion'>) {
  const last = strip.samples.length - 1
  const keep = new Set([0, last, ...strip.proposal.indices, ...strip.motion.indices])
  while (keep.size < Math.min(18, last + 1)) {
    const ids = [...keep].sort((a, b) => a - b)
    let gap = 1,
      next = -1
    for (let i = 1; i < ids.length; i++) {
      const span = ids[i] - ids[i - 1]
      if (span > gap) {
        gap = span
        next = ids[i - 1] + Math.floor(span / 2)
      }
    }
    if (next === -1) break
    keep.add(next)
  }
  return [...keep].sort((a, b) => a - b)
}

async function send<T extends Receipt>(
  stage: 'select' | 'label',
  pictures: Blob[],
  signal: AbortSignal,
  revision: number,
) {
  const data = []
  for (const picture of pictures) {
    signal.throwIfAborted()
    const bytes = new Uint8Array(await picture.arrayBuffer())
    let binary = ''
    for (let i = 0; i < bytes.length; i += 16384)
      binary += String.fromCharCode(...bytes.subarray(i, i + 16384))
    data.push(btoa(binary))
  }
  signal.throwIfAborted()
  return api<T>('/api/visit-astra/' + stage, 'POST', { consent: true, pictures: data, revision }, signal)
}

export async function automaticVisit(
  strip: Proposal,
  signal: AbortSignal,
  stage: (message: string) => void,
  revision: number,
  includeDetail = false,
): Promise<AutomaticVisit> {
  const ids = candidates(strip)
  stage('Astra is choosing five moments…')
  const selection = await send<Receipt & { picks: number[]; revision: number }>(
    'select',
    ids.map((i) => strip.samples[i].png),
    signal,
    revision,
  )
  signal.throwIfAborted()
  if (selection.revision !== revision)
    throw Error('The OpenAI connection changed. Reopen the clip to start a new review.')
  const indices = selection.picks.map((i) => ids[i - 1])
  if (!validPicks(indices, strip.samples.length))
    throw Error('The selected frames do not belong to this clip.')
  stage('Extracting the selected pictures…')
  const frames = await exactFrames(strip, indices, signal)
  let detail: Blob | null | undefined
  if (includeDetail) {
    stage('Checking the opening picture locally…')
    detail = (await openingDetail(frames[0].png, signal)) ?? null
    signal.throwIfAborted()
  }
  stage('Astra is reading the shelf, hand and product…')
  const answer = await send<Reading>(
    'label',
    frames.map((f, i) => (i === 0 && detail ? detail : f.png)),
    signal,
    revision,
  )
  signal.throwIfAborted()
  const point = (p: Target) => ({ x: p.x / 1000, y: p.y / 1000 })
  const pins = answer.paired ? { A: point(answer.upper), B: point(answer.lower) } : undefined
  if (
    (pins && !validPins(pins)) ||
    !Object.hasOwn(looks, answer.look) ||
    !Object.hasOwn(reaches, answer.reach) ||
    !Object.hasOwn(items, answer.item) ||
    (answer.back && frames[answer.out - 1].digest === frames[answer.back - 1].digest)
  )
    throw Error('Could not verify the evidence. No visit was counted.')
  return { indices, frames, pins, answer, selection, detail }
}
