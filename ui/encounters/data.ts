import { api, mediaUrl } from '../api'
import { asset } from '../portable'
import type { Shelf } from './shelf'

export const base = '/api/encounters'
export type Provider = 'local' | 'astra'
export type AstraMode = 'video' | 'stills'
export const densities = { standard: 'Standard', detailed: 'Detailed', high: 'High density' } as const
export type Density = keyof typeof densities
export const providers: Provider[] = ['astra', 'local']
export const localModels = { gazelle: 'Gaze-LLE', page: 'PaGE' } as const
export type LocalModel = keyof typeof localModels
export const verbs = {
  reach: 'Reached',
  touch: 'Touched',
  lift: 'Picked up',
  inspect: 'Inspected',
  compare: 'Compared',
  return: 'Put back',
  basket: 'Placed in basket',
  held: 'Held at end',
  attempt: 'Reached short',
  obstruction: 'Access blocked',
  adjust: 'Moved on shelf',
  drop: 'Dropped',
  gap: 'Gap exposed',
  restock: 'Added to shelf',
  misplaced: 'Returned elsewhere',
  context: 'Context',
  other: 'Observation',
}
export type Kind = keyof typeof verbs
export type Position = { ms: number; x: number | null; y: number | null }
export type Sample = Position & {
  state: 'target' | 'away' | 'unclear'
  basis?: 'eyes' | 'inferred' | null
  head: [number, number, number, number] | null
  reason: string | null
}
export type Finding = Position & {
  kind: Kind
  product: string | null
  evidence_ms: number[]
  detail: string
}
export type VideoAudit = {
  density?: Density | 'every' | null
  verified_requests?: number
  reads: number
  full_ms: number[]
  gaze_ms: (number | null)[]
  remote_deleted: boolean
}
export type Reading = {
  model: string
  version: string
  gaze: Sample[]
  events: Finding[] | null
  warnings: string[]
  requests: number
  frames: number
  cost_usd: number | null
  camera_moved: boolean | null
  device: string | null
  video?: VideoAudit | null
  action_frames_ms?: number[] | null
}
export type Task = {
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled' | 'cancelling'
  progress: number
  stage: string
  elapsed_ms: number | null
  error: string | null
  result?: Reading | null
  mapped: number
  gaze_count?: number | null
  incomplete_video?: boolean
  event_count: number | null
}
export type Visit = {
  id: string
  title: string
  created: number
  approved: boolean
  media_id: string
  duration_ms: number
  width: number
  height: number
  lanes: Partial<Record<Provider, Task>>
  astra_mode?: AstraMode
  astra_every_frame?: boolean
  astra_density?: Density | 'every' | null
  shelf?: Shelf | null
  local_model?: LocalModel
  local_every_frame?: boolean
  source?: 'codex' | 'api' | 'reference'
}
// Reports predating native video used stills. The summary also carries the
// submitted mode while the job is pending or if the request fails.
export const usesVideo = (r: Visit) => r.astra_mode === 'video' || !!r.lanes.astra?.result?.video
export const modelName = (r: Visit, p: Provider) =>
  p === 'astra' ? 'Astra' : localModels[r.local_model ?? 'gazelle']
export const methodLabel = (r: Visit, p: Provider) =>
  p === 'astra'
    ? usesVideo(r)
      ? r.astra_every_frame
        ? 'Astra · Video · 12 fps'
        : r.astra_density && r.astra_density !== 'every'
          ? 'Astra · Video · ' + densities[r.astra_density]
          : 'Astra · Video'
      : 'Astra · Stills'
    : modelName(r, p) + (r.local_every_frame ? ' · 12 fps' : '')

// Preserve the requested schedule in JSON. When replaying an estimate,
// seek to the nearest confirmed full frame Astra received. A missing frame
// keeps its scheduled time, with an unclear estimate supplied by the server.
export function replayGaze(reading?: Reading): Sample[] {
  if (!reading?.video) return reading?.gaze ?? []
  const confirmed = reading.video.gaze_ms
  return reading.gaze.map((s, i) => ({ ...s, ms: confirmed[i] ?? s.ms }))
}
export type Records = { items: Visit[]; total: number }
export type Status = 'Analyzing' | 'Stopping' | 'Complete' | 'Partial' | 'Stopped' | 'Failed'
export const pending = (lane: Task) => ['queued', 'running', 'cancelling'].includes(lane.status)
export const running = (r: Visit) => Object.values(r.lanes).some(pending)
export function status(r: Visit): Status {
  const jobs = Object.values(r.lanes)
  if (jobs.some((j) => j.status === 'cancelling')) return 'Stopping'
  if (jobs.some(pending)) return 'Analyzing'
  if (jobs.every((j) => j.status === 'done')) {
    const a = r.lanes.astra
    return a &&
      (a.incomplete_video || a.event_count === null || (a.result?.gaze.length ?? a.gaze_count) === 0)
      ? 'Partial'
      : 'Complete'
  }
  if (jobs.some((j) => j.status === 'done')) return 'Partial'
  return jobs.some((j) => j.status === 'failed') ? 'Failed' : 'Stopped'
}
export const route = (id: string) => '#/report/' + encodeURIComponent(id)
export const films = ['A', 'B', 'C', 'D'] as const
export type Film = (typeof films)[number]
export const filmFrom = (label: string | null): Film => films.find((f) => f === label) ?? 'A'
export const isExample = (mediaId: string) => /^example(?:-[bcd])?$/.test(mediaId)
export const sampleRoute = (film: Film, mode: AstraMode, sample?: number) =>
  route('example') + '?film=' + film + '&input=' + mode + (sample ? '&sample=' + sample : '')
export const sampleReport = (film: Film, mode: AstraMode, signal?: AbortSignal) =>
  api<Visit>(base + '/example/' + film + '/' + mode, 'GET', undefined, signal)
export const exampleAsset = (file: string) => asset(base + '/example/' + file)
export function videoPath(id: string, file = 'video.mp4') {
  if (!isExample(id)) return mediaUrl(id, file)
  if (file === 'frame.webp')
    return exampleAsset(id === 'example-c' || id === 'example-d' ? 'repeat.webp' : file)
  return exampleAsset(id === 'example' ? 'video.mp4' : id.slice(-1) + '.mp4')
}
export const report = (id: string, signal?: AbortSignal) =>
  api<Visit>(base + '/' + encodeURIComponent(id), 'GET', undefined, signal)
export const dateLabel = (ms: number) =>
  new Date(ms).toLocaleString('en-GB', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
export const labels = { target: 'In frame', away: 'Out of frame', unclear: 'Unclear' }
export function counts(gaze: Sample[]) {
  const values = { target: 0, away: 0, unclear: 0 }
  for (const s of gaze) values[s.state]++
  return values
}
export const productKinds = new Set<Kind>([
  'reach',
  'touch',
  'lift',
  'inspect',
  'compare',
  'return',
  'held',
  'basket',
  'misplaced',
])
export const categories = [
  { name: 'Access issues & dropped items', kinds: ['attempt', 'obstruction', 'drop'] },
  { name: 'Shelf changes', kinds: ['gap', 'adjust', 'restock', 'misplaced'] },
  { name: 'Shopping context', kinds: ['context', 'other'] },
] as const
export function groupItems(events: Finding[] | null) {
  const items = new Map<string, Finding[]>()
  for (const event of events ?? []) {
    if (!event.product) continue
    const key = event.product.toLowerCase().trim()
    // The model sometimes describes a withdrawal as a free-text observation.
    // Keep its exact wording with that product, without inferring a release.
    const previous = items.get(key)?.at(-1)
    const afterTouch = event.kind === 'other' && previous?.kind === 'touch' && previous.ms < event.ms
    if (!productKinds.has(event.kind) && !afterTouch) continue
    if (!items.has(key)) items.set(key, [])
    items.get(key)!.push(event)
  }
  return [...items.values()]
}
export const readablePosition = (sample: Sample) =>
  sample.state === 'target' && sample.x !== null && sample.y !== null
    ? Math.round(sample.x * 100) + '% across, ' + Math.round(sample.y * 100) + '% down'
    : labels[sample.state]
export function nearest(gaze: Sample[], time: number) {
  return gaze.reduce<Sample | undefined>(
    (best, item) => (!best || Math.abs(item.ms - time) < Math.abs(best.ms - time) ? item : best),
    undefined,
  )
}
// Normalized movies use 12 frames per second. Seek inside the requested frame, never
// to the rounded boundary just before it. For the bundled 24 fps video this still
// lands on the corresponding source frame.
export const playbackTime = (ms: number, total: number) => Math.min(ms + 12, total - 1) / 1000
