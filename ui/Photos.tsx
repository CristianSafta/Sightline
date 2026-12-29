import { useCallback, useEffect, useId, useRef, useState } from 'react'
import {
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  ScanFace,
  Images,
  LayoutGrid,
  PackagePlus,
  ShieldCheck,
  Save,
  Trash2,
  Undo2,
} from 'lucide-react'
import { api, explain, type Layout, type Method, type Catalog } from './api'
import { initial, Editor, SourceSelector, GridFields, cleanLayout, type Mode } from './Calibration'
import { Confirm, Dialog, Notice, Spinner, reveal } from './kit'
import {
  prepareShot,
  previewReport,
  photoStatus,
  selectionCounts,
  nextUnanalysed,
  type PhotoItem,
  type PhotoResult,
  type Shot,
  type SavedPhotoReport,
} from './photo'
import { PhotoTotals, downloadTotals, photosURL, photoCount } from './PhotoReports'
import { useReportSave } from './useReportSave'
import { PeriodFields, RepeatGrid, RepeatVisit } from './Period'
import {
  type Comparable,
  emptyPeriod,
  periodIssue,
  plainLabel,
  reuseIssue,
  sameProducts,
  validNames,
  useGrid,
} from './comparison'
import {
  practicePhoto,
  rowPreset,
  exampleAnswer,
  sampleMarks,
  type Guide,
  type Practice,
} from './browserPhoto'
import { makeGuide, manualAnswer, validatePhotoResult } from './photoBatch'
import { guideCheck } from './handoff'
import { reviewTargets, suggestHead } from './headBatch'
import { AnswerDrafts } from './AnswerDrafts'
import { HeadReview } from './HeadReview'
import { PhotoHandoff } from './PhotoHandoff'
import { PhotoTrace } from './PhotoTrace'
import { CheckTargets } from './CheckTargets'
import { CameraResults } from './CameraResults'
import { useLocalPair } from './useLocalPair'
import { GridFile } from './GridFile'
import { hosted, portable } from './portable'
import { clock, zoneName } from './utils'
import './photos.css'
import './camera.css'

type Props = { catalog: Catalog | null; close: () => void; video: () => void }
type Phase = 'preview' | 'locate' | 'guide' | 'predict' | 'save' | null
const defaultHead = initial().head

function BoxPreview({ shot, suggested }: { shot: Shot; suggested?: Layout['head'] }) {
  // Show the actual box contents locally. No new bitmap or server request is needed.
  const [x, y, right, bottom] = suggested ?? defaultHead
  const w = right - x,
    h = bottom - y
  const ratio = (w * shot.width) / (h * shot.height)
  return (
    <div className="photo-box-check">
      <div style={{ aspectRatio: ratio, width: Math.min(88, 80 * ratio) }}>
        <img
          src={'data:image/jpeg;base64,' + shot.image}
          alt={suggested ? 'Inside the suggested head box' : 'Inside the default head box'}
          draggable={false}
          style={{ width: 100 / w + '%', left: (-100 * x) / w + '%', top: (-100 * y) / h + '%' }}
        />
      </div>
      <p>
        {suggested
          ? 'Check that this is the right shopper. Adjust the orange box to fit the whole head.'
          : 'Each photo starts with this default box. Draw around one head or adjust the handles with the arrow keys.'}
      </p>
    </div>
  )
}

function PhotoPrompt({ prompt }: { prompt: string }) {
  const id = useId()
  const text = useRef<HTMLTextAreaElement>(null)
  const [status, show] = useState('')
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(prompt)
      show('Copied')
    } catch {
      text.current?.focus()
      text.current?.select()
      show('Select Copy on your device')
    }
  }
  return (
    <div className="photo-prompt">
      <div className="section-top wrap">
        <label htmlFor={id}>Photo prompt</label>
        <button className="text-btn" onClick={copy} aria-live="polite">
          {status === 'Copied' ? <Check /> : <Copy />}
          {status || 'Copy prompt'}
        </button>
      </div>
      <textarea
        id={id}
        ref={text}
        readOnly
        onFocus={(e) => e.target.select()}
        value={prompt}
        rows={4}
        spellCheck={false}
      />
    </div>
  )
}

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

function PracticeEvidence({
  practice,
  layout,
  zone,
}: {
  practice: Practice
  layout: Layout
  zone: string
}) {
  if (!sampleMarks(layout, practice))
    return (
      <p>To compare with the scripted target, remove this estimate and restore the original marks.</p>
    )
  const describe = (id: string) => {
    if (id === 'unknown') return 'Unknown'
    if (id === 'off') return 'Outside bay'
    if (layout.cols !== 1) return id
    return id + ' · ' + (id.startsWith('A') ? 'Upper row' : 'Lower row')
  }
  return (
    <div className="practice-evidence">
      {zone === 'unknown' && (
        <p>
          This photo stays in the count as unknown. A clear look away would count as outside the bay.
        </p>
      )}
      <dl>
        <dt>Scripted target</dt>
        <dd>{practice.reference === 'unknown' ? 'Transition' : describe(practice.reference)}</dd>
        <dt>Astra · video</dt>
        <dd>{describe(practice.video)}</dd>
      </dl>
      <small>
        Separate Codex video review at {clock(practice.ms, 2)} in the synthetic clip.
        {layout.cols === 1 && ' The target and video use the original six cell IDs.'}
      </small>
    </div>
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
  if (staged) return <Survey {...{ files, close, catalog, practice, checking, restart }} />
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

function Survey({
  catalog,
  close,
  files,
  restart,
  practice,
  checking,
}: {
  catalog: Catalog | null
  close: () => void
  files: File[]
  restart: () => void
  practice?: Practice
  checking: boolean
}) {
  const [items, setItems] = useState<PhotoItem[]>(() => files.map((file) => ({ file })))
  const [index, pick] = useState(0)
  const [grid, setGrid] = useState(() => practice?.layout ?? initial())
  const initialGrid = useRef(grid)
  const [mode, toggle] = useState<Mode>('shelf')
  const [method, choose] = useState<Method>(!practice && !portable && catalog?.gaze ? 'gaze' : 'manual')
  const canSave = !portable && !practice && !checking
  const [reference, lockTargets] = useState<readonly string[]>()
  const [draft, editTargets] = useState(() => files.map(() => ''))
  const [shot, preview] = useState<Shot>()
  const [phase, work] = useState<Phase>('preview')
  const [confirmed, confirm] = useState(false)
  const [markStatus, showMarkStatus] = useState('')
  const [consent, authorise] = useState(false)
  const [guide, setGuide] = useState<Guide>()
  const guideLink = useRef<HTMLAnchorElement>(null)
  const shopperButton = useRef<HTMLButtonElement>(null)
  const feedback = useRef<HTMLDivElement>(null)
  const [error, fail] = useState('')
  const [review, summarize] = useState(false)
  const [batch, openBatch] = useState(false)
  const [heads, reviewHeads] = useState(false)
  const [inspect, follow] = useState('')
  const [repeat, enable] = useState(false)
  const [period, updatePeriod] = useState(emptyPeriod)
  const [source, setSource] = useState<Comparable>()
  const panel = useRef<HTMLElement>(null)
  const [removePaid, askRemoval] = useState(false)
  const [title, name] = useState('')
  const [saved, store] = useState<SavedPhotoReport>()
  const persist = useReportSave<SavedPhotoReport>(photosURL)
  const [discard, ask] = useState<'exit' | 'restart' | null>(null)
  const flight = useRef(false)
  const item = items[index]
  const results = items.flatMap((i) => (i.result ? [i.result] : []))
  const answer = item.draft ?? ''
  const hasDraft = items.some((i) => i.draft)
  const dirty = !!(
    initialGrid.current !== grid ||
    heads ||
    reference ||
    draft.some(Boolean) ||
    results.length ||
    guide ||
    confirmed ||
    items.some((i) => i.draft || i.head)
  )
  const queued = items.filter((i) => i.queued).length
  const first = items.find((i) => i.result) ?? items.find((i) => i.queued)
  const locked = !!first || !!reference
  const conflict = results.some(
    (r) =>
      r.method !== results[0].method || r.model !== results[0].model || r.version !== results[0].version,
  )
  const layout = { ...grid, head: item.head ?? grid.head }
  const clean = cleanLayout(layout)
  // Camera controls are scored in this tab. Never include target labels or
  // operator-entered names in guides, model calls or saved survey reports.
  const modelLayout = checking ? { ...clean, names: {} } : clean
  const canPair = !!(
    checking &&
    reference &&
    method === 'manual' &&
    !portable &&
    !practice &&
    catalog?.gaze &&
    !conflict
  )
  const pair = useLocalPair(items, modelLayout, canPair)
  const namesOK = validNames(clean)
  const busy = phase !== null
  const periodError = repeat ? periodIssue(period) : ''
  const normalizedPeriod = {
    ...period,
    view: plainLabel(period.view),
    display: plainLabel(period.display),
  }
  const issue =
    source &&
    reuseIssue(source, {
      layout: clean,
      method,
      result: first?.result,
      period: normalizedPeriod,
      width: first?.width ?? shot?.width ?? source.period.width,
      height: first?.height ?? shot?.height ?? source.period.height,
      catalog,
      portable,
      review,
    })
  const defaultBox = !practice && defaultHead.every((v, i) => v === layout.head[i])
  const clear = () => {
    confirm(false)
    showMarkStatus('')
    authorise(false)
    setGuide(undefined)
    fail('')
  }
  const update = useCallback(
    (patch: Partial<PhotoItem>) =>
      setItems((list) => list.map((s, i) => (i === index ? { ...s, ...patch } : s))),
    [index],
  )
  const setLayout = (next: Layout) => {
    clear()
    if (
      checking &&
      !locked &&
      (next.rows !== grid.rows || next.cols !== grid.cols || next.corners !== grid.corners)
    ) {
      editTargets(files.map(() => ''))
    }
    if (!locked) setGrid({ ...next, head: grid.head })
    const moved = next.head.some((v, i) => v !== layout.head[i])
    // Changing shelf corners or names does not select the default head.
    update({ head: moved ? next.head : item.head, previousHead: moved ? undefined : item.previousHead })
  }
  const repeatVisit = (stage: 'setup' | 'result' | 'review') =>
    source && (
      <RepeatVisit
        {...{ source, stage, issue, panel }}
        positionOnly={!sameProducts(source, clean)}
        disabled={busy}
        value={period}
        change={(next) => {
          authorise(false)
          updatePeriod(next)
        }}
        restore={() => {
          const { rows, cols, corners } = useGrid(source, layout)
          setLayout({ ...layout, rows, cols, corners })
        }}
        independent={() => {
          clear()
          setSource(undefined)
          enable(false)
          updatePeriod(emptyPeriod())
          if (!locked && method !== 'manual' && !catalog?.[method]) choose('manual')
        }}
      />
    )
  const select = (i: number) => {
    if (i < 0 || i >= items.length || flight.current || i === index) return
    clear()
    preview(undefined)
    work('preview')
    pick(i)
    toggle(locked || items[i].draft ? 'head' : 'shelf')
  }
  useEffect(() => {
    let gone = false
    // Reopening a file must never display an old estimate on changed pixels.
    const expected = item.result || item.queued || item.draft ? item.digest : undefined
    prepareShot(files[index])
      .then((s) => {
        if (!gone) {
          if (expected && expected !== s.digest)
            throw Error('This file has changed. Its marked photo is unavailable.')
          update({ width: s.width, height: s.height, digest: s.digest, unreadable: false })
          preview(s)
        }
      })
      .catch((e) => {
        if (!gone) {
          update({ unreadable: true })
          fail(explain(e))
        }
      })
      .finally(() => {
        if (!gone) work(null)
      })
    return () => {
      gone = true
    }
  }, [index, files, update])
  useEffect(() => {
    if (guide) reveal(guideLink.current)
  }, [guide])
  useEffect(() => {
    if (source) reveal(panel.current)
  }, [source])
  useEffect(() => {
    if (item.result) reveal(feedback.current)
  }, [item.result])
  useEffect(() => {
    if (saved || (!dirty && phase !== 'predict')) return
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty, saved, phase])
  const exit = () => {
    if (flight.current) return
    if (dirty && !saved) ask('exit')
    else close()
  }
  const status = photoStatus(items, item)
  const mismatch = status === 'different size' && (item.lockedFrame ?? first)
  const duplicate = status === 'duplicate'
  const modelReady =
    method === 'manual' || (method === 'gaze' ? catalog?.gaze : !practice && catalog?.astra && consent)
  const canRequest =
    shot &&
    (!checking || !!reference) &&
    !busy &&
    !mismatch &&
    !duplicate &&
    !item.queued &&
    !item.result &&
    !issue &&
    !conflict &&
    (method === 'manual' || !hasDraft) &&
    confirmed &&
    modelReady &&
    namesOK
  const canSuggest = !practice && !portable && catalog?.detector && !guide && !answer
  const groupSize =
    canSuggest && files.length > 1 && modelReady && method !== 'astra' && (!checking || reference)
      ? reviewTargets(items).length
      : 0
  const suggest = async () => {
    if (!shot || !canSuggest || item.result || flight.current || busy) return
    clear()
    if (item.previousHead) {
      update({
        head: item.previousHead === grid.head ? undefined : item.previousHead,
        previousHead: undefined,
      })
      return
    }
    work('locate')
    flight.current = true
    try {
      const proposal = await suggestHead(shot, modelLayout)
      if (proposal.status === 'suggested') {
        update({ head: proposal.head, previousHead: layout.head })
      } else {
        const reason = {
          multiple: 'Several heads detected.',
          missing: 'No head detected.',
          invalid: 'The detected box does not fit the survey.',
        }
        showMarkStatus(reason[proposal.status] + ' Box unchanged. Draw around one head to continue.')
      }
    } catch (e) {
      fail(explain(e))
    } finally {
      flight.current = false
      work(null)
    }
  }
  const batching = method === 'manual' && files.length > 1 && !practice
  const addToBatch = async () => {
    if (!shot || !canRequest || !batching || answer || flight.current) return
    flight.current = true
    work('guide')
    fail('')
    let next = -1
    try {
      const check = guideCheck((guide ?? (await makeGuide(shot, modelLayout))).prompt)
      if (items.some((i) => i.queued === check))
        throw Error('This marked photo is already in the batch.')
      const reserved = items.slice()
      reserved[index] = { ...item, head: layout.head, queued: check, previousHead: undefined }
      setItems(reserved)
      clear()
      next = nextUnanalysed(reserved, index)
    } catch (e) {
      fail(explain(e))
    } finally {
      work(null)
      flight.current = false
    }
    if (next !== -1) select(next)
  }
  const request = async () => {
    if (!shot || !canRequest || flight.current) return
    const payload = { image: shot.image, layout: modelLayout, permission: true }
    flight.current = true
    fail('')
    try {
      if (method === 'manual' && !guide) {
        work('guide')
        const { guide: png, prompt } = await makeGuide(shot, payload.layout)
        setGuide({
          guide: png,
          prompt,
          sampleAnswer: practice ? exampleAnswer(prompt, payload.layout, practice) : undefined,
        })
        return
      }
      work('predict')
      const result =
        method === 'manual'
          ? await manualAnswer(shot, payload.layout, answer, !!practice)
          : await api<PhotoResult>('/api/photos/predict', 'POST', {
              ...payload,
              method,
              consent: method === 'astra' && consent,
              answer: '',
            })
      validatePhotoResult(result, payload.layout, method)
      const displayed =
        practice && !portable
          ? { ...result, token: '', model: 'Practice photo · ' + result.model }
          : result
      if (checking && results.length) {
        const previous = results[0]
        if (
          previous.method !== result.method ||
          previous.version !== result.version ||
          previous.model !== result.model
        )
          throw Error(
            'The estimator changed during this check. This answer cannot be combined with the first. Keep a copy of the partial check and start a new one. Any charges still apply.',
          )
      }
      update({ result: displayed, head: layout.head, draft: undefined, previousHead: undefined })
      clear()
    } catch (e) {
      fail(explain(e))
      authorise(false)
    } finally {
      work(null)
      flight.current = false
    }
  }
  const save = async () => {
    if (
      !canSave ||
      flight.current ||
      !title.trim() ||
      !results.length ||
      queued > 0 ||
      hasDraft ||
      conflict ||
      issue ||
      saved ||
      periodError
    )
      return
    work('save')
    flight.current = true
    fail('')
    try {
      const payload = {
        title: title.trim(),
        // Reports use the shelf grid only. Browsing other heads must not change a retry.
        layout: { ...clean, head: defaultHead },
        tokens: results.map((r) => r.token),
        selection: selectionCounts(items),
        ...(repeat ? { period: normalizedPeriod } : {}),
      }
      store(await persist(payload))
    } catch (e) {
      fail(explain(e))
    } finally {
      work(null)
      flight.current = false
    }
  }
  const removeEstimate = () => {
    if (checking) return
    update({ result: undefined })
    clear()
    toggle('head')
  }
  const drafts = hasDraft && (
    <AnswerDrafts
      items={items}
      index={index}
      disabled={busy}
      hint={
        review && canSave
          ? 'Import or discard each draft before saving.'
          : !locked && !portable && !practice
            ? 'Import or discard each draft before switching estimators.'
            : undefined
      }
      open={(i) => {
        summarize(false)
        select(i)
        toggle('head')
      }}
      discard={(i) => {
        setItems((list) => list.map((entry, n) => (i === n ? { ...entry, draft: undefined } : entry)))
        fail('')
      }}
    />
  )
  if (heads && shot && method !== 'astra')
    return (
      <HeadReview
        items={items}
        layout={{ ...modelLayout, head: defaultHead }}
        frame={item.lockedFrame ?? shot}
        method={method}
        checking={checking}
        expected={source}
        close={(updated, reviewResults) => {
          setItems(updated)
          reviewHeads(false)
          clear()
          if (reviewResults) {
            if (method === 'manual') openBatch(true)
            else summarize(true)
          }
        }}
      />
    )
  if (batch && queued && batching)
    return (
      <PhotoHandoff
        items={items}
        grid={modelLayout}
        close={() => openBatch(false)}
        clear={() => {
          setItems(items.map((i) => ({ ...i, queued: undefined })))
          openBatch(false)
          clear()
        }}
        accept={(updated) => {
          setItems(updated)
          openBatch(false)
          clear()
          summarize(true)
        }}
      />
    )
  if (removePaid)
    return (
      <Confirm
        title="Remove this paid estimate?"
        explain="The original charge still applies. A replacement needs new approval and may incur another charge."
        action="Remove estimate"
        onClose={() => askRemoval(false)}
        onAccept={async () => removeEstimate()}
      />
    )
  if (discard)
    return (
      <Dialog
        title={checking ? 'Discard this camera check?' : 'Discard this survey?'}
        close={() => ask(null)}
      >
        <div className="dialog-body">
          <p>
            {checking
              ? 'Your calibration, targets and any drafts will be lost.'
              : 'Your calibration and any draft answers will be lost.'}
            {results.length > 0
              ? ' This also discards estimates for ' + photoCount(results.length) + '.'
              : ''}{' '}
            {!canSave
              ? 'Any downloaded copies remain on disk.' +
                (checking && method === 'astra' ? ' Any charges still apply.' : '')
              : 'Any API charges already incurred still apply.'}
          </p>
        </div>
        <div className="dialog-footer">
          <button className="btn" onClick={() => ask(null)}>
            Keep editing
          </button>
          <button className="btn danger" onClick={discard === 'restart' ? restart : close}>
            {checking ? 'Discard check' : 'Discard survey'}
          </button>
        </div>
      </Dialog>
    )
  if (checking && !reference && mode === 'head' && shot)
    return (
      <CheckTargets
        files={files}
        grid={clean}
        catalog={catalog}
        method={method}
        choose={choose}
        draft={draft}
        edit={editTargets}
        lock={(key) => {
          clear()
          const lockedFrame = { width: shot.width, height: shot.height }
          setItems((list) => list.map((entry) => ({ ...entry, lockedFrame })))
          lockTargets(key)
        }}
        back={() => toggle('shelf')}
      />
    )
  if (review && reference)
    return (
      <CameraResults
        items={items}
        grid={clean}
        targets={reference}
        pair={canPair || pair.running || pair.completed ? pair : undefined}
        available={canPair}
        close={exit}
        back={() => summarize(false)}
      />
    )
  if (review) {
    if (inspect && !saved)
      return (
        <PhotoTrace
          items={items}
          filter={inspect}
          grid={clean}
          close={() => follow('')}
          open={(i) => {
            follow('')
            summarize(false)
            select(i)
          }}
        />
      )
    const totals = saved?.report ?? previewReport(results, clean)
    if (!saved) totals.selection = selectionCounts(items)
    if (!saved && repeat && first?.width && first.height && !periodError) {
      totals.period = {
        ...normalizedPeriod,
        width: first.width,
        height: first.height,
        corners: layout.corners,
      }
    }
    return (
      <Dialog
        title={practice ? 'Practice counts' : (saved?.title ?? 'Review photo counts')}
        close={exit}
        className="shelf-report"
      >
        <div className="dialog-body stack-gap">
          <PhotoTotals
            report={totals}
            showPeriod={!!saved}
            onInspect={saved || busy ? undefined : follow}
            source={practice ? 'practice' : 'survey'}
            alternate={
              !saved && !busy && first?.result && first.digest
                ? { file: first.file, digest: first.digest, corners: clean.corners }
                : undefined
            }
            frame={
              !saved && !busy && shot && item.result && item.digest === shot.digest
                ? {
                    width: shot.width,
                    height: shot.height,
                    corners: clean.corners,
                    src: 'data:image/jpeg;base64,' + shot.image,
                    calibration: practice && sampleMarks(clean, practice) ? 'reference' : undefined,
                  }
                : undefined
            }
          />
          {drafts}
          {queued > 0 && (
            <Notice>
              A batch with {photoCount(queued)} is waiting for answers. Pending photos stay out of
              totals.{' '}
              <button className="text-btn" onClick={() => openBatch(true)}>
                Open batch
              </button>
            </Notice>
          )}
          {!saved && !practice && (
            <>
              <PeriodFields
                enabled={repeat}
                toggle={enable}
                value={period}
                change={updatePeriod}
                disabled={busy}
                linked={!!source}
              />
              {repeatVisit('review')}
            </>
          )}
          {periodError && !issue && <Notice tone="warn">{periodError}</Notice>}
          {practice ? (
            <p>
              This synthetic example stays out of the library and survey comparisons. Download the
              practice counts to keep a copy.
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
            <button
              className="btn"
              disabled={busy}
              onClick={() => {
                summarize(false)
                fail('')
              }}
            >
              Back
            </button>
          )}
          <button
            disabled={busy || !!periodError || !!issue}
            className={canSave ? 'btn' : 'btn primary'}
            onClick={() => downloadTotals(totals)}
          >
            <Download />
            Counts JSON
          </button>
          {canSave && !saved && (
            <button
              className="btn primary"
              disabled={busy || !title.trim() || !!periodError || !!issue || queued > 0 || hasDraft}
              onClick={save}
            >
              {busy ? <Spinner /> : <Save />}Save survey
            </button>
          )}
        </div>
      </Dialog>
    )
  }

  const result = item.result
  const next = nextUnanalysed(items, index)
  const advance = () => {
    if (next !== -1 && next !== index) select(next)
  }
  return (
    <Dialog
      title={checking ? 'Camera check' : practice ? 'Practice photo' : 'Photo survey'}
      close={exit}
      wide
      className="setup-dialog photo-session"
      key="photos"
    >
      <div className="dialog-body stack-gap">
        <div className="photo-nav">
          <button
            className="icon"
            aria-label="Previous photo"
            disabled={index === 0 || busy}
            onClick={() => select(index - 1)}
          >
            <ChevronLeft />
          </button>
          <select
            aria-label="Current photo"
            disabled={busy}
            value={index}
            onChange={(e) => select(+e.target.value)}
          >
            {items.map((entry, i) => {
              const state = photoStatus(items, entry)
              const note =
                entry.result?.zone ?? (state !== 'pending' ? state : entry.draft ? 'draft' : '')
              return (
                <option key={i} value={i}>
                  Photo {i + 1} of {items.length}
                  {note ? ' · ' + note : ''}
                </option>
              )
            })}
          </select>
          <button
            className="icon"
            aria-label="Next photo"
            disabled={index + 1 === items.length || busy}
            onClick={() => select(index + 1)}
          >
            <ChevronRight />
          </button>
          <span>{item.file.name}</span>
          <b>
            {results.length} / {items.length} analysed
          </b>
        </div>
        {drafts}
        {reference && (
          <div className="camera-lock">
            <ShieldCheck /> Targets locked · Each first estimate stays in this check only.
          </div>
        )}
        {conflict && (
          <Notice tone="warn">
            These estimates use different model versions. Remove results from other versions before
            continuing the survey.
          </Notice>
        )}
        {phase === 'preview' ? (
          <Spinner label="Opening photo…" />
        ) : !shot && item.result ? (
          <div className="photo-outcome">
            <h3>
              Previous estimate ·{' '}
              {item.result.zone === 'off' ? 'Outside bay' : zoneName(layout, item.result.zone)}
            </h3>
            <p>The estimate still counts. This copy of the photo cannot be displayed.</p>
            {!checking && (
              <button
                className="text-btn"
                onClick={() => (item.result?.method === 'astra' ? askRemoval(true) : removeEstimate())}
              >
                <Trash2 />
                Remove estimate
              </button>
            )}
          </div>
        ) : !shot && item.queued ? (
          <button className="text-btn" onClick={() => update({ queued: undefined })}>
            <Trash2 />
            Remove from batch
          </button>
        ) : (
          shot && (
            <>
              {mismatch ? (
                <Notice tone="error">
                  {item.lockedFrame
                    ? 'The locked camera frame'
                    : first?.result
                      ? 'The first counted photo'
                      : 'The first queued photo'}{' '}
                  is {mismatch.width} × {mismatch.height}. This one is {shot.width} × {shot.height}. Use
                  a new {checking ? 'check' : 'survey'} for a different frame.
                </Notice>
              ) : duplicate ? (
                <Notice tone="warn">
                  {items.some((i) => i.queued && i.digest === item.digest)
                    ? 'A copy of this photo is queued.'
                    : 'This photo already has an estimate.'}{' '}
                  It can only count once in a survey.
                </Notice>
              ) : null}
              {!locked ? repeatVisit('setup') : issue && !result ? repeatVisit('result') : null}
              <div className="setup-grid">
                <Editor
                  shopperButton={shopperButton}
                  media={shot}
                  source={'data:image/jpeg;base64,' + shot.image}
                  layout={layout}
                  setLayout={setLayout}
                  lockGrid={locked}
                  readOnly={!!result || !!item.queued || busy || !!mismatch || !!duplicate}
                  mode={locked ? 'head' : mode}
                  changeMode={(m) => {
                    if (checking && !reference && m === 'head' && (!namesOK || busy)) return
                    toggle(m)
                  }}
                  pick={result?.zone}
                  point={result?.point}
                />
                <div className="setup-side">
                  {!namesOK && (
                    <Notice tone="error">
                      Use plain text without hidden characters in the zone names under Shelf corners.
                    </Notice>
                  )}
                  {item.queued ? (
                    <div className="photo-outcome" role="status">
                      <h2>Added to batch</h2>
                      <p>
                        This marked photo is ready. Open the batch to download the guides and bring back
                        the answers together.
                      </p>
                      <button
                        className="text-btn"
                        onClick={() => {
                          update({ queued: undefined })
                          clear()
                          toggle('head')
                        }}
                      >
                        <Trash2 />
                        Remove from batch
                      </button>
                    </div>
                  ) : result ? (
                    <div className="photo-outcome" role="status" tabIndex={-1} ref={feedback}>
                      <span>
                        {result.model}
                        <small>{result.version}</small>
                      </span>
                      <h2>
                        {result.zone.length === 2 ? result.zone + ' · ' : ''}
                        {result.zone === 'off' ? 'Outside bay' : zoneName(layout, result.zone)}
                      </h2>
                      <p>{result.reason}</p>
                      {result.method === 'manual' ? (
                        <small>Imported result · unverified</small>
                      ) : (
                        <small>
                          Processed in {(result.elapsed_ms / 1000).toFixed(2)} s
                          {result.cost_usd != null
                            ? ' · $' + result.cost_usd.toFixed(4) + ' estimated'
                            : ''}
                        </small>
                      )}
                      {!conflict && (results.length === 1 || issue) && repeatVisit('result')}
                      {checking ? (
                        <p>First estimate kept. Open the camera check to review the intended target.</p>
                      ) : practice ? (
                        <PracticeEvidence practice={practice} layout={layout} zone={result.zone} />
                      ) : (
                        <p>
                          This photo counts once towards your survey. Remove its estimate to change the
                          head box.
                        </p>
                      )}
                      {!checking && (
                        <button
                          className="text-btn"
                          onClick={() =>
                            result.method === 'astra' ? askRemoval(true) : removeEstimate()
                          }
                        >
                          <Trash2 />
                          Remove estimate
                        </button>
                      )}
                    </div>
                  ) : (
                    !mismatch &&
                    !duplicate && (
                      <>
                        {!locked && mode === 'shelf' ? (
                          <>
                            <h3>Calibrate this shelf</h3>
                            {!practice && !source && (
                              <GridFile key={index} layout={clean} shot={shot} apply={setLayout} />
                            )}
                            {!practice && !checking && !hasDraft && (
                              <RepeatGrid
                                accept={(r) => {
                                  const p = r.period
                                  if (shot.width !== p.width || shot.height !== p.height)
                                    throw Error(
                                      'The earlier survey used ' +
                                        p.width +
                                        ' × ' +
                                        p.height +
                                        ' images. Choose the same camera and crop.',
                                    )
                                  setLayout(useGrid(r, layout))
                                  updatePeriod({ ...emptyPeriod(), view: p.view, display: p.display })
                                  enable(true)
                                  choose(portable ? 'manual' : r.method)
                                  setSource(r)
                                }}
                              />
                            )}
                            {checking ? (
                              <p>
                                Choose the grid used in the volunteer instructions. Enter all targets
                                before estimating any photo.
                              </p>
                            ) : practice ? (
                              <>
                                <p>
                                  Try either saved grid on the same synthetic photo. Each has its own
                                  recorded Astra answer.
                                </p>
                                <div className="switcher" role="group" aria-label="Practice grid">
                                  <button
                                    aria-pressed={layout.cols === 3 && sampleMarks(layout, practice)}
                                    onClick={() => setLayout(practice.layout)}
                                  >
                                    Six cells
                                  </button>
                                  <button
                                    aria-pressed={layout.cols === 1 && sampleMarks(layout, practice)}
                                    onClick={() => setLayout(rowPreset(practice))}
                                  >
                                    Two rows
                                  </button>
                                </div>
                                <button className="text-btn" onClick={() => setLayout(practice.layout)}>
                                  Restore sample marks
                                </button>
                              </>
                            ) : (
                              <p>
                                The first estimate or queued photo fixes the shelf and method for the
                                set. Use non-personal zone names.
                              </p>
                            )}
                            <GridFields layout={layout} setLayout={setLayout} />
                          </>
                        ) : (
                          <>
                            {portable || (practice && !catalog?.gaze) ? (
                              <h3>Import a JSON answer</h3>
                            ) : (
                              <label>
                                Estimator
                                <select
                                  value={method}
                                  disabled={locked || busy || hasDraft}
                                  onChange={(e) => {
                                    clear()
                                    choose(e.target.value as Method)
                                  }}
                                >
                                  <option value="gaze">Gaze-LLE · local</option>
                                  {!practice && <option value="astra">GPT-6.3 Astra · API</option>}
                                  <option value="manual">Import JSON</option>
                                </select>
                              </label>
                            )}
                            {method === 'gaze' && !catalog?.gaze ? (
                              <Notice tone="warn">
                                {catalog?.gaze_error ?? 'Install Gaze-LLE to run locally.'}
                              </Notice>
                            ) : null}
                            {method === 'astra' && (
                              <>
                                <p>
                                  One paid request sends this marked photo to OpenAI. Faces and text may
                                  be visible.
                                </p>
                                {!catalog?.astra && (
                                  <Notice tone="warn">
                                    Configure OPENAI_API_KEY on the local server and restart to use the
                                    API.
                                  </Notice>
                                )}
                              </>
                            )}
                            {method === 'manual' && !guide && (
                              <p>
                                {answer
                                  ? 'Your draft answer is here. Prepare the guide again to check it against this photo.'
                                  : practice
                                    ? 'Prepare the guide to try the example answer. This uses the saved choice when the marks match.'
                                    : batching
                                      ? 'Prepare one guide or add each checked photo to a batch. Download a ZIP and bring back several answers at once.'
                                      : 'Prepare a marked picture and prompt, then paste one JSON answer. Downloaded copies stay on your computer.'}
                              </p>
                            )}
                            {issue && (
                              <button className="text-btn" onClick={() => reveal(panel.current)}>
                                Review comparison issue
                              </button>
                            )}
                            {canSuggest && (
                              <button className="text-btn" disabled={busy || !namesOK} onClick={suggest}>
                                {phase === 'locate' ? (
                                  <>
                                    <Spinner /> Looking for a head…
                                  </>
                                ) : item.previousHead ? (
                                  <>
                                    <Undo2 /> Undo suggestion
                                  </>
                                ) : (
                                  <>
                                    <ScanFace /> Suggest head locally
                                  </>
                                )}
                              </button>
                            )}
                            {groupSize >= 2 && (
                              <button
                                className="btn review-group"
                                disabled={busy || !!issue || conflict || !namesOK}
                                onClick={() => reviewHeads(true)}
                              >
                                <LayoutGrid /> Review heads locally · {groupSize}
                              </button>
                            )}
                            {markStatus && <p role="status">{markStatus}</p>}
                            {(defaultBox || item.previousHead) && (
                              <BoxPreview shot={shot} suggested={item.previousHead && layout.head} />
                            )}
                            <label className="check">
                              <input
                                type="checkbox"
                                checked={confirmed}
                                disabled={busy || !!issue || conflict}
                                onChange={(e) => {
                                  confirm(e.target.checked)
                                  authorise(false)
                                }}
                              />
                              {defaultBox && !item.previousHead
                                ? `I checked this shelf. The default orange box already fits one shopper’s head in photo ${index + 1}.`
                                : 'I checked this shelf and the selected head.'}
                            </label>
                            {batching && !answer && (
                              <button className="btn" disabled={!canRequest} onClick={addToBatch}>
                                <PackagePlus />
                                Add to batch
                              </button>
                            )}
                            {method === 'astra' && catalog?.astra && (
                              <label className="check">
                                <input
                                  type="checkbox"
                                  checked={consent}
                                  disabled={busy || !!issue || conflict || !confirmed}
                                  onChange={(e) => authorise(e.target.checked)}
                                />
                                I have permission to send this photo to OpenAI and authorize one billed
                                request.
                              </label>
                            )}
                            {guide && (
                              <>
                                <a
                                  ref={guideLink}
                                  href={'data:image/png;base64,' + guide.guide}
                                  className="text-btn photo-guide-link"
                                  download={'survey-' + (index + 1) + '.png'}
                                >
                                  Download marked photo <Download />
                                </a>
                                <PhotoPrompt prompt={guide.prompt} />
                                {guide.sampleAnswer ? (
                                  <button
                                    className="text-btn"
                                    onClick={() => {
                                      update({ draft: guide.sampleAnswer })
                                      fail('')
                                    }}
                                  >
                                    Fill example answer <ArrowRight />
                                  </button>
                                ) : practice ? (
                                  <p>
                                    To try the saved choice, return to Shelf corners and restore the
                                    sample marks.
                                  </p>
                                ) : null}
                                <label>
                                  Photo answer
                                  <textarea
                                    disabled={busy}
                                    spellCheck={false}
                                    autoComplete="off"
                                    placeholder="Paste the JSON answer"
                                    rows={3}
                                    value={answer}
                                    maxLength={portable ? 2049 : 2048}
                                    onChange={(e) => {
                                      update({ draft: e.target.value })
                                      fail('')
                                    }}
                                  />
                                </label>
                                <p>
                                  {guide.sampleAnswer
                                    ? 'The example pairs the saved choice with the current check. No model is called.'
                                    : 'Give the marked photo and prompt only to a service approved for this image. Imported answers are unverified.'}
                                </p>
                              </>
                            )}
                          </>
                        )}
                      </>
                    )
                  )}
                </div>
              </div>
            </>
          )
        )}
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
          </Notice>
        )}
      </div>
      <div className="dialog-footer">
        {!results.length ? (
          queued ? null : (
            <button className="btn" disabled={busy} onClick={() => (dirty ? ask('restart') : restart())}>
              Choose files
            </button>
          )
        ) : (
          <button
            className={'btn ' + (next === -1 && !queued ? 'primary' : '')}
            disabled={busy || conflict}
            onClick={() => {
              fail('')
              summarize(true)
            }}
          >
            {checking ? 'Review check' : 'Review counts'}
          </button>
        )}
        {queued > 0 && (
          <button
            disabled={busy || conflict}
            className={'btn ' + (next === -1 ? 'primary' : '')}
            onClick={() => openBatch(true)}
          >
            Open batch · {queued}
          </button>
        )}
        {result || item.queued || mismatch || duplicate || (!busy && !shot) ? (
          next !== -1 &&
          next !== index && (
            <button className="btn primary" disabled={busy} onClick={advance}>
              Next unanalysed <ArrowRight />
            </button>
          )
        ) : !locked && mode === 'shelf' ? (
          <button
            className="btn primary"
            disabled={busy || !shot || (checking && !namesOK)}
            onClick={() => {
              toggle('head')
              reveal(shopperButton.current)
            }}
          >
            {checking ? 'Enter targets' : 'Mark shopper'} <ArrowRight />
          </button>
        ) : (
          <button
            className="btn primary"
            disabled={!canRequest || (!!guide && !answer.trim())}
            onClick={request}
          >
            {busy && phase !== 'locate' && <Spinner />}
            {method === 'gaze'
              ? 'Run locally'
              : method === 'astra'
                ? 'Send to Astra'
                : guide
                  ? 'Import answer'
                  : 'Prepare guide'}
          </button>
        )}
      </div>
    </Dialog>
  )
}
