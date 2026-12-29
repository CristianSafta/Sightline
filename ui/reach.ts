import study from '../docs/reach.json'
import type { Point } from './api'
import { project } from './utils'

export const looks = ['upper', 'lower'] as const
export const hands = ['rest', ...looks] as const
export type Look = (typeof looks)[number]
export type HandPose = (typeof hands)[number]
export type ReachCase = (typeof study.cases)[keyof typeof study.cases]
export const poses = Object.values(study.cases)
export const labels = { upper: 'Upper', lower: 'Lower', rest: 'At rest' } as const
export const rowLabel = (row: string) =>
  row === 'A1'
    ? 'Upper'
    : row === 'B1'
      ? 'Lower'
      : row === 'none'
        ? 'At rest'
        : row.charAt(0).toUpperCase() + row.slice(1)

export function currentPose(query: URLSearchParams) {
  const look: Look = query.get('look') === 'lower' ? 'lower' : 'upper'
  const value = query.get('hand')
  const hand: HandPose = value === 'lower' || value === 'rest' ? value : 'upper'
  return { look, hand, sample: study.cases[`${look}_${hand}`], reference: study.cases[`${look}_rest`] }
}
export function selectedPose(look: Look, hand: HandPose) {
  return 'look=' + look + '&hand=' + hand
}
export const [width, height] = study.camera.image_wh_px
export function px([x, y]: number[]): Point {
  return [x * width, y * height]
}
export function shelf(u: number, v: number): Point {
  return px(project(study.camera.shelf_corners_uv as Point[], u, v))
}

function distance(a: number[], b: number[]) {
  return Math.hypot(a[0] - b[0], a[1] - b[1])
}
export function displacement({ sample, reference }: ReturnType<typeof currentPose>) {
  const estimate = sample.point && px(sample.point)
  const rest = reference.point && px(reference.point)
  const shift = estimate && rest && distance(estimate, rest)
  const finger = estimate && sample.gap !== null ? distance(estimate, sample.fingertip) : null
  return { estimate, rest, shift, finger }
}
export { study as reachStudy }
