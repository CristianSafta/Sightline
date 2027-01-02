import { useId, useRef, useState, type Ref, type ReactNode } from 'react'
import { ArrowRight, Check, ChevronLeft, ChevronRight, Copy, Download, Trash2 } from 'lucide-react'
import type { Layout, Catalog, Method } from './api'
import { Notice } from './kit'
import { OpenAIButton } from './OpenAISettings'
import { initial, GridFields } from './Calibration'
import { photoStatus, type PhotoItem, type PhotoResult, type Shot } from './photo'
import { RepeatGrid } from './Period'
import { type Comparable } from './comparison'
import { rowPreset, sampleMarks, type Guide, type Practice } from './browserPhoto'
import { GridFile } from './GridFile'
import { portable } from './portable'
import { clock, zoneName } from './utils'

export const defaultHead = initial().head

export function BoxPreview({ shot, suggested }: { shot: Shot; suggested?: Layout['head'] }) {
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

export function PhotoNavigation({
  items,
  index,
  busy,
  select,
  analysed,
}: {
  items: PhotoItem[]
  index: number
  busy: boolean
  select: (index: number) => void
  analysed: number
}) {
  return (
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
          const note = entry.result?.zone ?? (state !== 'pending' ? state : entry.draft ? 'draft' : '')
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
      <span>{items[index].file.name}</span>
      <b>
        {analysed} / {items.length} analysed
      </b>
    </div>
  )
}

export function PhotoOutcome({
  result,
  layout,
  feedback,
  checking,
  practice,
  children,
  remove,
}: {
  result: PhotoResult
  layout: Layout
  feedback: Ref<HTMLDivElement>
  checking: boolean
  practice?: Practice
  children: ReactNode
  remove: () => void
}) {
  return (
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
          {result.cost_usd != null ? ' · $' + result.cost_usd.toFixed(4) + ' estimated' : ''}
        </small>
      )}
      {children}
      {checking ? (
        <p>First estimate kept. Open the camera check to review the intended target.</p>
      ) : practice ? (
        <PracticeEvidence practice={practice} layout={layout} zone={result.zone} />
      ) : (
        <p>This photo counts once towards your survey. Remove its estimate to change the head box.</p>
      )}
      {!checking && (
        <button className="text-btn" onClick={remove}>
          <Trash2 />
          Remove estimate
        </button>
      )}
    </div>
  )
}

export function PhotoGuide({
  guide,
  guideLink,
  index,
  practice,
  busy,
  answer,
  edit,
}: {
  guide: Guide
  guideLink: Ref<HTMLAnchorElement>
  index: number
  practice?: Practice
  busy: boolean
  answer: string
  edit: (text: string) => void
}) {
  return (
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
        <button className="text-btn" onClick={() => edit(guide.sampleAnswer!)}>
          Fill example answer <ArrowRight />
        </button>
      ) : practice ? (
        <p>To try the saved choice, return to Shelf corners and restore the sample marks.</p>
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
          onChange={(e) => edit(e.target.value)}
        />
      </label>
      <p>
        {guide.sampleAnswer
          ? 'The example pairs the saved choice with the current check. No model is called.'
          : 'Give the marked photo and prompt only to a service approved for this image. Imported answers are unverified.'}
      </p>
    </>
  )
}

export function PhotoShelf({
  layout,
  clean,
  shot,
  index,
  setLayout,
  practice,
  checking,
  allowGridImport,
  repeat,
}: {
  layout: Layout
  clean: Layout
  shot: Shot
  index: number
  setLayout: (next: Layout) => void
  practice?: Practice
  checking: boolean
  allowGridImport: boolean
  repeat?: (report: Comparable) => void
}) {
  return (
    <>
      <h3>Calibrate this shelf</h3>
      {allowGridImport && <GridFile key={index} layout={clean} shot={shot} apply={setLayout} />}
      {repeat && <RepeatGrid accept={repeat} />}
      {checking ? (
        <p>
          Choose the grid used in the volunteer instructions. Enter all targets before estimating any
          photo.
        </p>
      ) : practice ? (
        <>
          <p>
            Try either saved grid on the same synthetic photo. Each has its own recorded Astra answer.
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
          The first estimate or queued photo fixes the shelf and method for the set. Use non-personal
          zone names.
        </p>
      )}
      <GridFields layout={layout} setLayout={setLayout} />
    </>
  )
}

export function PhotoEstimator({
  method,
  choose,
  catalog,
  disabled,
  practice,
  guide,
  answer,
  batching,
}: {
  method: Method
  choose: (method: Method) => void
  catalog: Catalog | null
  disabled: boolean
  practice?: Practice
  guide?: Guide
  answer: string
  batching: boolean
}) {
  return (
    <>
      {portable || (practice && !catalog?.gaze) ? (
        <h3>Import a JSON answer</h3>
      ) : (
        <label>
          Estimator
          <select value={method} disabled={disabled} onChange={(e) => choose(e.target.value as Method)}>
            <option value="gaze">Gaze-LLE · local</option>
            {!practice && <option value="astra">GPT-6.3 Astra · API</option>}
            <option value="manual">Import JSON</option>
          </select>
        </label>
      )}
      {method === 'gaze' && !catalog?.gaze ? (
        <Notice tone="warn">{catalog?.gaze_error ?? 'Install Gaze-LLE to run locally.'}</Notice>
      ) : null}
      {method === 'astra' && (
        <>
          <p>One paid request sends this marked photo to OpenAI. Faces and text may be visible.</p>
          {!catalog?.astra && (
            <Notice tone="warn">
              <OpenAIButton /> to analyze this photo.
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
    </>
  )
}
