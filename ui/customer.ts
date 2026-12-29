import study from '../docs/customer.json'
import movies from '../demo/customer/films.json'
import { checked } from './verifiedMedia'

export type Episode = (typeof study.episodes)[number]
export type Picture = (typeof study.views)[keyof typeof study.views]
export type Product = 'A' | 'B'
export const products = { A: 'Berry', B: 'Apple' }
export const slots = ['A', 'B'] as const
export const flip = (row: Product) => (row === 'A' ? 'B' : 'A')
export const toProduct = (row: string) =>
  row === 'A' ? products.A : row === 'B' ? products.B : 'Unclear'
export const fps = 24
export const last = 167
export const sampleFrames = study.frames
export const episode = (id?: string | null) =>
  study.episodes.find((x) => x.id === id) ?? study.episodes[1]
export const findReading = (id: string) => study.readings.find((x) => x.id === id)!
export const findPictures = (e: Episode) =>
  study.inputs[e.id as keyof typeof study.inputs].map((k) => study.views[k as keyof typeof study.views])
export const promptFor = (n: number) => study.prompts[String(n) as keyof typeof study.prompts]
export function describe(code: string) {
  const [look, reach, item] = Array.from(code)
  return [
    look === 'X' ? 'Elsewhere' : toProduct(look),
    reach === 'N' ? 'No approach' : toProduct(reach),
    ({ R: 'Out and back', H: 'Held out', S: 'No lift visible', U: 'Unclear' } as Record<string, string>)[
      item
    ],
  ]
}
export function endingInfo(e: Episode) {
  const tail = e.ending
  return tail === 'idle'
    ? 'Hand still'
    : tail.startsWith('approach')
      ? 'Stops short'
      : tail.startsWith('grip')
        ? 'Grip only'
        : 'Out and back'
}

export function cueNames(e: Episode) {
  const common = ['Look', 'Reach']
  switch (endingInfo(e)) {
    case 'Hand still':
      return ['Look', 'Still', 'Still', 'Still', 'End']
    case 'Stops short':
      return [...common, 'Short', 'Short', 'End']
    case 'Grip only':
      return [...common, 'Grip', 'Grip', 'Release']
    default:
      return [...common, 'Grip', 'Lift', 'Return']
  }
}
export function frameNote(e: Episode, n: number) {
  const product = toProduct(e.reference[1])
  if (n <= 23) return 'The scripted sightline points to ' + toProduct(e.start) + '.'
  if (n <= 35) return 'Both openings settle into the same pose.'
  if (e.ending === 'idle') return 'The eyes move between rows. The arm stays at rest.'
  if (n === 55)
    return 'The hand overlaps ' + product + ' in the image. The fingers are still about 5 cm away.'
  if (n < 55) return 'The hand moves toward ' + product + '.'
  if (n >= 149)
    return e.reference[2] === 'R'
      ? 'The hand moves away. ' + product + ' is back in place.'
      : product + ' stays in place as the hand moves away.'
  if (e.ending.startsWith('approach'))
    return 'The hand stops short of ' + product + '. The can stays put.'
  if (n < 67) return 'The hand is closing around ' + product + '.'
  if (n >= 137) return 'The hand moves away from the seated can.'
  if (e.reference[2] !== 'R' || n < 72 || n > 131)
    return 'The fingers grip ' + product + ' while the can is still seated.'
  if (n >= 88 && n <= 115) return 'The whole ' + product + ' can is clear of the shelf.'
  return n < 88 ? product + ' lifts off its seat.' : product + ' moves back into the opening.'
}
export async function movieFor(e: Episode, signal: AbortSignal) {
  const src = movies[e.id as keyof typeof movies]
  if (!src) throw Error('This clip is unavailable. Check the five stills below.')
  return new File([await checked(src, signal)], 'episode.mp4', { type: 'video/mp4' })
}
export const episodeLink = (e: Episode, tab = 'readings') => '#/shopper?view=' + tab + '&clip=' + e.id
