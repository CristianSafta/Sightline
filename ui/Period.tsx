import { useEffect, useRef, useState, type Ref } from 'react'
import { FolderOpen } from 'lucide-react'
import { api, explain, methodName } from './api'
import { Notice } from './kit'
import { portable } from './portable'
import type { Period, SavedPhotoReport } from './photo'
import { type Comparable, type ReuseIssue, periodIssue, readCounts, validateCounts } from './comparison'
import './period.css'
import './reuse.css'

export function useSavedCounts(enabled = true, scope: 'all' | 'recent' = 'all', include?: string) {
  const [reports, set] = useState<SavedPhotoReport[]>([])
  const [problem, fail] = useState('')
  useEffect(() => {
    if (portable || !enabled) return
    const c = new AbortController()
    const selected = include && /^[a-f0-9]{32}$/.test(include) ? '?include=' + include : ''
    const route = scope === 'recent' ? 'recent' + selected : 'reports'
    api<SavedPhotoReport[]>('/api/photos/' + route, 'GET', undefined, c.signal)
      .then((rows) => {
        if (c.signal.aborted) return
        fail('')
        set(rows.filter((row) => !!row.report.period))
      })
      .catch((e) => {
        if (!c.signal.aborted) fail(explain(e))
      })
    return () => c.abort()
  }, [enabled, scope, include])
  return { reports, problem }
}

export function CountPicker({
  saved,
  label,
  accept,
}: {
  saved: SavedPhotoReport[]
  label: string
  accept: (r: Comparable) => void
}) {
  const [error, fail] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const serial = useRef(0)
  useEffect(
    () => () => {
      serial.current++
    },
    [],
  )
  function select(r: unknown) {
    try {
      fail('')
      accept(validateCounts(r))
    } catch (e) {
      fail(explain(e))
    }
  }
  return (
    <div className="count-picker">
      {saved.length > 0 && (
        <select
          aria-label={label + ' saved survey'}
          value=""
          onChange={(e) => {
            serial.current++
            select(saved.find((s) => s.id === e.target.value)?.report)
          }}
        >
          <option value="" disabled>
            Choose a saved survey
          </option>
          {saved.map((row) => (
            <option key={row.id} value={row.id}>
              {row.title} · {row.report.period!.start.replace('T', ' ')}
            </option>
          ))}
        </select>
      )}
      <input
        type="file"
        hidden
        accept=".json,application/json"
        ref={input}
        aria-label={label + ' file'}
        onChange={async (e) => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (!file) return
          const mark = ++serial.current
          try {
            const data = await readCounts(file)
            if (mark === serial.current) select(data)
          } catch (err) {
            if (mark === serial.current) fail(explain(err))
          }
        }}
      />
      <button
        type="button"
        className="text-btn"
        aria-label={'Open Counts JSON for ' + label}
        onClick={() => input.current?.click()}
      >
        <FolderOpen />
        Open Counts JSON
      </button>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  )
}

export function RepeatGrid({ accept }: { accept: (r: Comparable) => void }) {
  const [open, toggle] = useState(false)
  const saved = useSavedCounts(open)
  return (
    <details className="repeat-grid" open={open} onToggle={(e) => toggle(e.currentTarget.open)}>
      <summary>Reuse a survey grid</summary>
      <p>
        Choose a report with comparison details. Check that the camera has stayed fixed. This replaces
        the shelf marks and names.
      </p>
      <CountPicker
        saved={saved.reports}
        label="Grid"
        accept={(r) => {
          accept(r)
          toggle(false)
        }}
      />
      {saved.problem && <Notice tone="error">{saved.problem}</Notice>}
    </details>
  )
}

type Fields = {
  value: Period
  change: (v: Period) => void
  disabled?: boolean
}

function VisitInputs({ value, change, disabled, setup }: Fields & { setup?: boolean }) {
  return (
    <div className="visit-fields">
      {(['view', 'display', 'start', 'end'] as const).map((field) => {
        if (setup && field === 'view') return null
        const title = {
          view: 'Shelf and camera',
          display: 'Layout name',
          start: 'Start time',
          end: 'End time',
        }[field]
        const timing = field === 'start' || field === 'end'
        return (
          <label key={field}>
            {title}
            <input
              type={timing ? 'datetime-local' : 'text'}
              value={value[field]}
              disabled={disabled}
              placeholder={
                timing ? undefined : field === 'view' ? 'Bay 2 · camera A' : 'Drinks · layout 1'
              }
              maxLength={timing ? undefined : 60}
              onChange={(e) => change({ ...value, [field]: e.target.value })}
            />
          </label>
        )
      })}
    </div>
  )
}

function explainIssue(source: Comparable, issue: ReuseIssue, value: Period) {
  const p = source.period
  switch (issue) {
    case 'size':
      return `Choose a photo matching the previous ${p.width} × ${p.height} frame.`
    case 'grid':
      return 'The grid changed. Restore the previous grid to compare the same positions.'
    case 'view':
      return `Use the original shelf and camera name “${p.view}” for this comparison.`
    case 'layout':
      return 'The products changed. Give this layout a different name before comparing visits.'
    case 'display':
      return 'Give this layout a short name.'
    case 'overlap':
      return 'The observation windows overlap. Enter separate times using the store’s local clock.'
    case 'time':
      return periodIssue(value)
    case 'method':
      return `Choose ${methodName[source.method]} to match the previous survey.`
    case 'unavailable':
      if (portable)
        return `This survey used ${methodName[source.method]}. The review build only imports JSON. Use the installed app for a repeat.`
      return source.method === 'astra'
        ? 'The earlier survey used Astra. Configure the API key and restart the local app before starting a repeat.'
        : 'The earlier survey used Gaze-LLE. Set up the local estimator before starting a repeat.'
    case 'build':
      return portable
        ? 'The earlier JSON answers used the installed app. Open that app to use the same guide format.'
        : 'The earlier JSON answers used the review build. Open that build to use the same guide format.'
    case 'variant':
      return 'The returned model or version differs. Further requests are paused. Keep this estimate by continuing independently.'
  }
}

export function RepeatVisit({
  source,
  issue,
  value,
  change,
  disabled,
  stage,
  panel,
  positionOnly,
  independent,
  restore,
}: Fields & {
  source: Comparable
  issue: ReuseIssue
  stage: 'setup' | 'result' | 'review'
  panel: Ref<HTMLElement>
  positionOnly: boolean
  independent: () => void
  restore: () => void
}) {
  const p = source.period
  return (
    <section
      ref={panel}
      tabIndex={-1}
      className="repeat-visit"
      aria-label="Comparison with previous visit"
    >
      <div>
        <strong>
          Loaded {p.view} · {p.display}
        </strong>
        <small>
          {p.start.replace('T', ' ')} to {p.end.replace('T', ' ')} · {source.model} · {source.version}
        </small>
      </div>
      {stage === 'setup' && (
        <>
          <VisitInputs {...{ value, change, disabled }} setup />
          <small>
            Check the shelf alignment. Rename the layout if products moved. Use local store times
            {source.method === 'astra' ? ' before sending a photo.' : ' now or at Review counts.'}
          </small>
        </>
      )}
      {issue ? (
        <Notice tone="warn">
          {explainIssue(source, issue, value)}
          {issue === 'grid' && stage === 'setup' && (
            <button className="text-btn" disabled={disabled} onClick={restore}>
              Restore previous grid
            </button>
          )}
        </Notice>
      ) : stage === 'result' ? (
        <small role="status">
          {source.method === 'manual'
            ? 'The import format matches. The source of the answers remains unverified.'
            : 'The first answer matches the earlier model and version.'}
        </small>
      ) : null}
      {!issue && stage !== 'result' && positionOnly && (
        <Notice tone="warn">
          You can compare positions only. Comparing products requires the same set of unique product
          names in both surveys.
        </Notice>
      )}
      {(stage !== 'result' || issue) && (
        <div className="reuse-independent">
          <button className="text-btn" disabled={disabled} onClick={independent}>
            Continue independently
          </button>
          <small>Keep marks and estimates. Drop the comparison and visit details.</small>
        </div>
      )}
    </section>
  )
}

export function PeriodFields({
  value,
  change,
  enabled,
  toggle,
  disabled,
  linked,
}: Fields & {
  enabled: boolean
  toggle: (v: boolean) => void
  linked?: boolean
}) {
  return (
    <div className="repeat-fields">
      <label className="check">
        <input
          type="checkbox"
          disabled={disabled || linked}
          checked={enabled}
          onChange={(e) => toggle(e.target.checked)}
        />
        Include shelf setup and times for comparison
      </label>
      {enabled && (
        <>
          <p>
            Use the store’s local clock and the same view name each time. Change the layout name when
            products move. Leave personal details out.
          </p>
          <VisitInputs {...{ value, change, disabled }} />
          <small>
            This adds four shelf corners, image dimensions, view, layout and times to saved counts and
            downloads. No photos or head positions are included.
          </small>
        </>
      )}
    </div>
  )
}
