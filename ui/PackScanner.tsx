import { useLayoutEffect, useRef, useState } from 'react'
import { ArrowRight, Camera, Check, FileImage, ScanBarcode, Undo2 } from 'lucide-react'
import { explain } from './api'
import { Notice, Spinner } from './kit'
import { readPack } from './packReader'
import { drawSample, labelFile, type PracticeCode } from './packLabels'
import {
  berry,
  orange,
  limit,
  packCode,
  recordPack,
  summary,
  type PackVisit,
  type Reading,
  type ShelfSlot,
} from './packCheck'

export const messages = {
  pending: ['Unchecked', ''],
  conflict: [
    'Conflicting codes',
    'Two different codes were recorded here. Check for a mix of packs or a misplaced reading. Review both entries before acting.',
  ],
  different: [
    'Different code',
    'Check the physical slot, pack size and active plan. A difference alone cannot tell you which one is wrong.',
  ],
  match: [
    'Code matches',
    'The code on this pack agrees with the supplied plan. The rest of the shelf still needs its own evidence.',
  ],
  unreadable: [
    'Needs a reading',
    'Leave the check open. Try a closer photo or enter the digits from the package.',
  ],
}

type Props = {
  v: PackVisit
  s: ShelfSlot
  save: (v: PackVisit) => void
  progress: (open: boolean) => void
  next?: () => void
}
export function PackScanner({ v, s, save, progress, next }: Props) {
  const [digits, type] = useState('')
  const [busy, wait] = useState(false)
  const [sample, label] = useState<PracticeCode>(berry)
  const [review, set] = useState<Reading>()
  const [ready, allow] = useState(false)
  const [error, fail] = useState('')
  const [again, retry] = useState(false)
  const canvas = useRef<HTMLCanvasElement>(null)
  const camera = useRef<HTMLInputElement>(null)
  const photo = useRef<HTMLInputElement>(null)
  const lead = useRef<HTMLHeadingElement>(null)
  const status = summary(v, s.id)
  const last = v.checks.findLast((c) => c.slot === s.id)
  const receipt = last && !again
  const full = v.checks.length >= limit
  function focus() {
    requestAnimationFrame(() => {
      const node = lead.current
      if (!node) return
      node.focus({ preventScroll: true })
      const rect = node.getBoundingClientRect()
      if (rect.top < 32 || rect.bottom + 295 > innerHeight) node.scrollIntoView({ block: 'start' })
    })
  }
  useLayoutEffect(() => {
    if (canvas.current) drawSample(canvas.current, sample)
  }, [sample, receipt, v.practice, review])
  useLayoutEffect(() => {
    if (!review) return
    // On a phone two taps can both have detail=1. A second tap at the same
    // position must not confirm a code the operator has yet to review.
    const timer = window.setTimeout(() => allow(true), 400)
    return () => window.clearTimeout(timer)
  }, [review])
  function clear() {
    progress(false)
    fail('')
    type('')
    set(undefined)
  }
  function prepare(r: Reading) {
    allow(false)
    fail('')
    progress(true)
    set(r)
    focus()
  }
  function entry() {
    try {
      prepare({ source: 'entry', observed: packCode(digits, v.practice) })
    } catch (e) {
      fail(explain(e))
    }
  }
  async function read(file?: File) {
    if (busy) return
    fail('')
    wait(true)
    progress(true)
    try {
      const codes = await readPack(file ?? (await labelFile(canvas.current!)))
      if (!lead.current) return
      if (!codes.length)
        throw Error(
          'No supported barcode found. Photograph one code close up in good light, or type the digits below.',
        )
      if (codes.length > 1)
        throw Error('More than one code found. Take a closer photo showing just one barcode.')
      const observed = packCode(codes[0], v.practice)
      if (!file && observed !== sample)
        throw Error('The test label could not be read reliably. Try entering the digits below.')
      prepare({ source: file ? 'photo' : 'sample', observed })
    } catch (e) {
      if (!lead.current) return
      progress(!!digits)
      fail(explain(e))
    } finally {
      wait(false)
    }
  }
  function accept() {
    if (!review) return
    try {
      const updated = recordPack(v, s.id, review)
      clear()
      save(updated)
      retry(false)
      focus()
    } catch (e) {
      fail(explain(e))
    }
  }
  return (
    <section className="panel pack-stack pack-reader">
      <div className="pack-target">
        <span>Slot {s.id}</span>
        <p>
          {v.plan.fixture} · {v.plan.revision}
        </p>
      </div>
      <h2 tabIndex={-1} ref={lead}>
        {receipt
          ? messages[status.state][0]
          : review
            ? review.observed
              ? 'Do the digits match the pack?'
              : 'Leave this check open?'
            : 'Read the package at the shelf'}
      </h2>
      {receipt ? (
        <div className="pack-stack" role="status">
          <div className="pack-receipt" data-state={status.state}>
            <div>
              <span>Plan · {s.name}</span>
              <b>{s.expected}</b>
            </div>
            <div>
              <span>Last reading</span>
              <b>{last.observed ?? 'Unreadable'}</b>
            </div>
          </div>
          <p>
            {v.practice && last.observed === berry && (
              <>
                The sample code belongs to <strong>Pulp Berry</strong>.{' '}
              </>
            )}
            {messages[status.state][1]}
          </p>
          <div className="act-row">
            {!full && (
              <button
                className="btn"
                onClick={() => {
                  retry(true)
                  if (v.practice) label(last.observed === berry ? orange : berry)
                  focus()
                }}
              >
                Check again
              </button>
            )}
            {next && !full ? (
              <button className="btn primary" onClick={next}>
                Next unchecked slot <ArrowRight />
              </button>
            ) : v.practice ? (
              <a className="btn primary" href="#/actions?study=inspection">
                Review a visit <ArrowRight />
              </a>
            ) : null}
          </div>
        </div>
      ) : full ? (
        <Notice>96 readings reached. Save this visit and start a new list.</Notice>
      ) : (
        <>
          {v.practice && review?.source !== 'unreadable' && (
            <div className="pack-example">
              <canvas role="img" aria-label={'Example EAN-13 ' + sample} ref={canvas} />
              {!review && (
                <button
                  disabled={busy}
                  className="text-btn"
                  onClick={() => {
                    label(sample === berry ? orange : berry)
                    clear()
                  }}
                >
                  Switch sample label
                </button>
              )}
            </div>
          )}
          {review ? (
            <div className="pack-stack">
              {review.observed ? (
                <div className="pack-confirm">
                  <b>{review.observed}</b>
                  <p>
                    Compare every digit with the package in slot {s.id}. UPC-A is shown with a leading
                    zero.
                  </p>
                </div>
              ) : (
                <p>Record that the code was unreadable. You can add another reading later.</p>
              )}
              <div className="act-row">
                <button
                  className="btn"
                  onClick={() => {
                    clear()
                    focus()
                  }}
                >
                  <Undo2 />
                  Go back
                </button>
                <button
                  key="confirm"
                  disabled={!ready}
                  className="btn primary"
                  onClick={(e) => {
                    if (e.detail < 2) accept()
                  }}
                >
                  <Check />
                  {review.observed ? 'Confirm digits' : 'Record unreadable'}
                </button>
              </div>
            </div>
          ) : (
            <>
              {v.practice ? (
                <button className="btn primary" disabled={busy} onClick={() => void read()}>
                  {busy ? (
                    <Spinner label="Reading locally…" />
                  ) : (
                    <>
                      <ScanBarcode />
                      Read sample label
                    </>
                  )}
                </button>
              ) : (
                <>
                  <p>
                    Photograph one barcode close up, with all the bars in view. JPEG, PNG or WebP up to
                    16 MiB and 26 MP.
                  </p>
                  <div className="pack-picker">
                    <button
                      className="btn primary"
                      disabled={busy}
                      onClick={() => photo.current?.click()}
                    >
                      {busy ? (
                        <Spinner label="Reading…" />
                      ) : (
                        <>
                          <FileImage />
                          Use photo
                        </>
                      )}
                    </button>
                    <button className="btn" disabled={busy} onClick={() => camera.current?.click()}>
                      <Camera />
                      Camera
                    </button>
                  </div>
                  {[photo, camera].map((ref, i) => (
                    <input
                      ref={ref}
                      key={i}
                      type="file"
                      hidden
                      aria-label={i ? 'Take a barcode photo' : 'Choose a barcode photo'}
                      capture={i ? 'environment' : undefined}
                      accept="image/jpeg,image/png,image/webp"
                      onChange={(e) => {
                        const f = e.currentTarget.files?.[0]
                        e.currentTarget.value = ''
                        if (f) void read(f)
                      }}
                    />
                  ))}
                </>
              )}
              <div className="pack-entry">
                <label>
                  Type or scan digits
                  <input
                    className="mono"
                    value={digits}
                    inputMode="numeric"
                    autoComplete="off"
                    placeholder="UPC-A or EAN-13"
                    disabled={busy}
                    onChange={(e) => {
                      type(e.target.value)
                      progress(!!e.target.value)
                      fail('')
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        entry()
                      }
                    }}
                  />
                </label>
                <button className="btn" disabled={busy || !digits} onClick={entry}>
                  Check
                </button>
              </div>
              <div className="act-row">
                <button
                  className="text-btn"
                  disabled={busy}
                  onClick={() => prepare({ source: 'unreadable', observed: null })}
                >
                  I can’t read it
                </button>
                {(again || digits) && (
                  <button
                    className="text-btn"
                    disabled={busy}
                    onClick={() => {
                      clear()
                      retry(false)
                      focus()
                    }}
                  >
                    Cancel reading
                  </button>
                )}
              </div>
            </>
          )}
        </>
      )}
      {error && (
        <Notice tone="error" bringIntoView>
          {error}
        </Notice>
      )}
      {s.survey && (
        <p>
          Earlier survey · {s.survey.name || 'Unnamed'} · {s.survey.count} assigned to this slot. Today’s
          reading leaves those counts unchanged.
        </p>
      )}
      <p className="tiny">
        {v.practice
          ? 'Practice only · Invented barcodes and plan. The reader decodes the displayed image.'
          : 'On this device only · No image, filename or metadata saved by Sightline.'}
      </p>
    </section>
  )
}
