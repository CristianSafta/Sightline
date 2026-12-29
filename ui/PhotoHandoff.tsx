import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Download, FileUp, PackageCheck, ShieldCheck } from 'lucide-react'
import { explain, type Layout } from './api'
import type { PhotoItem } from './photo'
import { zoneName } from './utils'
import { photoCount } from './PhotoReports'
import { Dialog, Notice, Spinner, reveal } from './kit'
import { matchReplies, readReplyFiles, PER_ZIP, type Reply } from './handoff'
import { applyReplies, approvedPhotos, archiveGuides } from './photoBatch'
import './handoff.css'

type Props = {
  grid: Layout
  items: PhotoItem[]
  close: () => void
  clear: () => void
  accept: (updated: PhotoItem[]) => void
  practice?: string[]
}

const tag = (index: number) => 'p' + String(index + 1).padStart(3, '0')
function download(blob: Blob, first: number, last: number) {
  const a = document.createElement('a')
  a.download = 'sightline-guides-' + tag(first) + (first !== last ? '-' + tag(last) : '') + '.zip'
  a.href = URL.createObjectURL(blob)
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 60000)
}
function describe(layout: Layout, choice: string) {
  const zone = choice.split('.')[0]
  if (zone === 'off') return 'Outside bay'
  return (zone.length === 2 ? zone + ' · ' : '') + zoneName(layout, zone)
}

export function PhotoHandoff({ grid, items, close, clear, accept, practice }: Props) {
  const checked = approvedPhotos(items)
  const all = [...checked.values()]
  const groups = Array.from({ length: Math.ceil(all.length / PER_ZIP) }, (_, n) =>
    all.slice(PER_ZIP * n, PER_ZIP * (n + 1)),
  )
  const [part, setPart] = useState(0)
  const current = groups[part]
  const [text, write] = useState('')
  const [message, say] = useState('')
  const [error, fail] = useState('')
  const [replies, preview] = useState<Reply[]>([])
  const [job, show] = useState('')
  const [ask, confirm] = useState<'clear' | 'close' | null>(null)
  const operation = useRef<AbortController | null>(null)
  const result = useRef<HTMLDivElement>(null)
  const pending = !!job
  const remaining = all.length - replies.length
  useEffect(() => () => operation.current?.abort(), [])
  useEffect(() => {
    if (replies.length) reveal(result.current)
  }, [replies])
  const reset = () => {
    say('')
    fail('')
    confirm(null)
  }
  function back() {
    if (operation.current) {
      operation.current.abort()
      return
    }
    if (text.trim()) confirm('close')
    else close()
  }
  async function execute(action: (ctrl: AbortController) => Promise<void>) {
    if (operation.current) return
    reset()
    const ctrl = new AbortController()
    operation.current = ctrl
    try {
      await action(ctrl)
    } catch (e) {
      if (ctrl.signal.aborted) say('Stopped. Your batch is unchanged.')
      else fail(explain(e))
    } finally {
      show('')
      operation.current = null
    }
  }
  const requestArchive = () =>
    execute(async ({ signal }) => {
      const progress = (n: number) => show('Preparing ' + n + ' of ' + current.length + '…')
      progress(0)
      const file = await archiveGuides({ items, grid, signal, progress }, current)
      signal.throwIfAborted()
      download(file, current[0], current.at(-1)!)
      say(
        'Download requested for ' +
          photoCount(current.length) +
          '. Keep this tab open to import the replies.',
      )
    })
  const check = (value: string) => {
    reset()
    write(value)
    preview([])
    try {
      preview(matchReplies(value, checked, grid))
    } catch (e) {
      fail(explain(e))
    }
  }
  const openFiles = (files: File[]) =>
    execute(async ({ signal }) => {
      show('Reading replies…')
      preview([])
      const value = await readReplyFiles(files)
      signal.throwIfAborted()
      check(value)
    })
  const importAll = () =>
    execute(async ({ signal }) => {
      const progress = (n: number) => show('Checking photo ' + n + ' of ' + replies.length + '…')
      progress(0)
      const updated = await applyReplies({ items, grid, signal, progress }, replies)
      signal.throwIfAborted()
      accept(updated)
    })
  return (
    <Dialog
      title={practice ? 'Astra QR batch' : 'Photo batch'}
      close={ask ? () => confirm(null) : back}
      className="batch-dialog"
    >
      {ask ? (
        <>
          <div className="dialog-body stack-gap">
            <h2>
              {ask === 'close'
                ? 'Discard the replies in this window?'
                : 'Remove every photo from this batch?'}
            </h2>
            <p>
              {ask === 'close'
                ? 'The marked photos will stay queued. Save a separate copy of any replies you want to keep.'
                : 'Your head boxes and imported estimates stay in the survey. Unimported replies in this window will be lost. Downloaded files stay on disk.'}
            </p>
          </div>
          <div className="dialog-footer">
            <button className="btn" onClick={() => confirm(null)}>
              Keep editing
            </button>
            <button className="btn danger" onClick={ask === 'close' ? close : clear}>
              {ask === 'close' ? 'Discard replies' : 'Remove all from batch'}
            </button>
          </div>
        </>
      ) : (
        <>
          <div className="dialog-body stack-gap">
            <section className="batch-step">
              <header>
                <span>1</span>
                <h3>
                  {photoCount(all.length)} {practice ? '· Synthetic example' : 'ready for review'}
                </h3>
                {!practice && (
                  <button className="text-btn" disabled={pending} onClick={() => confirm('clear')}>
                    Clear batch
                  </button>
                )}
              </header>
              {practice ? (
                <p>
                  This replay always uses the two-row Astra study. Auki QR Lab located the shelf corners
                  and a local detector marked each head.
                </p>
              ) : (
                <>
                  <p>
                    Each folder contains one marked photo and its own prompt. Give one folder at a time
                    to a vision model approved for these pictures. Keep this survey open.
                  </p>
                  <div className="batch-local">
                    <ShieldCheck />
                    <span>
                      Sightline sends nothing to a model. The ZIP can show faces and text. Share only
                      with permission and remove local copies when finished.
                    </span>
                  </div>
                </>
              )}
              <div className="batch-files">
                {groups.length > 1 && (
                  <label>
                    Download group
                    <select
                      disabled={pending}
                      value={part}
                      onChange={(e) => {
                        setPart(Number(e.target.value))
                        reset()
                      }}
                    >
                      {groups.map((g, n) => (
                        <option key={n} value={n}>
                          {n + 1} of {groups.length} · {photoCount(g.length)} · {tag(g[0])}–
                          {tag(g.at(-1)!)}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <button className="btn" disabled={pending} onClick={requestArchive}>
                  <Download />
                  Download guides ZIP
                </button>
                <span>
                  {tag(current[0])}
                  {current.length > 1 && ' – ' + tag(current.at(-1)!)}
                </span>
              </div>
              {message && <small role="status">{message}</small>}
            </section>
            <section className="batch-step">
              <header>
                <span>2</span>
                <h3>Match the replies</h3>
                <label className={'text-btn batch-upload' + (pending ? ' disabled' : '')}>
                  <FileUp />
                  Open replies
                  <input
                    type="file"
                    multiple
                    accept=".jsonl,.json"
                    aria-label="Open replies"
                    disabled={pending}
                    onChange={(e) => {
                      const files = Array.from(e.currentTarget.files ?? [])
                      e.currentTarget.value = ''
                      if (files.length) void openFiles(files)
                    }}
                  />
                </label>
              </header>
              {practice && (
                <div className="batch-example">
                  <p>
                    Replay the original Astra choices in reverse order with the current checks. No model
                    call or upload.
                  </p>
                  <button
                    className="btn"
                    disabled={pending || !!text.trim()}
                    onClick={() =>
                      check(
                        [...checked]
                          .reverse()
                          .map(([check, i]) => JSON.stringify({ check, choice: practice[i] }))
                          .join('\n'),
                      )
                    }
                  >
                    Load saved replies <ArrowRight />
                  </button>
                </div>
              )}
              {!practice && (
                <p>
                  Open individual JSON files, one JSONL file, or paste one JSON object per line. Replies
                  can be in any order. The check links each answer to the marked photo.
                </p>
              )}
              <textarea
                aria-label="Batch replies"
                spellCheck={false}
                autoComplete="off"
                rows={3}
                maxLength={262145}
                disabled={pending}
                value={text}
                placeholder='{"check":"…","choice":"A1.head"}'
                onChange={(e) => {
                  reset()
                  preview([])
                  write(e.currentTarget.value)
                }}
              />
              {replies.length > 0 && (
                <div className="batch-preview" tabIndex={-1} ref={result}>
                  <div>
                    <PackageCheck />
                    <b>
                      {replies.length} of {all.length} matched
                    </b>
                    <span>Unverified source</span>
                  </div>
                  <p>
                    Each check links a reply to a photo. Anyone with the guide can supply the answer.
                  </p>
                  <ul aria-label="Matched replies">
                    {replies.map((r) => (
                      <li key={r.index}>
                        <span>{tag(r.index)}</span>
                        <b>{describe(grid, r.choice)}</b>
                        <code>{r.choice}</code>
                      </li>
                    ))}
                  </ul>
                  {remaining > 0 && <small>{photoCount(remaining)} will stay queued for later.</small>}
                </div>
              )}
            </section>
            {error && (
              <Notice tone="error" bringIntoView>
                {error} No answers were imported.
              </Notice>
            )}
            {pending && (
              <div role="status">
                <Spinner label={job} />
              </div>
            )}
          </div>
          <div className="dialog-footer">
            <button className="btn" onClick={back}>
              {pending ? 'Stop' : practice ? 'Back to example' : 'Back to photos'}
            </button>
            {replies.length > 0 ? (
              <button className="btn primary" onClick={importAll} disabled={pending}>
                Import {replies.length} {replies.length === 1 ? 'answer' : 'answers'} <ArrowRight />
              </button>
            ) : (
              <button
                className="btn primary"
                disabled={pending || !text.trim()}
                onClick={() => check(text)}
              >
                Check replies <ArrowRight />
              </button>
            )}
          </div>
        </>
      )}
    </Dialog>
  )
}
