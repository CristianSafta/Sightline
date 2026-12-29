import { useEffect, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { api, explain, runName, type Study, type Run } from './api'
import { asset } from './portable'
import { Dialog, Notice, Spinner } from './kit'
import { HeadDetail, type PhotoData } from './PhotoStudy'
import { clock, focusWindow, zoneName } from './utils'
import './eye-study.css'

const value = (zone: string) => (zone === 'off' ? 'Off shelf' : zone === 'unknown' ? 'Unknown' : zone)

export function EyeStudy({
  study,
  run,
  close,
  jump,
}: {
  study: Study
  run: Run
  close: () => void
  jump: (i: number) => void
}) {
  const [data, load] = useState<PhotoData>()
  const [error, fail] = useState('')
  useEffect(() => {
    const request = new AbortController()
    api<PhotoData>('/api/photo-study', 'GET', undefined, request.signal)
      .then(load)
      .catch((e) => {
        if (!request.signal.aborted) fail(explain(e))
      })
    return () => request.abort()
  }, [])
  const m = run.metrics!
  return (
    <Dialog title="Can the camera see an eye movement?" wide close={close} className="eye-study">
      <div className="dialog-body stack-gap">
        <p>
          During this animation the head direction stays within 1.1° while the eyes visit four targets.
          The visible pupil moves by less than one pixel between adjacent columns in the 1280 × 720
          render. These are enlarged crops, with no added detail.
        </p>
        {error ? (
          <Notice tone="error">{error}</Notice>
        ) : !data ? (
          <Spinner label="Opening the four views…" />
        ) : (
          <div className="eye-series">
            {data.photos
              .filter((p) => p.sid === study.id)
              .map((p) => {
                const i = focusWindow(study, p.ms)
                const zone = run.result!.observations[i].zone
                const target = study.reference[i]!
                return (
                  <button
                    key={p.ms}
                    onClick={() => jump(i)}
                    aria-label={'Watch sample ' + clock(p.ms, 2)}
                  >
                    <HeadDetail head={p.head} src={asset(p.asset)} />
                    <strong>
                      {target} · {zoneName(study.layout, target)}
                    </strong>
                    <span>
                      Estimate <b>{value(zone)}</b>
                    </span>
                    <span className="text-btn">
                      {clock(p.ms, 2)} <ArrowRight />
                    </span>
                  </button>
                )
              })}
          </div>
        )}
        <div className="eye-legend">
          <b>{runName(run)}</b>
          <p>
            Across all {m.scored} clear samples, this run got {m.correct} right, made{' '}
            {m.answered - m.correct} wrong calls and withheld {m.scored - m.answered} answers. The four
            pictures above show the scripted targets and this video run’s estimates at those times.
            Select one to inspect it.
          </p>
        </div>
        <p>
          A line pointing straight out from the animated head stays in B3 during the holds. Always
          choosing B3 would get 4 of 16 right. This case tests what a small image can reveal about a
          scripted gaze direction.
        </p>
      </div>
    </Dialog>
  )
}
