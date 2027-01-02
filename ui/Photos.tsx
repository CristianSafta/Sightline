import { useEffect, useState } from 'react'
import { ArrowRight, Images, ShieldCheck } from 'lucide-react'
import { explain, type Catalog } from './api'
import { SourceSelector } from './Calibration'
import { Dialog, Notice, Spinner } from './kit'
import { photoCount } from './PhotoReports'
import { practicePhoto, type Practice } from './browserPhoto'
import { hosted, portable } from './portable'
import { PhotoSession } from './PhotoSession'

type Props = { catalog: Catalog | null; close: () => void; video: () => void }
function PracticeOption({ start }: { start: (sample: Practice) => void }) {
  const [ready, setReady] = useState<{ sample: Practice; src: string }>()
  const [error, fail] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const ctrl = new AbortController()
    let url = ''
    practicePhoto(ctrl.signal)
      .then((sample) => {
        if (ctrl.signal.aborted) return
        url = URL.createObjectURL(sample.file)
        setReady({ sample, src: url })
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(explain(e))
      })
    return () => {
      ctrl.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [attempt])
  if (error)
    return (
      <div className="photo-retry" role="status">
        <small>{error}</small>
        <button
          className="text-btn"
          onClick={() => {
            fail('')
            retry(attempt + 1)
          }}
        >
          Retry sample
        </button>
      </div>
    )
  if (!ready) return <Spinner label="Loading sample photo…" />
  return (
    <button
      className="photo-practice"
      onClick={() => start(ready.sample)}
      aria-label="Try a sample photo"
    >
      <img alt="" src={ready.src} />
      <b>
        Try a sample photo<small>Practice with a saved answer. No sharing required.</small>
      </b>
      <ArrowRight />
    </button>
  )
}

export function PhotoSurvey({ catalog, video, close }: Props) {
  const [files, select] = useState<File[]>([])
  const [practice, setPractice] = useState<Practice>()
  const [permission, allow] = useState(false)
  const [checking, checkCamera] = useState(false)
  const [staged, begin] = useState(false)
  const [error, fail] = useState('')
  const stage = (list?: FileList | null) => {
    if (!list?.length) return
    allow(false)
    fail('')
    select([])
    if (list.length > 100) {
      fail('Choose up to 100 photos per survey.')
      return
    }
    const batch = Array.from(list)
    if (
      batch.some(
        (f) => !['image/jpeg', 'image/png'].includes(f.type) || !f.size || f.size > 16 * 1024 * 1024,
      )
    ) {
      fail('Choose JPEG or PNG photos up to 16 MiB each.')
      return
    }
    select(batch)
  }
  const example = (sample: Practice) => {
    checkCamera(false)
    setPractice(sample)
    select([sample.file])
    fail('')
    begin(true)
  }
  const restart = () => {
    if (practice) {
      setPractice(undefined)
      select([])
    }
    allow(false)
    begin(false)
  }
  if (staged) return <PhotoSession {...{ files, close, catalog, practice, checking, restart }} />
  return (
    <Dialog title={portable ? 'New photo survey' : 'New analysis'} className="photo-setup" close={close}>
      <div className="dialog-body stack-gap">
        {portable ? (
          <p>
            Prepare an image and prompt for a vision model, then paste its JSON answer here.{' '}
            {hosted
              ? 'Your pictures stay in this tab. Only the built-in examples load from this site.'
              : 'This file works offline and sends no images.'}
          </p>
        ) : (
          <SourceSelector photos change={video} />
        )}
        <p>
          Choose one photo or a set from one fixed camera. Keep the shelf layout and framing unchanged.
          Mark one shopper per picture.
        </p>
        <label
          className={portable ? 'dropzone offline-upload' : 'dropzone'}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault()
            stage(e.dataTransfer.files)
          }}
        >
          <Images />
          {files.length ? (
            <>
              <b>{files.length === 1 ? files[0].name : photoCount(files.length) + ' selected'}</b>
              <span>Choose a different set</span>
            </>
          ) : (
            <>
              <b>
                Drop photos here or <span>browse files</span>
              </b>
              <span>1–100 JPEG or PNG photos · 16 MiB each</span>
            </>
          )}
          <input
            type="file"
            multiple
            aria-label="Choose photos"
            accept="image/jpeg,image/png"
            onChange={(e) => {
              stage(e.target.files)
              e.target.value = ''
            }}
          />
        </label>
        <div className="privacy">
          <ShieldCheck />
          <p>
            {portable
              ? 'The survey stays in this tab until you close it. Downloads stay on disk. Marked images may show faces and text. Share them only with permission.'
              : 'The browser resizes each photo and removes metadata. Save totals and optional shelf details. Cloud requests need approval for each photo.'}
          </p>
        </div>
        {catalog?.photo_study && !files.length && <PracticeOption start={example} />}
        {files.length > 0 && (
          <label className="check camera-option">
            <input
              type="checkbox"
              aria-label="Check this camera"
              checked={checking}
              onChange={(e) => checkCamera(e.target.checked)}
            />
            <span>
              <b>Check this camera</b>
              <small>
                For photos with known targets. Compare instructions with estimates in a separate report.
              </small>
            </span>
          </label>
        )}
        {files.length > 0 && (
          <label className="check">
            <input type="checkbox" checked={permission} onChange={(e) => allow(e.target.checked)} />I
            have permission to use the selected photos for local analysis.
          </label>
        )}
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
          </Notice>
        )}
      </div>
      {!!files.length && (
        <div className="dialog-footer">
          <button className="btn" onClick={close}>
            Cancel
          </button>
          <button className="btn primary" disabled={!permission} onClick={() => begin(true)}>
            {checking ? 'Set up check' : 'Set up survey'} <ArrowRight />
          </button>
        </div>
      )}
    </Dialog>
  )
}
