import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Check, Film, FolderOpen, Maximize2, ShieldCheck } from 'lucide-react'
import study from '../docs/customer.json'
import { explain } from './api'
import { LocalImage } from './clipMedia'
import { movieFor } from './customer'
import { Notice, Spinner } from './kit'
import { VisitDetail } from './VisitDetail'
import { VisitPackets } from './VisitPackets'
import { items, looks, reaches, replaceFirstLook, type Visit, type VisitDraft } from './visitReport'
import { verifiedVisitPart, readLookReply, type VerifiedPart } from './visitReview'
import { ReadHand } from './ReadHand'
import './visitRecheck.css'

type Props = {
  data: VisitDraft
  close: () => void
  replace: (draft: VisitDraft) => void
}

function ReadOpening({ data, opening, close, replace }: Props & { opening: VerifiedPart }) {
  const { prior, packet, reader } = opening
  const frame = packet.images[0]
  const [visible, show] = useState(false)
  const [failed, failedImage] = useState(false)
  const [zoom, enlarge] = useState(false)
  const [manual, choose] = useState<Visit['look']>()
  const [reply, paste] = useState('')
  const [decision, commit] = useState<Visit['look']>()
  const [error, fail] = useState('')
  const heading = useRef<HTMLHeadingElement>(null)
  const ready = visible && !failed
  const changed = decision !== undefined && decision !== prior.answer.look

  useLayoutEffect(() => {
    heading.current?.focus({ preventScroll: !decision })
    if (!decision) document.querySelector('.vw-main')?.scrollIntoView({ block: 'start' })
  }, [decision])

  function compare() {
    if (!ready || decision) return
    fail('')
    try {
      commit(reader === 'operator' ? manual : readLookReply(packet, reply))
    } catch (e) {
      fail(explain(e))
    }
  }
  function apply() {
    if (!decision || !changed || !ready) return
    try {
      replace(replaceFirstLook(data, opening.key, prior, reader, decision))
    } catch (e) {
      fail(explain(e))
    }
  }

  return (
    <div className="sh-grid vw-final">
      <article className="sh-sheet vw-card">
        <div className="vw-preview">
          <LocalImage
            png={frame.png}
            alt="Opening picture for recheck"
            onReady={() => show(true)}
            onFailure={() => failedImage(true)}
          />
        </div>
        <div className="sh-line vw-read">
          <span className="vw-green">
            <ShieldCheck /> Five pictures verified
          </span>
          <button className="text-btn" disabled={!ready} onClick={() => enlarge(true)}>
            <Maximize2 /> Enlarge opening
          </button>
        </div>
        {zoom && <VisitDetail png={frame.png} close={() => enlarge(false)} />}
      </article>
      <aside className="sh-sheet vw-instructions">
        <div className="sh-kicker">Recheck · {reader === 'operator' ? 'Manual' : 'Import'}</div>
        <h2 ref={heading} tabIndex={-1}>
          {decision ? (changed ? 'The two looks differ' : 'The two looks agree') : 'First look only'}
        </h2>
        {decision ? (
          <>
            <div className="vw-recheck-pair">
              <div>
                <small>Counted look</small>
                <b>{looks[prior.answer.look]}</b>
              </div>
              <ArrowRight />
              <div>
                <small>New reading</small>
                <b>{looks[decision]}</b>
              </div>
            </div>
            <p>
              The later reach ({reaches[prior.answer.reach].toLowerCase()}) and item state (
              {items[prior.answer.item].toLowerCase()}) stay as counted.
            </p>
            {changed ? (
              <p>
                Replacing the first look changes this one visit. The number of visits stays the same.
              </p>
            ) : (
              <p>The draft needs no change.</p>
            )}
          </>
        ) : reader === 'operator' ? (
          <>
            <p>
              Which row does the shopper appear to be looking at in this picture? A marks the upper
              opening and B marks the lower one. Choose Unclear if the view is inconclusive.
            </p>
            <div className="vw-choice-list">
              <fieldset disabled={!ready}>
                <legend>First apparent look</legend>
                <div>
                  {Object.entries(looks).map(([code, label]) => (
                    <button
                      key={code}
                      aria-pressed={manual === code}
                      onClick={() => choose(code as Visit['look'])}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </fieldset>
            </div>
            <small>You may remember this clip. A second reading here is still your own.</small>
          </>
        ) : (
          <>
            <p>
              Give a fresh reader only this Look ZIP. It contains the opening picture and a new check
              code. Earlier replies won’t match. The code cannot verify who answered.
            </p>
            <VisitPackets packets={[packet]} ready={ready} fail={fail} />
            <label className="vw-answer-field">
              New look reply
              <textarea
                autoComplete="off"
                spellCheck={false}
                disabled={!ready}
                rows={2}
                placeholder="Paste the new JSON reply"
                value={reply}
                onChange={(e) => {
                  paste(e.target.value)
                  fail('')
                }}
              />
            </label>
          </>
        )}
        {failed && <Notice tone="error">The opening picture could not load. No counts changed.</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        {!decision && (
          <button
            className="btn primary"
            disabled={!ready || (reader === 'operator' ? !manual : !reply.trim())}
            onClick={compare}
          >
            Compare with counted look <ArrowRight />
          </button>
        )}
        {changed && (
          <button className="btn primary" disabled={!ready} onClick={(e) => e.detail <= 1 && apply()}>
            Replace first look <Check />
          </button>
        )}
        <button className="text-btn" onClick={close}>
          <ArrowLeft />{' '}
          {decision ? (changed ? 'Keep counted look' : 'Back to counts') : 'Cancel recheck'}
        </button>
      </aside>
    </div>
  )
}

export function VisitRecheck(props: Props & { part: 'look' | 'hand' }) {
  const { data, close, part } = props
  const examples = [...(data.seen?.values() ?? [])].flatMap(({ receipt }) =>
    receipt?.source === 'sample' ? [receipt.example] : [],
  )
  const [example, select] = useState(examples[0])
  const [reading, display] = useState<VerifiedPart>()
  const images = part === 'look' ? 'the opening picture' : 'pictures 2–5'
  const [busy, setBusy] = useState(false)
  const [error, fail] = useState('')
  const file = useRef<HTMLInputElement>(null)
  const run = useRef<AbortController | null>(null)

  async function open(local?: File) {
    if (run.current) return
    const task = new AbortController()
    run.current = task
    setBusy(true)
    fail('')
    try {
      const clip = local ?? (await movieFor(study.episodes[example], task.signal))
      const next = await verifiedVisitPart(data, clip, task.signal, part, local ? undefined : example)
      if (!task.signal.aborted) display(next)
    } catch (e) {
      if (!task.signal.aborted) fail(explain(e))
    } finally {
      if (run.current === task) {
        run.current = null
        setBusy(false)
      }
    }
  }
  function stop() {
    run.current?.abort()
    run.current = null
  }
  useEffect(() => {
    if (examples.length === 1) void open()
    return stop
  }, [])

  if (reading)
    return part === 'look' ? (
      <ReadOpening {...props} opening={reading} />
    ) : (
      <ReadHand {...props} reading={reading} />
    )
  return (
    <article className="sh-sheet vw-instructions vw-reopen">
      <div className="sh-kicker">Recheck · {part === 'look' ? 'First look' : 'Hand and product'}</div>
      {busy ? (
        <div className="inline" role="status">
          <Spinner /> Verifying the five original pictures…
        </div>
      ) : data.source === 'local' ? (
        <>
          <h2>Choose the original clip</h2>
          <p>
            Open any clip you counted in this report. This tab will match the file contents, restore your
            two marks and show only {images}.
          </p>
          <input
            ref={file}
            type="file"
            hidden
            aria-label="Original visit file"
            accept="video/mp4,video/webm,.mp4,.webm"
            onChange={(e) => {
              const local = e.target.files?.[0]
              e.target.value = ''
              if (local) void open(local)
            }}
          />
          <button className="btn primary" autoFocus onClick={() => file.current?.click()}>
            <FolderOpen /> Choose original clip
          </button>
        </>
      ) : (
        <>
          <h2>Which visit do you want to recheck?</h2>
          <p>Visits appear in the order you counted them. You’ll see only {images}.</p>
          <select
            autoFocus
            aria-label="Counted example"
            value={example}
            onChange={(e) => select(Number(e.target.value))}
          >
            {examples.map((n, i) => (
              <option key={n} value={n}>
                Visit {i + 1} · Practice visit {n + 1}
              </option>
            ))}
          </select>
          <button className="btn primary" onClick={() => void open()}>
            <Film /> Open counted example
          </button>
        </>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      <button
        className="text-btn"
        onClick={() => {
          stop()
          close()
        }}
      >
        <ArrowLeft /> Cancel recheck
      </button>
    </article>
  )
}
