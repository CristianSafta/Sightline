import { useRef, useState } from 'react'
import { Download, FolderOpen } from 'lucide-react'
import { explain, type Layout } from './api'
import { Notice } from './kit'
import type { Shot } from './photo'
import { downloadGrid, readGrid, type ShelfGrid } from './shelfGrid'
import './gridFile.css'

export function GridFile({
  layout,
  shot,
  apply,
}: {
  layout: Layout
  shot: Shot
  apply: (l: Layout) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const opener = useRef<HTMLButtonElement>(null)
  const serial = useRef(0)
  const [candidate, preview] = useState<ShelfGrid>()
  const [error, fail] = useState('')
  const [applied, confirm] = useState<ShelfGrid>()
  const pending =
    candidate?.width === shot.width && candidate.height === shot.height ? candidate : undefined

  async function open(file: File) {
    const request = ++serial.current
    preview(undefined)
    fail('')
    confirm(undefined)
    try {
      const grid = await readGrid(file)
      if (request === serial.current) preview(grid)
    } catch (err) {
      if (request === serial.current) fail(explain(err))
    }
  }

  function finish(grid?: ShelfGrid) {
    if (grid) {
      const { rows, cols, corners } = grid
      apply({ ...layout, rows, cols, corners, names: {} })
      confirm(grid)
    }
    preview(undefined)
    opener.current?.focus()
  }

  return (
    <div className="grid-file">
      <input
        hidden
        ref={input}
        type="file"
        accept=".json,application/json"
        aria-label="Shelf grid file"
        onChange={(e) => {
          const file = e.currentTarget.files?.[0]
          e.currentTarget.value = ''
          if (file) void open(file)
        }}
      />
      <div className="grid-file-actions">
        <button
          type="button"
          ref={opener}
          className="text-btn"
          title="Open shelf geometry from a Grid JSON file"
          onClick={() => input.current?.click()}
        >
          <FolderOpen />
          Open grid
        </button>
        <button
          type="button"
          className="text-btn"
          title="Download the current corners, rows, columns and image size"
          onClick={() => {
            try {
              downloadGrid(layout, shot)
              fail('')
            } catch (err) {
              fail(explain(err))
            }
          }}
        >
          <Download />
          Grid JSON
        </button>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {candidate && !pending && (
        <Notice tone="error">
          This grid uses {candidate.width} × {candidate.height} images. Choose a grid matching this{' '}
          {shot.width} × {shot.height} photo.
        </Notice>
      )}
      {pending && (
        <div className="grid-file-preview">
          <div role="status">
            <b>
              {pending.width} × {pending.height} px · {pending.rows}{' '}
              {pending.rows === 1 ? 'row' : 'rows'} × {pending.cols}{' '}
              {pending.cols === 1 ? 'column' : 'columns'}
            </b>
            <p>
              Check the camera position and crop manually. Applying replaces the grid and clears zone
              names.
            </p>
          </div>
          <div className="grid-file-actions">
            <button type="button" className="btn small-btn primary" onClick={() => finish(pending)}>
              Apply grid
            </button>
            <button type="button" className="text-btn" onClick={() => finish()}>
              Cancel
            </button>
          </div>
        </div>
      )}
      {applied?.corners === layout.corners &&
        applied.rows === layout.rows &&
        applied.cols === layout.cols && (
          <small role="status">Grid applied. Check all four corners against the shelf.</small>
        )}
    </div>
  )
}
