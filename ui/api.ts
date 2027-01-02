import { asset, packagedData, portable } from './portable'

export type Point = [number, number]
export type Box = [number, number, number, number]
export type Layout = {
  corners: Point[]
  head: Box
  rows: number
  cols: number
  names: Record<string, string>
}
export type Media = {
  id: string
  width: number
  height: number
  duration_ms: number
  demo: number
  digest: string
  byte_size: number
}
export type Observation = {
  zone: string
  start_ms: number
  end_ms: number
  reason: string
  head: Box | null
  point: Point | null
  score: number | null
}
export type Method = 'gaze' | 'astra' | 'manual'
export type Summary = {
  id: string
  method: Method
  created: number
  source?: string | null
  tracking?: string | null
  bundled?: number
  status: 'queued' | 'running' | 'cancelling' | 'cancelled' | 'failed' | 'done'
  progress: number
}
export type Metrics = {
  durations: Record<string, number>
  on_shelf_ms: number
  reviewed: number
  scored: number
  answered: number
  correct: number
  away: number
  false_shelf: number
  accuracy: number | null
  coverage: number | null
  dwell_delta_ms: number | null
  confusion: Record<string, Record<string, number>>
  resolution: Record<'exact' | 'row' | 'column' | 'bay', number>
  matched_ms: number
  scorable_ms: number
  predicted_ms: Record<string, number>
  reference_ms: Record<string, number>
}
export type Result = {
  model: string
  version: string
  metadata: Record<string, unknown>
  observations: Observation[]
}
export type Run = Summary & {
  reference_revision_at_enqueue?: number | null
  reference_complete_at_enqueue?: boolean | null
  elapsed_ms: number | null
  bundled: number
  result: Result | null
  error: string | null
  metrics?: Metrics
}
export type StudyBase = {
  id: string
  media_id: string
  created: number
  title: string
  layout: Layout
  reference_kind: 'scripted' | 'review'
}
export type Item = StudyBase & {
  demo: number
  width: number
  height: number
  duration_ms: number
  runs: Summary[]
}
export type CueSummary = {
  schema: 'sightline-cues/1'
  cohort: 'development' | 'held-out'
  condition: 'turn' | 'steady' | 'occlusion'
  reviews: 1 | 2
  agreed_held: number | null
  agreed_unknown: number | null
  disputed: number | null
  supported: number
  scorable: number
  revision: number
}
export type Study = StudyBase & {
  cue_review?: CueSummary
  first_enqueue_revision?: number | null
  media: Media
  reference: (string | null)[]
  revision: number
  windows: [number, number][]
  runs: Run[]
  polygons: Record<string, Point[]>
}
export type Catalog = {
  photo_study: boolean
  shopbench?: boolean
  gaze: boolean
  page?: boolean
  detector: boolean
  device: 'intel-gpu' | 'cpu' | 'invalid'
  gaze_error: string | null
  astra: boolean
  visit_astra?: boolean
  encounter_video?: boolean
  encounter_shelf?: boolean
  astra_every_frame?: boolean
  astra_gaze?: {
    rates: Record<'standard' | 'detailed' | 'high' | 'every', number>
    single_limit: number
  }
  local_every_frame?: boolean
  studies: Item[]
}
export type Capabilities = Omit<Catalog, 'studies'>
export type RunProgress = Pick<Summary, 'id' | 'progress' | 'status'>
export const studyUrl = (id: string) => '/api/studies/' + encodeURIComponent(id)
export const mediaUrl = (id: string, name = 'video.mp4') =>
  asset('/api/media/' + encodeURIComponent(id) + '/' + name)
export const isActive = (r: Summary) => ['queued', 'running', 'cancelling'].includes(r.status)
export const methodName = { gaze: 'Gaze-LLE', astra: 'GPT-6.3 Astra', manual: 'Manual import' } as const
export function isFrameReview(run: Summary & { result?: Result | null }) {
  return (
    !!run.bundled &&
    run.method === 'manual' &&
    (run.result?.metadata.source ?? run.source) === 'codex_frame_review'
  )
}
export function isVideoReview(run: Summary & { result?: Result | null }) {
  return (
    !!run.bundled &&
    run.method === 'manual' &&
    (run.result?.metadata.source ?? run.source) === 'codex_video_review'
  )
}
export function runName(run: Summary & { result?: Result | null }) {
  if (isVideoReview(run)) return 'Astra · video'
  if (isFrameReview(run)) return 'Astra · frames'
  const tracking = run.result?.metadata.tracking ?? run.tracking
  if (run.method === 'gaze' && (tracking === 'detector' || tracking === 'flow'))
    return 'Gaze-LLE · ' + tracking
  return methodName[run.method]
}

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function apiResponse<T>(
  path: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
): Promise<{ data: T; headers: Headers }> {
  if (portable) {
    if (method !== 'GET') throw new Error('The review build is read-only.')
    return { data: packagedData<T>(path), headers: new Headers() }
  }
  const options: RequestInit = { method, signal, headers: { 'X-Sightline': '1' } }
  if (body instanceof ArrayBuffer) {
    options.body = body
    options.redirect = 'error'
    options.mode = 'same-origin'
    options.headers = { ...options.headers, 'Content-Type': 'application/octet-stream' }
  } else if (body instanceof FormData) options.body = body
  else if (body !== undefined) {
    options.body = JSON.stringify(body)
    options.headers = { ...options.headers, 'Content-Type': 'application/json' }
  }
  const response = await fetch(path, options)
  if (!response.ok) {
    let message = 'The local server returned ' + response.status + '.'
    try {
      const payload = await response.json()
      if (typeof payload.detail === 'string') message = payload.detail
    } catch {
      /* The application may still be starting. */
    }
    throw new ApiError(response.status, message)
  }
  return {
    data: response.status === 204 ? (undefined as T) : await response.json(),
    headers: response.headers,
  }
}
export async function api<T>(
  path: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  return (await apiResponse<T>(path, method, body, signal)).data
}
export const explain = (error: unknown) =>
  error instanceof Error ? error.message : 'Something went wrong.'
