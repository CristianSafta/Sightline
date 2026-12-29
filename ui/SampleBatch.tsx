import { useEffect, useState } from 'react'
import { ArrowRight, Download } from 'lucide-react'
import { explain } from './api'
import { sampleFile } from './browserPhoto'
import { guideCheck } from './handoff'
import { Dialog, Notice, Spinner } from './kit'
import { prepareShot, previewReport, selectionCounts, type PhotoItem } from './photo'
import { makeGuide } from './photoBatch'
import { PhotoHandoff } from './PhotoHandoff'
import { PhotoTrace } from './PhotoTrace'
import { CameraResults } from './CameraResults'
import { downloadTotals, PhotoTotals } from './PhotoReports'
import { asset } from './portable'
import { sampleCounts, type SampleStudy } from './sampleCounts'

/**
 * Only the bundled animation can reach this path. Both editions rebuild their
 * own guides and checks. Archived replies contribute choices, never receipts.
 */
export function SampleBatch({ study, close }: { study: SampleStudy; close: () => void }) {
  const [items, load] = useState<PhotoItem[]>()
  const [step, progress] = useState(0)
  const [error, fail] = useState('')
  const [counts, review] = useState(false)
  const [inspect, follow] = useState('')
  const [check, score] = useState(false)
  const grid = study.batch.cases[0].layout
  useEffect(() => {
    const ctrl = new AbortController()
    const run = async () => {
      const { frames } = sampleCounts(study, 'batch')
      const ready: PhotoItem[] = []
      for (const [i, frame] of frames.entries()) {
        ctrl.signal.throwIfAborted()
        const sample = await sampleFile(study.photos.layout, frame.source, study.rows, ctrl.signal)
        const file = sample.file
        const shot = await prepareShot(file)
        const layout = study.batch.cases[i].layout
        const guide = await makeGuide(shot, layout, ctrl.signal)
        ctrl.signal.throwIfAborted()
        const queued = guideCheck(guide.prompt)
        if (ready.some((x) => x.queued === queued || x.digest === shot.digest))
          throw Error('Two example photos have the same check.')
        ready.push({
          file,
          queued,
          head: layout.head,
          width: shot.width,
          height: shot.height,
          digest: shot.digest,
        })
        progress(i + 1)
      }
      load(ready)
    }
    run().catch((e) => {
      if (!ctrl.signal.aborted) fail(explain(e))
    })
    return () => ctrl.abort()
  }, [study])
  if (!items)
    return (
      <Dialog title="Sample batch" close={close}>
        <div className="dialog-body stack-gap">
          {error ? (
            <Notice tone="error">{error}</Notice>
          ) : (
            <>
              <Spinner label={'Preparing marked photos · ' + step + ' of 8'} />
              <p>
                Checking the synthetic files and applying the saved shelf and head boxes. No model call.
              </p>
            </>
          )}
        </div>
        <div className="dialog-footer">
          <button className="btn" onClick={close}>
            {error ? 'Close' : 'Cancel'}
          </button>
        </div>
      </Dialog>
    )
  if (!counts)
    return (
      <PhotoHandoff
        items={items}
        grid={grid}
        close={() => (items.some((i) => i.result) ? review(true) : close())}
        clear={close}
        practice={study.batch.cases.map((c) => c.choice)}
        accept={(next) => {
          load(next.map((i) => (i.result ? { ...i, result: { ...i.result, token: '' } } : i)))
          review(true)
        }}
      />
    )
  if (inspect) return <PhotoTrace items={items} grid={grid} filter={inspect} close={() => follow('')} />
  if (check)
    return (
      <CameraResults
        example
        items={items}
        grid={grid}
        targets={study.batch.cases.map((row) => row.target)}
        close={() => score(false)}
        back={() => score(false)}
      />
    )
  const report = previewReport(
    items.flatMap((i) => (i.result ? [i.result] : [])),
    grid,
  )
  report.selection = selectionCounts(items)
  report.model = 'Synthetic batch · Manual import (unverified)'
  return (
    <Dialog title="Sample batch counts" className="shelf-report sample-batch-counts" close={close}>
      <div className="dialog-body stack-gap">
        <PhotoTotals
          report={report}
          onInspect={follow}
          source="sample"
          frame={{
            width: 1280,
            height: 720,
            calibration: 'qr',
            corners: grid.corners,
            src: asset(study.photos.photos.find((p) => p.sid === 'demo')!.asset),
          }}
        />
        <button className="text-btn" onClick={() => score(true)}>
          Check against scripted targets <ArrowRight />
        </button>
        <p>
          Practice results stay out of the library. Save the totals with <b>Counts JSON</b>. Choose{' '}
          <b>Open counts</b> in the dashboard to see what the file keeps.
        </p>
      </div>
      <div className="dialog-footer">
        <button className="btn" onClick={close}>
          Done
        </button>
        {items.some((i) => i.queued) && (
          <button className="btn" onClick={() => review(false)}>
            Remaining replies <ArrowRight />
          </button>
        )}
        <button className="btn primary" onClick={() => downloadTotals(report)}>
          <Download />
          Counts JSON
        </button>
      </div>
    </Dialog>
  )
}
