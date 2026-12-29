import type { Layout, Method } from './api'
import { type PhotoData, type Picture } from './PhotoStudy'
import { previewReport, type PhotoResult } from './photo'
import { zoneName } from './utils'

export type Source = 'batch' | 'rows' | 'cells' | 'gaze'
export type BatchResults = {
  version: string
  reader: string
  inputs_sha256: string
  replay: {
    inputs_sha256: string
    matched: string[]
    posts: Record<string, number>
    reopened_identical: boolean
    reopened_posts: number
    counts_sha256: string
    report: {
      photos: number
      on_shelf: number
      unknown: number
      off: number
      zones: { count: number }[]
    }
  }
  cases: Array<{
    id: string
    ms: number
    jpeg_sha256: string
    choice: string
    zone: string
    target: string
    layout: Layout
  }>
}
export type SampleStudy = { photos: PhotoData; rows: RowResults; batch: BatchResults }
export type RowResults = {
  version: string
  synthetic: {
    photos: Array<{
      sid: string
      ms: number
      jpeg_sha256: string
      choice: string
      direct: string
      target: string
    }>
  }
}
export type Frame = {
  source: Picture
  result: PhotoResult
  target: string
  status: 'Transition' | 'Withheld' | 'Match' | 'Miss'
}
export const sources: Record<Source, string> = {
  batch: 'Astra · QR + detector',
  rows: 'Astra · reference rows',
  cells: 'Astra · 6 cells',
  gaze: 'Gaze-LLE · 6 cells',
}

function rowReason(choice: string) {
  if (choice.endsWith('.head')) return 'Head direction supports this row. Eye direction is unresolved.'
  if (choice.endsWith('.eyes')) return 'The reader cited eye and head direction.'
  if (choice === 'off') return 'The shopper appears to look away from the shelf.'
  return 'The available detail does not distinguish one row.'
}

export function titleFor(layout: Layout, id: string) {
  if (id === 'shelf') return 'On shelf'
  if (id === 'off') return 'Outside bay'
  return zoneName(layout, id)
}
export function matchesGroup(zone: string, group: string) {
  return !group || (group === 'shelf' ? zone.length === 2 : zone === group)
}

export function sampleCounts({ photos: study, rows, batch }: SampleStudy, source: Source) {
  const photos = study.photos.filter((p) => p.sid === 'demo')
  if (photos.length !== 8 || study.layout.cols !== 3 || study.layout.rows !== 2)
    throw Error('The eight example photos are unavailable.')
  const detected = source === 'batch',
    simple = source === 'rows' || detected,
    local = source === 'gaze'
  if (batch.cases.length !== photos.length || batch.version !== rows.version)
    throw Error('The batch readings belong to another study.')
  const layout = detected
    ? batch.cases[0].layout
    : simple
      ? { ...study.layout, cols: 1, names: { A1: 'Upper row', B1: 'Lower row' } }
      : study.layout
  const method: Method = local ? 'gaze' : 'manual'
  const model = 'Synthetic example · ' + (local ? 'Gaze-LLE' : 'GPT-6.3 Astra in Codex')
  const frames = photos.map((p, i): Frame => {
    const row = rows.synthetic.photos.find((t) => t.sid === p.sid && t.ms === p.ms)
    const test = batch.cases[i]
    const coarse = p.reference.length === 2 ? p.reference[0] + '1' : p.reference
    if (
      !row ||
      row.jpeg_sha256 !== p.jpeg_sha256 ||
      row.target !== coarse ||
      row.choice.split('.')[0] !== row.direct ||
      p.ms !== 250 + i * 2500
    )
      throw Error('The saved readings do not match this photo set.')
    const target = simple ? row.target : p.reference
    if (
      test.id !== 'p00' + (i + 1) ||
      test.ms !== p.ms ||
      test.jpeg_sha256 !== p.jpeg_sha256 ||
      test.target !== coarse ||
      test.choice.split('.')[0] !== test.zone ||
      test.layout.rows !== 2 ||
      test.layout.cols !== 1 ||
      JSON.stringify(test.layout.corners) !== JSON.stringify(batch.cases[0].layout.corners)
    )
      throw Error('The recorded batch does not match this shelf.')
    const answer = detected
      ? { zone: test.zone, reason: rowReason(test.choice), point: null }
      : simple
        ? { zone: row.direct, reason: rowReason(row.choice), point: null }
        : local
          ? p.gaze
          : p.photo
    const status =
      target === 'unknown'
        ? 'Transition'
        : answer.zone === 'unknown'
          ? 'Withheld'
          : target === answer.zone
            ? 'Match'
            : 'Miss'
    const result: PhotoResult = {
      zone: answer.zone,
      reason: answer.reason,
      point: answer.point ?? null,
      score: null,
      model,
      method,
      token: '',
      elapsed_ms: 0,
      cost_usd: null,
      version: local
        ? (p.gaze.version ?? 'Recorded local estimate')
        : rows.version + (detected ? ' · QR setup and detected heads' : ' · reference marks'),
    }
    return { source: detected ? { ...p, head: test.layout.head } : p, target, result, status }
  })
  const report = previewReport(
    frames.map((f) => f.result),
    layout,
  )
  if (detected) {
    const { replay } = batch
    const saved = replay.report
    if (
      replay.inputs_sha256 !== batch.inputs_sha256 ||
      replay.matched.join() !==
        batch.cases
          .map((x) => x.id)
          .reverse()
          .join() ||
      !replay.reopened_identical ||
      replay.reopened_posts !== 0 ||
      saved.photos !== report.photos ||
      saved.on_shelf !== report.on_shelf ||
      saved.unknown !== report.unknown ||
      saved.off !== report.off ||
      report.zones.some((z, i) => z.count !== saved.zones[i]?.count)
    )
      throw Error('The recorded restart check does not match the batch.')
  }
  report.selection = {
    selected: frames.length,
    pending: 0,
    duplicate: 0,
    different_size: 0,
    unreadable: 0,
  }
  const counts = (status: Frame['status']) => frames.filter((x) => x.status === status).length
  return {
    layout,
    frames,
    report,
    correct: counts('Match'),
    missed: counts('Miss'),
    withheld: counts('Withheld'),
    transitions: counts('Transition'),
  }
}
