import { useEffect, useRef } from 'react'
import { FileCheck2, FolderOpen } from 'lucide-react'
import { api, explain, type Study, type CueSummary, studyUrl } from './api'
import { reveal } from './kit'
import { clock } from './utils'
import './cue-import.css'

type Packet = { primary: string; secondary?: string }
type Preview = Omit<CueSummary, 'revision' | 'scorable'> & {
  participant: string
  order: number
  peak_delay_ms: number
  values: string[]
  conflicts: number[]
}
export type CueDraft = { files: Packet; review: Preview }

export function canImportCues(s: Study) {
  return (
    s.reference_kind === 'review' &&
    !s.media.demo &&
    s.first_enqueue_revision === null &&
    s.revision === 0 &&
    !s.runs.length &&
    s.media.duration_ms === 20000 &&
    s.layout.rows === 2 &&
    s.layout.cols === 3 &&
    s.reference.length === 40 &&
    s.reference.every((v) => v === null)
  )
}

export function CueImport({
  study,
  busy,
  setBusy,
  fail,
  draft,
  apply,
  confirmed,
  confirm,
  jump,
  count,
}: {
  study: Study
  busy: boolean
  setBusy: (b: boolean) => void
  fail: (message: string) => void
  draft?: CueDraft
  apply: (value?: CueDraft) => void
  confirmed: boolean
  confirm: (v: boolean) => void
  jump: (ix: number) => void
  count: number
}) {
  const input = useRef<HTMLInputElement>(null)
  const status = useRef<HTMLDivElement>(null)
  const launch = useRef<HTMLButtonElement>(null)
  const wasOpen = useRef(false)
  useEffect(() => {
    if (draft) reveal(status.current)
    else if (wasOpen.current) reveal(launch.current)
    wasOpen.current = !!draft
  }, [draft])
  const load = async (files: File[]) => {
    if (busy || !files.length) return
    setBusy(true)
    fail('')
    try {
      if (files.length > 2 || files.some((f) => !f.size || f.size > 8192))
        throw Error('Choose one or two cue review JSON files, each up to 8 KiB.')
      const [primary, secondary] = await Promise.all(files.map((f) => f.text()))
      const packet = { primary, secondary }
      const review = await api<Preview>(studyUrl(study.id) + '/reference/cues/preview', 'POST', packet)
      apply({ files: packet, review })
    } catch (e) {
      fail(explain(e))
    } finally {
      setBusy(false)
    }
  }
  if (!draft)
    return (
      <div className="cue-loader">
        <div>
          <h3>Have a timed review?</h3>
          <p>
            Open one cue file or select two reviews of the same attempt together. You can also label this
            clip by hand.
          </p>
        </div>
        <input
          hidden
          ref={input}
          type="file"
          multiple
          accept=".json,application/json"
          aria-label="Cue review files"
          onChange={(e) => {
            const files = Array.from(e.target.files ?? [])
            e.target.value = ''
            void load(files)
          }}
        />
        <button className="btn" ref={launch} disabled={busy} onClick={() => input.current?.click()}>
          <FolderOpen />
          Load timed review
        </button>
      </div>
    )
  const r = draft.review
  const double = r.reviews === 2
  return (
    <div className="cue-draft">
      <div className="section-top wrap">
        <div role="status" tabIndex={-1} ref={status}>
          <h3>
            <FileCheck2 /> {r.cohort === 'held-out' ? 'Held out' : 'Development'} · {r.participant} ·
            Clip {r.order} · {r.condition}
          </h3>
          <p>
            {count} of 32 hold windows scored · 8 moves excluded · Peak timer delay {r.peak_delay_ms} ms
          </p>
        </div>
        <button className="text-btn" disabled={busy} onClick={() => apply()}>
          Remove preview
        </button>
      </div>
      {double && (
        <div className="cue-agreement">
          <p>
            Two reviews agreed on {32 - r.conflicts.length} of 32 holds. Both marked {r.agreed_unknown}{' '}
            unknown.
            {r.conflicts.length > 0 ? ' Disputed holds stay unknown. Check them at' : ''}
          </p>
          {r.conflicts.map((i) => (
            <button
              key={i}
              className="text-btn"
              aria-label={'Inspect disputed interval at ' + clock(study.windows[i][0], 1)}
              onClick={() => jump(i)}
            >
              {clock(study.windows[i][0], 1)}
            </button>
          ))}
        </div>
      )}
      <label className="check">
        <input
          type="checkbox"
          disabled={busy}
          checked={confirmed}
          onChange={(e) => confirm(e.target.checked)}
        />
        I checked this clip, the shelf orientation and the timing against the recording.
        {double ? ' These files came from independent reviews.' : ''}
      </label>
      <small>
        Save keeps labels, group, condition and review counts. The participant code, cue files and timer
        readings stay out of the library.
      </small>
    </div>
  )
}
