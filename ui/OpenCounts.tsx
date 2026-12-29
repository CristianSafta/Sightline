import { useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { FolderOpen } from 'lucide-react'
import { explain, methodName } from './api'
import { readCountsReport } from './comparison'
import { Dialog, Notice, Spinner } from './kit'
import type { PhotoReport } from './photo'
import { PhotoTotals } from './PhotoReports'

export function OpenCounts({ className = 'text-btn' }: { className?: string }) {
  const input = useRef<HTMLInputElement>(null)
  const serial = useRef(0)
  const [result, setResult] = useState<PhotoReport | string | null>()
  const choose = () => input.current?.click()
  function close() {
    serial.current++
    setResult(undefined)
  }
  return (
    <>
      <button
        type="button"
        className={className}
        onClick={choose}
        title="Read a Counts JSON file on this device"
        aria-haspopup="dialog"
      >
        <FolderOpen />
        Open counts
      </button>
      <input
        type="file"
        hidden
        ref={input}
        accept=".json,application/json"
        aria-label="Counts JSON file"
        onChange={async (event) => {
          const file = event.currentTarget.files?.[0]
          event.currentTarget.value = ''
          if (!file) return
          const mark = ++serial.current
          setResult(null)
          try {
            const report = await readCountsReport(file)
            if (mark === serial.current) setResult(report)
          } catch (error) {
            if (mark === serial.current) setResult(explain(error))
          }
        }}
      />
      {result !== undefined &&
        createPortal(
          <Dialog className="shelf-report" title="Photo counts" close={close}>
            <div className="dialog-body stack-gap">
              {result === null ? (
                <Spinner label="Reading counts…" />
              ) : typeof result === 'string' ? (
                <Notice tone="error">{result}</Notice>
              ) : (
                <>
                  <Notice>
                    Reported method · {methodName[result.method]} (unverified). The file contains no
                    source photos.
                  </Notice>
                  <PhotoTotals report={result} />
                </>
              )}
              <p className="tiny">
                Sightline reads this file on your device without uploading or saving it.
              </p>
            </div>
            <div className="dialog-footer">
              <button type="button" className="btn" onClick={choose}>
                <FolderOpen />
                Open another
              </button>
              <button type="button" className="btn primary" onClick={close}>
                Done
              </button>
            </div>
          </Dialog>,
          document.body,
        )}
    </>
  )
}
