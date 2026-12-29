import { useRef, useState } from 'react'
import { ArrowRight, Check, CloudUpload, FileVideo, ShieldCheck, X } from 'lucide-react'
import { api, explain, type Catalog, type Layout, type Media, type Study } from './api'
import { Dialog, Notice, Spinner } from './kit'
import { seconds } from './utils'
import { type Mode, Editor, initial, cleanLayout, GridFields, SourceSelector } from './Calibration'
import { PhotoSurvey } from './Photos'

export function Setup({
  base,
  close,
  created,
  catalog,
  startPhotos = false,
}: {
  startPhotos?: boolean
  catalog: Catalog | null
  base: Study | null
  close: () => void
  created: (id: string) => void
}) {
  const templates = catalog?.studies ?? []
  const [photos, selectPhotos] = useState(startPhotos)
  const [layout, applyLayout] = useState<Layout>(base?.layout ?? initial())
  const [mode, changeMode] = useState<Mode>('shelf')
  const [media, setMedia] = useState<Media | null>(base?.media ?? null)
  const [title, setTitle] = useState(base ? base.title.slice(0, 65) + ' · Copy' : '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [drag, setDrag] = useState(false)
  const [allowed, setAllowed] = useState(!!base)
  const [confirmed, setConfirmed] = useState(false)
  const setLayout = (next: Layout) => {
    applyLayout(next)
    setConfirmed(false)
  }
  const compatible = media
    ? templates.filter(
        (s) =>
          !s.demo &&
          Math.abs(s.width * media.height - s.height * media.width) <=
            2 * Math.max(s.width, s.height, media.width, media.height),
      )
    : []
  const busyRef = useRef(false)
  const [file, selectFile] = useState<File | null>(null)
  const stage = (item?: File) => {
    if (!item || busyRef.current) return
    setAllowed(false)
    setError('')
    selectFile(null)
    if (item.size > 80 * 1024 * 1024) {
      setError('This file is larger than 80 MiB. Trim or compress it and try again.')
      return
    }
    if (!item.size) {
      setError('Choose a file with video content.')
      return
    }
    selectFile(item)
  }
  const upload = async () => {
    if (!file || !allowed || busyRef.current) return
    const form = new FormData()
    form.append('file', file)
    setBusy(true)
    busyRef.current = true
    setError('')
    try {
      setMedia(await api<Media>('/api/uploads', 'POST', form))
      selectFile(null)
      setTitle(
        file.name
          .replace(/\.[^.]+$/, '')
          .replace(/[_-]/g, ' ')
          .slice(0, 80),
      )
    } catch (e) {
      setError(explain(e))
    } finally {
      setBusy(false)
      busyRef.current = false
    }
  }
  const discard = async () => {
    if (!base && media) {
      setBusy(true)
      try {
        await api('/api/uploads/' + media.id, 'DELETE')
      } catch (e) {
        setError(explain(e))
        return false
      } finally {
        setBusy(false)
      }
    }
    setMedia(null)
    selectFile(null)
    setAllowed(!!base)
    setError('')
    setConfirmed(false)
    setLayout(initial())
    changeMode('shelf')
    return true
  }
  const exit = async () => {
    if (!busy && (await discard())) close()
  }
  const save = async () => {
    if (!media || !title.trim() || busy || !confirmed || !allowed) return
    setBusy(true)
    try {
      const { id } = await api<{ id: string }>('/api/studies', 'POST', {
        title: title.trim(),
        layout: cleanLayout(layout),
        media_id: media.id,
      })
      created(id)
    } catch (e) {
      setError(explain(e))
      setBusy(false)
    }
  }
  if (photos) return <PhotoSurvey catalog={catalog} video={() => selectPhotos(false)} close={close} />
  return (
    <Dialog
      title={base ? 'Copy layout' : media ? 'Set up your shelf' : 'New analysis'}
      close={exit}
      wide={!!media}
      className="setup-dialog"
    >
      <div className="dialog-body stack-gap">
        {!media ? (
          <>
            {!busy && (
              <SourceSelector
                photos={false}
                change={() => {
                  setError('')
                  selectFile(null)
                  setAllowed(false)
                  selectPhotos(true)
                }}
              />
            )}
            <p>Choose a fixed-camera clip with one visible shopper and the shelf in the same frame.</p>
            <label
              className={'dropzone' + (drag ? ' over' : '')}
              onDragOver={(e) => {
                e.preventDefault()
                setDrag(true)
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDrag(false)
                stage(e.dataTransfer.files[0])
              }}
            >
              {busy ? (
                <Spinner label="Preparing a silent copy…" />
              ) : file ? (
                <>
                  <FileVideo />
                  <b>{file.name}</b>
                  <span>Click to choose a different file</span>
                </>
              ) : (
                <>
                  <CloudUpload />
                  <b>
                    Drop a clip here or <span>browse files</span>
                  </b>
                  <span>MP4, MOV or WebM · 1–45 seconds · up to 80 MiB</span>
                </>
              )}
              <input
                type="file"
                disabled={busy}
                aria-label="Choose video"
                accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm"
                onChange={(e) => {
                  stage(e.target.files?.[0])
                  e.target.value = ''
                }}
              />
            </label>
            <div className="privacy">
              <ShieldCheck />
              <p>
                Your local server removes audio and source metadata. Sending the clip to OpenAI requires
                a separate confirmation.
              </p>
            </div>
            {file && (
              <label className="check">
                <input
                  type="checkbox"
                  disabled={busy}
                  checked={allowed}
                  onChange={(e) => setAllowed(e.target.checked)}
                />
                I have permission to use this footage for local analysis.
              </label>
            )}
          </>
        ) : (
          <>
            <div className="file-meta">
              <FileVideo />
              <span>
                {media.width} × {media.height}
              </span>
              <span>{seconds(media.duration_ms)}</span>
              <span>Silent MP4</span>
              {!base && (
                <button
                  className="icon"
                  onClick={discard}
                  aria-label="Remove uploaded clip"
                  disabled={busy}
                >
                  <X />
                </button>
              )}
            </div>
            <div className="setup-grid">
              <Editor {...{ media, layout, setLayout, mode, changeMode }} />
              <div className="setup-side">
                <label>
                  Study title
                  <input
                    value={title}
                    placeholder="e.g. Coffee aisle"
                    onChange={(e) => setTitle(e.target.value)}
                    maxLength={80}
                  />
                </label>
                {!base && compatible.length > 0 && (
                  <label>
                    Reuse shelf grid <small>Optional</small>
                    <select
                      value=""
                      onChange={(e) => {
                        const source = compatible.find((s) => s.id === e.target.value)
                        if (!source) return
                        setLayout({ ...source.layout, head: layout.head })
                        changeMode('shelf')
                      }}
                    >
                      <option value="" disabled>
                        Copy grid and zone names…
                      </option>
                      {compatible.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.title} · {s.layout.rows} × {s.layout.cols}
                        </option>
                      ))}
                    </select>
                    <small>Use the same camera and shelf. Mark the current shopper separately.</small>
                  </label>
                )}
                <GridFields {...{ layout, setLayout }} />
              </div>
            </div>
            {base && (
              <p>
                The new study reuses this video. Its runs and labels start empty. The original stays
                intact.
              </p>
            )}
            <label className="check">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => setConfirmed(e.target.checked)}
              />
              I checked the shelf grid and the shopper’s head box.
            </label>
          </>
        )}
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
          </Notice>
        )}
      </div>
      {!media && file && (
        <div className="dialog-footer">
          <button className="btn" onClick={exit} disabled={busy}>
            Cancel
          </button>
          <button className="btn primary" onClick={upload} disabled={!allowed || busy}>
            Prepare clip <ArrowRight />
          </button>
        </div>
      )}
      {media && (
        <div className="dialog-footer">
          <button className="btn" onClick={exit} disabled={busy}>
            Cancel
          </button>
          {mode === 'shelf' && !confirmed ? (
            <button className="btn primary" onClick={() => changeMode('head')}>
              Mark shopper <ArrowRight />
            </button>
          ) : (
            <button
              className="btn primary"
              onClick={save}
              disabled={busy || !allowed || !confirmed || !title.trim()}
            >
              {busy ? <Spinner /> : <Check />}Save and choose model
            </button>
          )}
        </div>
      )}
    </Dialog>
  )
}
