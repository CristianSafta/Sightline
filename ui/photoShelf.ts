import type { PhotoShelfMap } from './glb'
import type { PhotoReport } from './photo'

export type PhotoShelfSource = 'sample' | 'practice' | 'survey' | 'file'

// A downloaded file can claim any model or label itself synthetic. Only the
// app knows when it is displaying its own built-in examples.
function methodLabel(report: PhotoReport, source: PhotoShelfSource) {
  if (report.method === 'manual') {
    if (source === 'sample' && report.model === 'Synthetic example · GPT-6.3 Astra in Codex') {
      const marks = report.version.endsWith(' · QR setup and detected heads')
        ? 'QR + detector'
        : 'reference marks'
      return 'GPT-6.3 Astra in Codex · ' + marks
    }
    return 'Manual import (unverified)'
  }
  if (report.method === 'gaze') return source === 'file' ? 'Gaze-LLE (unverified)' : 'Gaze-LLE'
  if (report.method === 'astra')
    return source === 'file' ? 'GPT-6.3 Astra (unverified)' : 'GPT-6.3 Astra · API'
  throw Error('Unknown photo method.')
}

/** Keep only the fields needed by the diagram and the binary shelf. */
export function photoShelfMap(
  report: PhotoReport,
  width: number,
  height: number,
  source: PhotoShelfSource = 'file',
): PhotoShelfMap {
  const { rows, cols, photos, on_shelf, off, unknown, selection } = report
  if (selection) {
    const { pending, different_size, duplicate, unreadable, selected } = selection
    if (
      ![pending, different_size, duplicate, unreadable, selected].every(
        (n) => Number.isInteger(n) && n >= 0 && n <= 100,
      ) ||
      photos + pending + different_size + duplicate + unreadable !== selected
    )
      throw Error('Photo selection and analyzed count do not match.')
  }
  return {
    unit: 'photos',
    width,
    height,
    rows,
    cols,
    method: methodLabel(report, source),
    synthetic: source === 'sample' || source === 'practice' ? true : null,
    photos,
    on_shelf,
    off,
    unknown,
    ...(selection ? { selected: selection.selected } : {}),
    zones: report.zones.map(({ id, name, count }) => ({ id, name, count })),
  }
}
