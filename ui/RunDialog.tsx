import { OpenAIButton } from './OpenAISettings'
import { useEffect, useState } from 'react'
import { Check, Clipboard, Cloud, Cpu, Download, FileJson, Play, ShieldCheck } from 'lucide-react'
import { api, type Catalog, explain, mediaUrl, type Method, type Study, studyUrl } from './api'
import { Dialog, Notice, Spinner } from './kit'
import { seconds } from './utils'
import { useAstraApproval } from './useAstraApproval'

function Manual({
  study,
  answer,
  setAnswer,
}: {
  study: Study
  answer: string
  setAnswer: (s: string) => void
}) {
  const [copied, setCopied] = useState(false)
  const [prompt, setPrompt] = useState('')
  const [copyFail, setCopyFail] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    api<{ prompt: string }>(studyUrl(study.id) + '/prompt')
      .then((r) => setPrompt(r.prompt))
      .catch((e) => setError(explain(e)))
  }, [study.id])
  return (
    <div className="stack-gap manual">
      <h3>Use an external video model</h3>
      <p>
        Download both files. Attach them with the prompt to a video model you’re allowed to use. Sharing
        footage outside this app is your choice.
      </p>
      <div className="manual-actions">
        <a className="btn" href={mediaUrl(study.media_id)} download="clip.mp4">
          <Download />
          Clip
        </a>
        <a className="btn" href={studyUrl(study.id) + '/guide.png'} download="guide.png">
          <Download />
          Guide
        </a>
        <button
          className="btn"
          disabled={!prompt}
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(prompt)
              setCopied(true)
            } catch {
              setCopyFail(true)
            }
          }}
        >
          {copied ? <Check /> : <Clipboard />}
          {copied ? 'Copied' : 'Copy prompt'}
        </button>
      </div>
      <details open={copyFail}>
        <summary>View prompt</summary>
        <textarea
          readOnly
          rows={6}
          value={prompt}
          onClick={(e) => e.currentTarget.select()}
          aria-label="Handoff prompt"
        />
      </details>
      <details>
        <summary>Use a model that reads images</summary>
        <p>
          Download a sequence at four frames per second, with its own prompt, guide and timestamps. This
          archive contains full images of anyone in view. Keep it private and share only with permission.
        </p>
        <a
          className="btn small-btn"
          href={studyUrl(study.id) + '/frames.zip'}
          download="sightline-frames.zip"
        >
          <Download />
          Download frame ZIP
        </a>
      </details>
      {error && (
        <Notice tone="error" bringIntoView>
          {error}
        </Notice>
      )}
      <label>
        Paste JSON answer
        <textarea
          className="answer"
          rows={4}
          maxLength={16384}
          placeholder='{"check": "…", "samples": {…}}'
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
        />
      </label>
      <p>
        The importer checks the clip, grid, time windows and allowed values. Imported results are marked
        unverified.
      </p>
    </div>
  )
}

export function RunDialog({
  study,
  catalog,
  close,
  review,
  started,
  initial,
}: {
  study: Study
  catalog: Catalog
  close: () => void
  review: () => void
  started: (id: string) => void
  initial?: Method
}) {
  const [method, setMethod] = useState<Method>(
    initial ?? (catalog.gaze ? 'gaze' : catalog.astra ? 'astra' : 'manual'),
  )
  const [tracker, track] = useState(catalog.detector && !study.media.demo ? 'detector' : 'flow')
  const [busy, setBusy] = useState(false)
  const [answer, setAnswer] = useState('')
  const [error, setError] = useState('')
  const approval = useAstraApproval(method === 'astra' && catalog.astra, setError)
  const start = async () => {
    if (locked) return
    setBusy(true)
    try {
      const payload =
        method === 'manual'
          ? { method, answer }
          : method === 'gaze'
            ? { method, tracker }
            : { method, consent: true, revision: approval.revision }
      const r = await api<{ id: string }>(studyUrl(study.id) + '/runs', 'POST', payload)
      started(r.id)
    } catch (e) {
      approval.reset()
      setError(explain(e))
      setBusy(false)
    }
  }
  const locked =
    busy ||
    (method === 'manual'
      ? !answer.trim()
      : method === 'gaze'
        ? !catalog.gaze
        : approval.revision === null)
  return (
    <Dialog
      title="Run analysis"
      close={() => {
        if (!busy) close()
      }}
    >
      <div className="dialog-body stack-gap">
        <div className="subhead">
          <b>{study.title}</b>
          <span>
            {seconds(study.media.duration_ms)} · {study.windows.length} samples
          </span>
        </div>
        {study.reference_kind === 'review' &&
          study.first_enqueue_revision === null &&
          study.reference.includes(null) && (
            <Notice>
              For a blind evaluation, label every sample before the first run. You can run now for
              exploration and review the clip later.{' '}
              {!answer.trim() && (
                <button className="text-btn" disabled={busy} onClick={review}>
                  Review before running
                </button>
              )}
            </Notice>
          )}
        <div className="providers">
          {(
            [
              [
                'gaze',
                Cpu,
                'Gaze-LLE',
                catalog.gaze
                  ? catalog.device === 'intel-gpu'
                    ? 'Intel GPU'
                    : 'Local CPU'
                  : 'Setup required',
              ],
              ['astra', Cloud, 'GPT-6.3 Astra', catalog.astra ? 'OpenAI API' : 'Key required'],
              ['manual', FileJson, 'Import JSON', 'Manual'],
            ] as const
          ).map(([id, Icon, label, note]) => (
            <button
              key={id}
              disabled={busy}
              aria-pressed={method === id}
              onClick={() => {
                setMethod(id)
                approval.reset()
                setError('')
              }}
            >
              <Icon />
              <b>{label}</b>
              <span>{note}</span>
            </button>
          ))}
        </div>
        {method === 'gaze' && (
          <>
            <h3>Local gaze estimate</h3>
            <p>
              Follow the selected head and estimate a likely target every half second. The model may miss
              targets, particularly when the shopper turns away or is hard to see.
            </p>
            {catalog.detector && (
              <div className="stack-gap">
                <label>
                  Head tracking
                  <select disabled={busy} value={tracker} onChange={(e) => track(e.target.value)}>
                    <option value="detector">Head detector · Slower</option>
                    <option value="flow">Optical flow · Faster</option>
                  </select>
                </label>
                <p>
                  {tracker === 'detector'
                    ? 'The detector locates heads in each frame and matches the nearest plausible track. Crossings or long gaps can break the match.'
                    : 'Follow visible features from the first frame. Best for brief turns with little change in distance.'}
                </p>
              </div>
            )}
            {catalog.gaze ? (
              <div className="privacy">
                <ShieldCheck />
                <p>
                  Runs on this computer. No footage leaves the app. The first run loads the model into
                  memory.
                </p>
              </div>
            ) : (
              <Notice tone="warn">
                {catalog.gaze_error || 'Install the optional model from the project directory.'} Restart
                the server once setup is complete.
              </Notice>
            )}
          </>
        )}
        {method === 'astra' && (
          <>
            <h3>Native video analysis</h3>
            <p>
              OpenAI receives the silent clip and an annotated first frame. This run uses GPT-6.3 Astra
              with video reads. The reference labels and zone names stay local.
            </p>
            {!catalog.astra ? (
              <Notice tone="warn">
                <OpenAIButton /> to use Astra, or choose Import JSON for a manual comparison.
              </Notice>
            ) : (
              <>
                <Notice>
                  OpenAI API charges apply. The app requests file deletion after the run and a one-hour
                  expiry at upload. Stopping a run may still incur costs.
                </Notice>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={approval.checking || approval.revision !== null}
                    disabled={busy || approval.checking}
                    onChange={(e) => void approval.consent(e.target.checked)}
                  />
                  I’m authorized to send this clip and guide to OpenAI and approve billing for this
                  request.
                </label>
              </>
            )}
          </>
        )}
        {method === 'manual' && <Manual {...{ study, answer, setAnswer }} />}
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
          </Notice>
        )}
      </div>
      <div className="dialog-footer">
        <button className="btn" onClick={close} disabled={busy}>
          Cancel
        </button>
        <button className="btn primary" onClick={start} disabled={locked}>
          {busy ? <Spinner /> : method === 'manual' ? <FileJson /> : <Play />}
          {method === 'manual'
            ? 'Validate and import'
            : method === 'gaze'
              ? 'Run locally'
              : 'Send to Astra'}
        </button>
      </div>
    </Dialog>
  )
}
