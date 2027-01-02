import type { ReactNode } from 'react'
import { Check, Download, Save } from 'lucide-react'
import { Dialog, Notice, Spinner } from './kit'
import { type PhotoReport, type SavedPhotoReport } from './photo'
import { downloadTotals } from './PhotoReports'
import { portable } from './portable'

export function PhotoCountsReview({
  totals,
  saved,
  title,
  name,
  save,
  close,
  back,
  exit,
  busy,
  error,
  invalid,
  incomplete,
  practice,
  children,
}: {
  totals: PhotoReport
  saved?: SavedPhotoReport
  title: string
  name: (title: string) => void
  save: () => void
  close: () => void
  back: () => void
  exit: () => void
  busy: boolean
  error: string
  invalid: boolean
  incomplete: boolean
  practice: boolean
  children: ReactNode
}) {
  const canSave = !portable && !practice
  return (
    <Dialog
      title={practice ? 'Practice counts' : (saved?.title ?? 'Review photo counts')}
      close={exit}
      className="shelf-report"
    >
      <div className="dialog-body stack-gap">
        {children}
        {practice ? (
          <p>
            This synthetic example stays out of the library and survey comparisons. Download the practice
            counts to keep a copy.
          </p>
        ) : portable ? (
          <p>
            Download the counts to keep a copy before closing. This includes zone names, totals,
            exclusions and any comparison setup you select. No photos, file names or head positions.
          </p>
        ) : saved ? (
          <Notice tone="good" bringIntoView>
            Saved to{' '}
            <a className="text-btn" href="#/library" onClick={close}>
              Library
            </a>
            . The report contains no images or head positions.
          </Notice>
        ) : (
          <>
            <label>
              Survey name
              <input
                type="text"
                value={title}
                disabled={busy}
                placeholder="e.g. Coffee shelf · Saturday"
                maxLength={80}
                onChange={(e) => name(e.target.value)}
              />
            </label>
            <p>
              Save counts, names, method and any comparison details you select. Use non-personal names.
            </p>
          </>
        )}
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
          </Notice>
        )}
      </div>
      <div className="dialog-footer">
        {saved ? (
          <button className="btn" onClick={close}>
            <Check />
            Done
          </button>
        ) : (
          <button className="btn" disabled={busy} onClick={back}>
            Back
          </button>
        )}
        <button
          disabled={busy || invalid}
          className={canSave ? 'btn' : 'btn primary'}
          onClick={() => downloadTotals(totals)}
        >
          <Download />
          Counts JSON
        </button>
        {canSave && !saved && (
          <button
            className="btn primary"
            disabled={busy || !title.trim() || invalid || incomplete}
            onClick={save}
          >
            {busy ? <Spinner /> : <Save />}Save survey
          </button>
        )}
      </div>
    </Dialog>
  )
}
