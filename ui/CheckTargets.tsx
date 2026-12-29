import { useState } from 'react'
import { LockKeyhole } from 'lucide-react'
import type { Catalog, Layout, Method } from './api'
import { Dialog, Notice } from './kit'
import { zones } from './utils'
import { portable } from './portable'

type Props = {
  files: File[]
  grid: Layout
  catalog: Catalog | null
  method: Method
  choose: (value: Method) => void
  draft: string[]
  edit: (a: string[]) => void
  lock: (a: readonly string[]) => void
  back: () => void
}

export function checkName(layout: Layout, id: string) {
  if (id === 'off') return 'Outside bay'
  if (id === 'unknown') return 'Unscored'
  return layout.names[id] ? id + ' · ' + layout.names[id] : id
}

// The key stays in the parent component, separate from PhotoItem and the model inputs.
export function CheckTargets({ files, grid, catalog, method, choose, draft, edit, lock, back }: Props) {
  const [raw, type] = useState('')
  const [error, fail] = useState('')
  const ids = zones(grid.rows, grid.cols)
  const options = [...ids, 'off', 'unknown']
  const provided = draft.filter((x) => options.includes(x)).length
  const ready = provided === files.length
  const scorable = draft.some((x) => x && x !== 'unknown')
  function apply() {
    const list = raw
      .trim()
      .split(/[\s,]+/)
      .map((s) => (/^[a-d][1-4]$/i.test(s) ? s.toUpperCase() : s.toLowerCase()))
    if (list.length !== files.length || raw.length > 4096) {
      fail(
        'Use one short target code per photo. Expected ' +
          files.length +
          ' and found ' +
          list.length +
          '.',
      )
      return
    }
    const index = list.findIndex((s) => !options.includes(s))
    if (index !== -1) {
      fail('Check the code for photo ' + (index + 1) + '. Use a grid ID, off or unknown.')
      return
    }
    edit(list)
    type('')
    fail('')
  }
  return (
    <Dialog title="Known targets" className="shelf-report camera-key" close={back}>
      <div className="dialog-body stack-gap">
        <div>
          <h3>Enter the instructions the volunteers received</h3>
          <p>
            Use a separate record. Include looks outside the bay. Choose Unscored for a transition or a
            missing reference. Leave the target out of the picture and the model prompt.
          </p>
        </div>
        {!portable && (
          <label>
            Estimator
            <select value={method} onChange={(e) => choose(e.target.value as Method)}>
              <option value="manual">Import JSON</option>
              <option value="gaze" disabled={!catalog?.gaze}>
                Gaze-LLE · local
              </option>
              <option value="astra" disabled={!catalog?.astra}>
                GPT-6.3 Astra · API
              </option>
            </select>
          </label>
        )}
        {method === 'astra' && (
          <Notice tone="warn">Each paid photo still needs your approval before upload.</Notice>
        )}
        {files.length > 1 && (
          <details className="camera-paste">
            <summary>Paste target codes in photo order</summary>
            <label>
              One code per photo, separated by spaces, commas or new lines
              <textarea
                value={raw}
                rows={3}
                spellCheck={false}
                autoComplete="off"
                onChange={(e) => {
                  type(e.target.value)
                  fail('')
                }}
                placeholder={ids[0] + ' off unknown'}
              />
            </label>
            <p>Use {ids.join(', ')}, off or unknown. Check the file order below before locking.</p>
            <button className="btn" disabled={!raw.trim()} onClick={apply}>
              Apply codes
            </button>
            {error && <Notice tone="error">{error}</Notice>}
          </details>
        )}
        <div className="camera-key-list">
          {files.map((f, i) => (
            <label key={i}>
              <b>{i + 1}</b>
              <span>{f.name}</span>
              <select
                aria-label={'Target for photo ' + (i + 1)}
                value={draft[i]}
                onChange={(e) => edit(draft.map((v, j) => (j === i ? e.target.value : v)))}
              >
                <option value="">Choose target</option>
                {options.map((s) => (
                  <option key={s} value={s}>
                    {checkName(grid, s)}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
        {raw.trim() && <Notice tone="warn">Apply or clear the pasted codes before locking.</Notice>}
        {ready && !scorable && (
          <Notice tone="warn">Include at least one known shelf or outside target.</Notice>
        )}
        {ready && scorable && !draft.includes('off') && (
          <Notice>No outside target. False shelf calls will be untested.</Notice>
        )}
        <p>
          Locking fixes the targets, grid and estimator. The key stays in this tab and out of all guides.
          The check keeps each accepted estimate, including unknowns, and stays out of survey counts.
        </p>
      </div>
      <div className="dialog-footer">
        <span className="camera-progress" role="status">
          {provided} of {files.length} set
        </span>
        <button className="btn" onClick={back}>
          Back to shelf
        </button>
        <button
          className="btn primary"
          disabled={!ready || !scorable || !!raw.trim()}
          onClick={() => lock(Object.freeze([...draft]))}
        >
          <LockKeyhole />
          Lock targets
        </button>
      </div>
    </Dialog>
  )
}
