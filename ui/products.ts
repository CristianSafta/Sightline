import shelf from '../docs/aisle-results.json'
import media from '../docs/aisle-media.json'
import second from '../docs/aisle-encoder-results.json'
import phone from '../docs/cartons-results.json'
import text from '../docs/carton-ocr-results.json'
import { asset } from './portable'

export const modes = ['shift', 'centre'] as const
export const localMethods = ['colour', 'plain', 'siglip2'] as const
export type WindowMode = (typeof modes)[number]
export type Local = (typeof localMethods)[number]
export type Method = Local | 'astra'
export type View = { n: number; mode: WindowMode; local: Local; set: 'shelf' | 'phone' }
export const methodNames = {
  astra: 'GPT-6.3 Astra',
  colour: 'DINOv2 + colour',
  plain: 'DINOv2',
  siglip2: 'SigLIP 2 Large',
  ocr: 'PP-OCRv6 + dictionary',
}
export const shelfNames: Record<number, string> = {
  1022: 'Vanilla',
  1023: 'Strawberry',
  1063: 'Raspberry',
  1915: 'Banana, carrot & apple',
  1916: 'Peach, carrot & apple',
  2239: 'Raspberry, carrot & apple',
  2244: 'Apple',
  2245: 'Orange',
  2246: 'Blackcurrant',
  2309: 'Plain',
  3074: 'Blueberry',
  3863: 'Strawberry',
}
const phoneGroups = [
  [
    30,
    'God Morgon juice',
    ['Apple only', 'Orange only', 'Orange & red grapefruit', 'Red grapefruit only'],
  ],
  [
    34,
    'Tropicana juice',
    ['Pressed Apple', 'Golden Grapefruit', 'Smooth Orange', 'Mandarin Morning blend'],
  ],
  [
    38,
    'Arla milk',
    ['Organic milk, 1.5%', 'Lactose-free milk drink, 1.5%', 'Regular milk, 1.5%', 'Regular milk, 3%'],
  ],
  [53, 'Arla yoghurt', ['Mild vanilla, 2%', 'Mild plain, 0.5%', 'Regular plain, 3%']],
] as const
export const phoneNames: Record<number, string> = Object.fromEntries(
  phoneGroups.flatMap(([start, , families]) => families.map((name, i) => [start + i, name])),
)
export const phoneFamily = (label: number) =>
  phoneGroups.find(([start, , names]) => label >= start && label < start + names.length)![1]
export type Decision = {
  accept: boolean
  guess: number
  rank: number
  flag: string
  grade: string
}
export const shelfReport = { study: shelf, media, followUp: second }
export const phoneReport = { study: phone, textControl: text }
export const photoBase =
  'https://github.com/marcusklasson/GroceryStoreDataset/blob/' + phone.source + '/dataset/test/Packages/'
const originalLinks: Record<number, string> = {
  61: 'Juice/Tropicana-Mandarin-Morning/Tropicana-Mandarin-Morning_017.jpg',
  88: 'Milk/Arla-Ecological-Medium-Fat-Milk/Arla-Ecological-Medium-Fat-Milk_019.jpg',
}
export function phoneCase(n: number) {
  const row = phone.cases[n - 1]
  const link = originalLinks[n]
  return {
    ...row,
    name: phoneNames[row.target],
    family: phoneFamily(row.target),
    link: link ? photoBase + link : undefined,
  }
}
export const shelfCount = shelf.rows.length
export const phoneCount = phone.cases.length
export const shelfPhoto = (index: number) => asset('/api/interactions/' + media[index].file)
export function parseProducts(query: URLSearchParams): View {
  const set = query.get('set') === 'phone' ? 'phone' : 'shelf'
  const raw = query.get('n') || ''
  const n = Number(raw)
  return {
    n:
      /^[1-9]\d?$/.test(raw) && n <= (set === 'phone' ? phoneCount : shelfCount)
        ? n
        : set === 'shelf'
          ? 38
          : 88,
    set,
    mode: query.get('window') === 'centre' ? 'centre' : 'shift',
    local: localMethods.find((v) => v === query.get('reader')) ?? 'colour',
  }
}
export const productsUrl = (v: View) =>
  new URLSearchParams({
    study: 'products',
    set: v.set,
    n: String(v.n),
    window: v.mode,
    reader: v.local,
  }).toString()
export const stepProduct = (v: View, offset: number) => {
  const count = v.set === 'shelf' ? shelfCount : phoneCount
  return ((((v.n - 1 + offset) % count) + count) % count) + 1
}
export function labelFor(options: number[], label: number) {
  const index = options.indexOf(label)
  return index < 0 ? 'Neither' : String.fromCharCode(65 + index)
}

const inputs = shelf.order.plan
const photoIndex = new Map(media.map((m, i) => [m.source, i]))
const refMap: Record<string, (typeof inputs.references)['1022']> = inputs.references
export function productFrame(n: number, mode: WindowMode) {
  const index = n - 1
  const target = inputs.cases[index]
  const { margin } = media[index]
  const [, , width, height] = target.box
  const dx = mode === 'shift' ? target.dx : 0
  const frameWidth = width + 2 * margin
  const refs = target.options.map((sku, i) => ({
    sku,
    letter: 'AB'[i],
    name: shelfNames[sku],
    examples: refMap[String(sku)].map((ref) => ({
      index: photoIndex.get(ref.image)!,
      source: ref.image,
      width: ref.box[2],
      height: ref.box[3],
    })),
  }))
  const read = shelf.rows[index].decisions[mode]
  const answers = { ...read, siglip2: second.decisions[index][mode] }
  return {
    index,
    target,
    width,
    height,
    frameWidth,
    dx,
    left: margin + dx,
    refs,
    answers,
    key: labelFor(target.options, target.label),
  }
}
export type ProductFrame = ReturnType<typeof productFrame>
export function decisionText(a: Decision, names: Record<number, string>) {
  if (a.flag === 'other') return 'Neither'
  if (a.flag === 'unclear') return 'Unclear'
  if (!a.accept) return 'Deferred'
  return names[a.guess]
}
type Budget = { selected: number[]; ties: number; slots: number; boundary: number }
type GroupStats = Record<string, Record<WindowMode, { budget: Budget }>>
export function rankedCases(method: Method, mode: WindowMode) {
  const groups: GroupStats = method === 'siglip2' ? second.metrics.groups : shelf.metrics[method].groups
  return Object.keys(groups)
    .sort()
    .flatMap((name) => {
      const budget = groups[name][mode].budget
      return budget.selected.map((index) => {
        const { answers, target } = productFrame(index + 1, mode)
        const answer = answers[method]
        return {
          name,
          n: index + 1,
          hit: answer.best === 'hit',
          reason: answer.best,
          guess: shelfNames[answer.guess],
          truth: shelfNames[target.label],
          tied: budget.ties > budget.slots && answer.rank === budget.boundary,
        }
      })
    })
}
export const totalsFor = (method: Method, mode: WindowMode) =>
  (method === 'siglip2' ? second.metrics : shelf.metrics[method]).totals[mode]
export const phoneTotals = { ...phone.totals, ocr: text.totals.ocr }
