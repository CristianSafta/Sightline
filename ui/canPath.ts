import geometry from '../docs/can-path.json'
import results from '../docs/path-results.json'
import { asset } from './portable'
import type { Slot } from './shelfChange'

export const events = ['first', 'second', 'third', 'seated', 'gap2', 'gap3'] as const
export const descriptions = {
  first: 'Pull on first reach',
  second: 'Pull on second reach',
  third: 'Pull on third reach',
  seated: 'Three grips only',
  gap2: 'Second reach hidden',
  gap3: 'Third reach hidden',
}
export const choices = ['even', 'adaptive', 'video', 'local', 'difference'] as const
export const captions = {
  even: 'Even spacing',
  adaptive: 'Track the label',
  video: 'Video + tools',
  local: 'Local rule',
  difference: 'Biggest change',
}
export type Story = (typeof events)[number]
export type Approach = (typeof choices)[number]
export type PathSetup = { slot: Slot; story: Story; method: Approach }
type Answer = {
  result: 'return' | 'unknown' | 'stayed' | 'invalid'
  frame: number | null
  index?: number
  supported: boolean
  correct: boolean
  available: string
}
type Signals = { change: number; correlation: number; x: number | null; y: number | null }
export type Scene = {
  even: number[]
  adaptive: number[]
  difference: number[]
  answers: Record<Exclude<Approach, 'difference'>, Answer>
  support: number[]
  state: string
  phases: number
}
export const motionData = results
const byScene: Record<string, Scene> = results.cases as Record<string, Scene>
const signals: Record<Slot, Record<number, Signals>> = results.signal
export const fps = geometry.fps
export const end = 396

export function setupFor(query: URLSearchParams): PathSetup {
  return {
    slot: query.get('slot') === 'B' ? 'B' : 'A',
    story: events.find((e) => e === query.get('story')) ?? 'third',
    method: choices.find((m) => m === query.get('method')) ?? 'adaptive',
  }
}
export const pathAddress = (setup: PathSetup) =>
  new URLSearchParams({ study: 'path', ...setup }).toString()
export const sceneFor = ({ slot, story }: PathSetup) => byScene[slot + '-' + story]
export const clampFrame = (frame: number) =>
  Number.isFinite(frame) ? Math.max(0, Math.min(end, Math.round(frame))) : 0
export const second = (frame: number) => (frame / fps).toFixed(2) + ' s'
export function sourcePose({ slot, story }: PathSetup, frame: number) {
  const index = clampFrame(frame)
  const j = index % 132
  const cycle = Math.floor(index / 132)
  if (((story === 'gap2' && cycle === 1) || (story === 'gap3' && cycle === 2)) && j >= 36 && j <= 96)
    return null
  const max = events.indexOf(story) === cycle && cycle < 3 ? 56 : 35
  const i = Math.min(j, 132 - j, max)
  return slot === 'A' ? i : 132 - i
}
export const poseFile = (i: number) => asset('/api/interactions/' + String(i).padStart(3, '0') + '.webp')
export function observe(setup: PathSetup, frame: number) {
  const i = sourcePose(setup, frame)
  if (i === null) return null
  const measure = signals[setup.slot][i]
  const initial = signals[setup.slot][setup.slot === 'A' ? 0 : 132]
  return {
    pose: i,
    measure,
    reference: geometry.frames[i],
    out: initial.x === null || measure.x === null ? null : initial.x - measure.x,
  }
}
export function evidence(setup: PathSetup) {
  const { method } = setup
  const story = sceneFor(setup)
  const picks = method === 'video' || method === 'local' ? null : story[method]
  const answer = method === 'difference' ? null : story.answers[method]
  const focus =
    answer?.frame ??
    (method === 'difference'
      ? story.difference
          .slice(1, -1)
          .reduce((a, b) =>
            (observe(setup, b)?.measure.change ?? -1) > (observe(setup, a)?.measure.change ?? -1)
              ? b
              : a,
          )
      : picks
        ? picks[2]
        : setup.story === 'gap3'
          ? 330
          : 198)
  return { picks, answer, focus, story }
}
export function curve(setup: PathSetup) {
  return Array.from({ length: end + 1 }, (_, i) => observe(setup, i)?.out ?? null)
}
export function trace(points: (number | null)[]) {
  let start = true
  return points
    .map((v, i) => {
      if (v === null) {
        start = true
        return ''
      }
      const d = (start ? 'M' : 'L') + i + ' ' + (57 - Math.max(0, v) * 0.5)
      start = false
      return d
    })
    .join(' ')
}
