import { useState } from 'react'
import { createPortal } from 'react-dom'
import { Dialog, Notice } from './kit'
import { photoStatus, type PhotoItem } from './photo'

type Props = {
  items: PhotoItem[]
  index: number
  disabled: boolean
  hint?: string
  open: (i: number) => void
  discard: (i: number) => void
}

/** Drafts belong to the survey until imported or explicitly discarded. A
 * queued duplicate or a change in image availability can prevent a new
 * guide, so viewing and copying the text must not require a usable photo. */
export function AnswerDrafts({ items, index, disabled, hint, open, discard }: Props) {
  const [reading, read] = useState<number | null>(null)
  const choices = items.flatMap((s, i) => (s.draft ? [i] : []))
  if (!choices.length) return null
  const current = items[index].draft ? index : choices[0]
  const selected = reading ?? current
  const item = items[selected]
  const state = photoStatus(items, item)
  const close = () => read(null)
  return (
    <>
      <Notice tone={hint ? 'warn' : 'info'}>
        {choices.length === 1
          ? 'Photo ' + (current + 1) + ' has a manual answer draft.'
          : choices.length + ' photos have manual answer drafts.'}{' '}
        {hint}{' '}
        <button className="text-btn" disabled={disabled} onClick={() => read(current)}>
          View draft
        </button>
      </Notice>
      {reading !== null &&
        createPortal(
          <Dialog title={'Answer draft · Photo ' + (selected + 1)} close={close}>
            <div className="dialog-body stack-gap">
              {choices.length > 1 && (
                <label>
                  Draft for
                  <select value={selected} onChange={(e) => read(Number(e.target.value))}>
                    {choices.map((i) => (
                      <option key={i} value={i}>
                        Photo {i + 1}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <p>
                This text stays in the open survey. It is left out of your counts. Copy anything you need
                before discarding.
              </p>
              <label>
                Draft text
                <textarea readOnly spellCheck={false} autoComplete="off" rows={5} value={item.draft} />
              </label>
              {state === 'pending' ? (
                <button
                  className="text-btn"
                  onClick={() => {
                    close()
                    open(selected)
                  }}
                >
                  Go to photo {selected + 1}
                </button>
              ) : (
                <Notice tone="warn">
                  {state === 'duplicate'
                    ? 'Another copy is already queued or counted. Only one copy can be included.'
                    : 'This photo is unavailable or has a different size.'}
                </Notice>
              )}
            </div>
            <div className="dialog-footer">
              <button className="btn" onClick={close}>
                Keep draft
              </button>
              <button
                className="btn danger"
                onClick={() => {
                  close()
                  discard(selected)
                }}
              >
                Discard this draft
              </button>
            </div>
          </Dialog>,
          document.body,
        )}
    </>
  )
}
