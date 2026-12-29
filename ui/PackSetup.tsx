import { useRef, useState } from 'react'
import { ArrowRight, FileUp, Plus, X } from 'lucide-react'
import { explain } from './api'
import { readCountsReport } from './comparison'
import { Confirm, Notice, Spinner } from './kit'
import { blankSlot, fromSurvey, planFor, type ShelfPlan, type ShelfSlot } from './packCheck'

const blank = (): ShelfPlan => ({ fixture: '', revision: '', slots: [blankSlot()] })
export function PackSetup({
  begin,
  mark,
  progress,
}: {
  begin: (p: ShelfPlan) => void
  mark: () => void
  progress: (pending: boolean) => void
}) {
  const [draft, edit] = useState(blank)
  const [error, fail] = useState('')
  const [busy, wait] = useState(false)
  const [replacement, offer] = useState<ShelfPlan>()
  const file = useRef<HTMLInputElement>(null)
  const section = useRef<HTMLDivElement>(null)
  function update(next: Partial<ShelfPlan>) {
    mark()
    fail('')
    edit({ ...draft, ...next })
  }
  function change(i: number, fields: Partial<ShelfSlot>) {
    update({ slots: draft.slots.map((s, j) => (i === j ? { ...s, ...fields } : s)) })
  }
  function add() {
    update({ slots: [...draft.slots, blankSlot()] })
    requestAnimationFrame(() =>
      section.current?.querySelector<HTMLElement>('.pack-slot-line:last-child input')?.focus(),
    )
  }
  async function load(file: File) {
    if (busy) return
    wait(true)
    progress(true)
    fail('')
    try {
      const next = fromSurvey(await readCountsReport(file))
      if (!section.current) return
      if (JSON.stringify(draft) === JSON.stringify(blank())) update(next)
      else offer(next)
    } catch (e) {
      fail(explain(e))
    } finally {
      if (section.current) progress(false)
      wait(false)
    }
  }
  return (
    <section className="panel pack-stack pack-setup">
      <div className="act-row">
        <div>
          <h2>Which packs belong here?</h2>
          <p>Use the current store plan. Include only slots assigned to a single product.</p>
        </div>
        <button className="btn" disabled={busy} onClick={() => file.current?.click()}>
          {busy ? (
            <Spinner label="Opening…" />
          ) : (
            <>
              <FileUp />
              Start from photo counts
            </>
          )}
        </button>
        <input
          ref={file}
          hidden
          type="file"
          aria-label="Load photo counts for a pack check"
          accept=".json,application/json"
          onChange={(e) => {
            const input = e.currentTarget
            const f = input.files?.[0]
            input.value = ''
            if (f) void load(f)
          }}
        />
      </div>
      <fieldset disabled={busy} className="pack-stack">
        <div className="pack-location">
          <label>
            Fixture
            <input
              maxLength={60}
              value={draft.fixture}
              placeholder="Cooler 12"
              onChange={(e) => update({ fixture: e.target.value })}
            />
          </label>
          <label>
            Plan revision
            <input
              maxLength={40}
              value={draft.revision}
              placeholder="Revision 4"
              onChange={(e) => update({ revision: e.target.value })}
            />
          </label>
        </div>
        <p>
          {draft.slots.some((s) => s.survey)
            ? 'Keep only the survey slots you want to check. The counts and their old names are for context. Confirm the fixture and fill in the current plan independently.'
            : 'Use a label, product name and approved code from the plan for each slot. The actual pack comes next. Use non-personal names.'}
        </p>
        <div ref={section} className="pack-slot-list">
          {draft.slots.map((s, i) => (
            <div key={i} className="pack-slot-line">
              <label>
                Slot
                <input
                  aria-label={'Slot ' + (i + 1)}
                  maxLength={24}
                  readOnly={!!s.survey}
                  placeholder="B1"
                  value={s.id}
                  onChange={(e) => change(i, { id: e.target.value })}
                />
              </label>
              <label>
                Planned product
                <input
                  aria-label={'Planned product ' + (i + 1)}
                  maxLength={60}
                  placeholder="Item name and size"
                  value={s.name}
                  onChange={(e) => change(i, { name: e.target.value })}
                />
              </label>
              <label>
                Approved UPC-A or EAN-13
                <input
                  aria-label={'Approved UPC-A or EAN-13 ' + (i + 1)}
                  className="mono"
                  autoComplete="off"
                  inputMode="numeric"
                  placeholder="12 or 13 digits"
                  value={s.expected}
                  onChange={(e) => change(i, { expected: e.target.value })}
                />
              </label>
              <button
                className="icon"
                aria-label={'Remove slot ' + (i + 1)}
                disabled={draft.slots.length === 1}
                onClick={() => update({ slots: draft.slots.filter((_, j) => j !== i) })}
              >
                <X />
              </button>
              {s.survey && (
                <p>
                  Survey · {s.survey.name || 'Unnamed'} · {s.survey.count} assigned
                </p>
              )}
            </div>
          ))}
        </div>
        {error && (
          <Notice tone="error" bringIntoView>
            {error}
          </Notice>
        )}
        <div className="act-row">
          <button className="text-btn" disabled={draft.slots.length >= 16} onClick={add}>
            <Plus />
            Add slot
          </button>
          <button
            className="btn primary"
            onClick={() => {
              try {
                begin(planFor(draft))
              } catch (e) {
                fail(explain(e))
              }
            }}
          >
            Lock plan and check <ArrowRight />
          </button>
        </div>
        <p>
          Up to 16 slots. Save the locked list as JSON to take it to the shelf. A revised plan starts a
          separate list.
        </p>
      </fieldset>
      {replacement && (
        <Confirm
          title="Replace these slots?"
          explain={
            'Start with ' +
            replacement.slots.length +
            ' slots from the survey. Your current draft will be lost.'
          }
          action="Use survey slots"
          onClose={() => offer(undefined)}
          onAccept={async () => update(replacement)}
        />
      )}
    </section>
  )
}
