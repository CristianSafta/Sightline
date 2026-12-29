import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Check, Download, RotateCcw, Trash2 } from 'lucide-react'
import { explain } from './api'
import { Confirm, Notice, Spinner } from './kit'
import { LocalImage, reveal } from './clipMedia'
import { downloadJson } from './portable'
import { useDraftGuard } from './useDraftGuard'
import { TrackPlayer } from './TrackPlayer'
import { replay, type ClipExample } from './clipReplay'
import type { TrackSession } from './trackVideo'
import { boxStyle, cropFor, strategies, strategyNames, type Box, type Strategy } from './trackView'
import {
  importReview,
  packetArchive,
  preparePackets,
  productReplies,
  reviewCounts,
  type Packets,
  type ProductPacket,
  type Replies,
} from './trackPacket'

type Props = {
  example: ClipExample | null
  session: TrackSession
  detail: Box
  reset: () => void
  reselect: () => void
}
type ReviewProps = { example: ClipExample | null; guide: ProductPacket; warn: (text: string) => void }

function PacketPreview({ example, guide, warn }: ReviewProps) {
  const original = replay(example, guide)
  const [zoom, select] = useState<number | null>(null)
  const large = useRef<HTMLDivElement>(null)
  const origin = useRef<HTMLButtonElement | null>(null)
  useEffect(() => {
    if (zoom !== null) {
      large.current?.querySelector('button')?.focus({ preventScroll: true })
      reveal(large.current)
    } else if (origin.current) {
      origin.current.focus({ preventScroll: true })
      reveal(origin.current)
      origin.current = null
    }
  }, [zoom])
  const [consent, set] = useState(false)
  const [ready, loaded] = useState(0)
  const [failed, fail] = useState<number | null>(null)
  const [saving, save] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  const download = async () => {
    if (!consent || ready !== 31 || saving) return
    const run = new AbortController()
    active.current = run
    save(true)
    warn('')
    try {
      const bytes = await packetArchive(guide)
      if (run.signal.aborted) return
      const url = URL.createObjectURL(new Blob([new Uint8Array(bytes)], { type: 'application/zip' }))
      const a = document.createElement('a')
      a.href = url
      a.download = 'Sightline-pictures-' + guide.check + '.zip'
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 5000)
    } catch (e) {
      if (!run.signal.aborted) warn(explain(e))
    } finally {
      if (!run.signal.aborted) save(false)
    }
  }
  return (
    <section className="panel track-clean">
      <div className="act-row">
        <div>
          <h2>Inspect the five crops</h2>
          <p>
            {guide.area.w} × {guide.area.h} px each · Choose a picture for a larger view.
          </p>
        </div>
        <span className="mono">{guide.check}</span>
      </div>
      <div className="track-thumbs">
        {guide.tiles.map(({ png }, i) => (
          <button
            key={i}
            aria-label={'Enlarge crop ' + (i + 1)}
            aria-pressed={zoom === i}
            onClick={(e) => {
              origin.current = e.currentTarget
              select(zoom === i ? null : i)
            }}
          >
            <LocalImage
              png={png}
              alt={'Review picture ' + (i + 1)}
              onReady={() => loaded((current) => current | (1 << i))}
              onFailure={() => {
                active.current?.abort()
                save(false)
                fail(i + 1)
                set(false)
                loaded((current) => current & ~(1 << i))
              }}
            />
            <span>
              Picture {i + 1}
              {original?.cited === i + 1 ? <b> · Astra pick</b> : null}
            </span>
          </button>
        ))}
      </div>
      {failed !== null && (
        <Notice tone="error">
          Could not show picture {failed}. Go back to the track and prepare the crops again.
        </Notice>
      )}
      {zoom !== null && (
        <div ref={large} className="track-enlarge">
          <LocalImage png={guide.tiles[zoom].png} alt={'Enlarged picture ' + (zoom + 1)} />
          <button className="btn small" onClick={() => select(null)}>
            Close enlargement
          </button>
        </div>
      )}
      {new Set(guide.tiles.map((t) => t.digest)).size < 5 && (
        <Notice tone="warn">
          Some samples have identical pixels. Different capture times can show the same view.
        </Notice>
      )}
      {original ? (
        <section className="track-result" aria-label="Recorded Astra reply">
          <div>
            <h3>Recorded Astra reply</h3>
            <strong>{productReplies[original.choice]}</strong>
            <p>
              {example === 'cycle'
                ? original.cited
                  ? 'Compare the can with the upper shelf edge. Even spacing skips the return.'
                  : 'Here the can looks seated each time. Choose Track the label to see what happened between pictures.'
                : example === 'AA'
                  ? 'The middle picture shows the can out of its opening. Both selections caught the return.'
                  : 'Use the shelf edge to compare the first and last pictures. Both selections show the new position.'}
            </p>
          </div>
          <details>
            <summary>How this was checked</summary>
            <p>
              GPT-6.3 Astra in Codex read only these five images and the instructions below. Their
              contents match the saved set exactly. No live model ran. Manual imports stay separate.
            </p>
            <code>{original.raw}</code>
          </details>
        </section>
      ) : (
        example && (
          <p className="tiny">
            No exact match to the saved Astra set. The box, selected samples or browser image encoding
            may differ.
          </p>
        )
      )}
      <details>
        <summary>Read the instructions</summary>
        <pre>{guide.prompt}</pre>
      </details>
      <div className="track-share">
        <div>
          <label>
            <input
              type="checkbox"
              disabled={ready !== 31 || failed !== null}
              checked={consent}
              onChange={(e) => {
                if (!e.currentTarget.checked) {
                  active.current?.abort()
                  save(false)
                }
                set(e.currentTarget.checked)
              }}
            />
            I checked all five pictures and have permission to export them.
          </label>
          <p>
            The ZIP contains five PNGs and a prompt. Crops can show people, reflections and text. No
            audio, marker, source filename or times are included.
          </p>
        </div>
        <button
          className="btn primary"
          disabled={!consent || ready !== 31 || saving}
          onClick={() => void download()}
        >
          {saving ? <Spinner /> : <Download />}Download picture ZIP
        </button>
      </div>
    </section>
  )
}

function CropControl({
  session,
  area,
  pad,
  adjust,
  prepare,
  busy,
}: {
  session: TrackSession
  area: Box
  pad: number
  adjust: (n: number) => void
  prepare: () => void
  busy: boolean
}) {
  const limit = Math.max(session.width, session.height)
  return (
    <section className="panel track-area">
      <div
        className="track-image"
        style={{
          aspectRatio: session.width + '/' + session.height,
          maxWidth: Math.round((218 * session.width) / session.height) + 'px',
        }}
      >
        <LocalImage
          png={session.samples[0].sharp ?? session.samples[0].png}
          alt="Fixed crop boundary in the first frame."
        />
        <span className="track-box" style={boxStyle(session, area)} />
      </div>
      <div>
        <h2>Prepare an optional review</h2>
        <p>
          Keep the shelf edges and the whole movement in view. Both selections use this fixed area around
          all matches. The product could leave it during a gap.
        </p>
        <label>
          Extra space · {pad} analysis px{' '}
          <input
            type="range"
            min="0"
            max={limit}
            value={pad}
            aria-label="Crop padding"
            onChange={(e) => adjust(e.currentTarget.valueAsNumber)}
            disabled={busy}
          />
        </label>
        <div className="act-row">
          <button className="btn primary" onClick={prepare} disabled={busy}>
            {busy ? <Spinner /> : <ArrowRight />}Inspect crops
          </button>
          <span className="tiny">
            {area.w * (session.renderScale ?? 1)} × {area.h * (session.renderScale ?? 1)} px · Nothing
            sent
          </span>
        </div>
      </div>
    </section>
  )
}

export function TrackWorkspace({ example, session, detail, reset, reselect }: Props) {
  const [mode, choose] = useState<Strategy>('motion')
  const [pad, setPad] = useState(Math.round(Math.min(session.width, session.height) * 0.16))
  const [packets, store] = useState<Packets | null>(null)
  const [busy, wait] = useState(false)
  const [replies, record] = useState<Replies>({})
  const [drafts, edit] = useState<Partial<Record<Strategy, string>>>({})
  const [error, warn] = useState('')
  const [saved, setSaved] = useState(false)
  const [discard, ask] = useState<{ fn: () => void; single?: boolean } | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const review = useRef<HTMLHeadingElement>(null)
  const active = useRef<AbortController | null>(null)
  const hasDraft = Object.values(drafts).some((v) => v.trim() !== '')
  const dirty = Object.keys(replies).length > 0 || hasDraft
  const confirm = (fn: () => void) => (dirty ? ask({ fn }) : fn())
  useDraftGuard(dirty, (fn) => ask({ fn }))
  useEffect(() => () => active.current?.abort(), [])
  useEffect(() => {
    if (!packets) return
    review.current?.focus({ preventScroll: true })
    review.current?.scrollIntoView({ block: 'start' })
  }, [packets])
  const area = cropFor(session, detail, pad)
  const current = packets?.[mode]
  const answer = replies[mode]
  const change = (id: Strategy) => {
    warn('')
    choose(id)
  }
  const goBack = () => {
    active.current?.abort()
    store(null)
    edit({})
    record({})
    warn('')
    setSaved(false)
    heading.current?.focus({ preventScroll: true })
    heading.current?.scrollIntoView({ block: 'start' })
  }
  const prepare = async () => {
    const run = new AbortController()
    active.current = run
    wait(true)
    warn('')
    try {
      const views = await preparePackets(session, detail, area, run.signal)
      if (!run.signal.aborted) store(views)
    } catch (e) {
      if (!run.signal.aborted) warn(explain(e))
    } finally {
      if (!run.signal.aborted) wait(false)
    }
  }
  const accept = () => {
    if (!current || answer) return
    warn('')
    try {
      record({ ...replies, [mode]: importReview(current, drafts[mode] ?? '') })
      edit({ ...drafts, [mode]: '' })
      setSaved(false)
    } catch (e) {
      warn(explain(e))
    }
  }
  const remove = () => {
    const next = { ...replies }
    delete next[mode]
    record(next)
    setSaved(false)
    warn('')
  }
  return (
    <>
      <div className="act-row track-review-heading">
        {packets ? (
          <h2 tabIndex={-1} ref={review}>
            Compare two five-picture sets
          </h2>
        ) : (
          <h2 tabIndex={-1} ref={heading}>
            Review the print track
          </h2>
        )}
        <div className="inline">
          {packets ? (
            <button className="btn small" onClick={() => confirm(goBack)}>
              <ArrowLeft />
              Back to track
            </button>
          ) : (
            <button className="btn small" onClick={reselect}>
              <RotateCcw />
              Change detail
            </button>
          )}
          <button className="btn small" onClick={() => confirm(reset)}>
            <Trash2 />
            Clear video
          </button>
        </div>
      </div>
      {!current || !packets ? (
        <>
          <TrackPlayer session={session} detail={detail} mode={mode} setMode={change} />
          <CropControl
            session={session}
            area={area}
            pad={pad}
            adjust={setPad}
            prepare={() => void prepare()}
            busy={busy}
          />
          {error && (
            <Notice tone="error" bringIntoView>
              {error}
            </Notice>
          )}
        </>
      ) : (
        <>
          <div className="act-row">
            <div className="act-segments" role="group" aria-label="Review pictures">
              {strategies.map((id) => (
                <button key={id} aria-pressed={mode === id} onClick={() => change(id)}>
                  {strategyNames[id]}
                </button>
              ))}
            </div>
            <p className="tiny">
              {reviewCounts(session, replies).shared_samples} of 5 samples shared · Keep both sets
              separate when asking a reader.
            </p>
          </div>
          <PacketPreview key={current.check} example={example} guide={current} warn={warn} />
          <div className="track-pair">
            <section className="panel lab-packet">
              <h2>Import a reply</h2>
              <p>
                You can give the ZIP to an authorised reader. Ask them to follow read.txt and return one
                JSON reply.
              </p>
              {answer ? (
                <>
                  <div className="lab-result" role="status">
                    <strong>{productReplies[answer]}</strong>
                    <p>Unverified reply · {strategyNames[mode]}</p>
                  </div>
                  <button className="text-btn" onClick={() => ask({ fn: remove, single: true })}>
                    Remove reply
                  </button>
                </>
              ) : (
                <>
                  <textarea
                    spellCheck={false}
                    autoComplete="off"
                    aria-label="Product reader reply"
                    placeholder="Paste the reply with check and choice"
                    value={drafts[mode] ?? ''}
                    onChange={(e) => {
                      warn('')
                      edit({ ...drafts, [mode]: e.currentTarget.value })
                    }}
                  />
                  <button className="btn" disabled={!drafts[mode]?.trim()} onClick={accept}>
                    Check and import reply
                  </button>
                </>
              )}
              {error && (
                <Notice tone="error" bringIntoView>
                  {error}
                </Notice>
              )}
            </section>
            <aside className="panel lab-record">
              <h2>{Object.keys(replies).length} of 2 manual replies</h2>
              <div className="lab-reads">
                {strategies.map((id) => (
                  <button key={id} onClick={() => change(id)} aria-pressed={mode === id}>
                    <span>{strategyNames[id]}</span>
                    <b>
                      {replies[id] ? (
                        <>
                          <Check />
                          {productReplies[replies[id]]}
                        </>
                      ) : (
                        'No import'
                      )}
                    </b>
                  </button>
                ))}
              </div>
              <p>
                The check links a reply to these crops. It cannot verify the reader or the answer. The
                export keeps match counts and choices only.
              </p>
              <button
                className="btn"
                onClick={() => {
                  downloadJson(reviewCounts(session, replies), 'Sightline-print-counts.json')
                  setSaved(true)
                }}
              >
                <Download />
                Save counts JSON
              </button>
            </aside>
          </div>
        </>
      )}
      {discard && (
        <Confirm
          title={
            discard.single
              ? 'Remove this reply?'
              : saved && !hasDraft
                ? 'Discard local replies?'
                : 'Discard unsaved replies?'
          }
          action="Discard"
          explain={
            discard.single
              ? 'This removes the selected reply from the tab. Files already downloaded remain on your device.'
              : hasDraft
                ? 'Unfinished text is missing from the counts file. Discarding will remove it and the replies from this tab.'
                : saved
                  ? 'Check that the counts file was saved. Discarding removes the local replies from this tab.'
                  : 'This removes local replies from the tab. Saved files stay on your device.'
          }
          onClose={() => ask(null)}
          onAccept={async () => {
            ask(null)
            discard.fn()
          }}
        />
      )}
    </>
  )
}
