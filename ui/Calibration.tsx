import { useRef, useState, type CSSProperties, type PointerEvent, type Ref } from 'react'
import { Grid2X2, QrCode, RotateCcw, ScanFace } from 'lucide-react'
import { Registration } from './Registration'
import { type Box, type Layout, type Point, mediaUrl } from './api'
import { clamp, grid, project, validQuad, zones } from './utils'

export const initial = (): Layout => ({
  rows: 2,
  cols: 3,
  names: {},
  corners: [
    [0.36, 0.12],
    [0.94, 0.08],
    [0.94, 0.88],
    [0.36, 0.84],
  ],
  head: [0.1, 0.19, 0.25, 0.43],
})

export type Mode = 'shelf' | 'head'
type Drag = {
  type: 'corner' | 'head-start' | 'head-end' | 'move' | 'draw'
  pos: Point
  index?: number
  layout: Layout
}
const cornerTitles = ['Top left', 'Top right', 'Bottom right', 'Bottom left']
export function Editor({
  shopperButton,
  media,
  layout,
  setLayout,
  mode,
  changeMode,
  source,
  lockGrid = false,
  readOnly = false,
  pick,
  point,
}: {
  source?: string
  shopperButton?: Ref<HTMLButtonElement>
  lockGrid?: boolean
  readOnly?: boolean
  pick?: string
  point?: Point | null
  media: { id?: string; width: number; height: number }
  layout: Layout
  setLayout: (l: Layout) => void
  mode: Mode
  changeMode: (m: Mode) => void
}) {
  const drag = useRef<Drag | null>(null)
  const [register, openRegistration] = useState(false)
  const frame = useRef<HTMLDivElement>(null)
  const pos = (e: PointerEvent): Point => {
    const box = frame.current!.getBoundingClientRect()
    return [clamp((e.clientX - box.x) / box.width), clamp((e.clientY - box.y) / box.height)]
  }
  const start = (e: PointerEvent, type: Drag['type'], index?: number) => {
    if (e.button !== 0 || readOnly || (lockGrid && type === 'corner')) return
    e.preventDefault()
    e.stopPropagation()
    drag.current = { type, index, pos: pos(e), layout }
    frame.current!.setPointerCapture(e.pointerId)
  }
  const adjust = ({ type, pos: [u, v], layout: original, index }: Drag, [x, y]: Point) => {
    const [l, t, r, b] = original.head
    if (type === 'corner') {
      const corners = original.corners.map((p, i): Point => (i === index ? [clamp(x), clamp(y)] : p))
      if (validQuad(corners)) setLayout({ ...layout, corners })
      return
    }
    let head: Box
    if (type === 'move') {
      const left = clamp(l + x - u, 0, 1 - (r - l)),
        top = clamp(t + y - v, 0, 1 - (b - t))
      head = [left, top, Math.min(1, left + (r - l)), Math.min(1, top + (b - t))]
    } else if (type === 'head-start') head = [clamp(x, 0, r - 0.025), clamp(y, 0, b - 0.025), r, b]
    else if (type === 'head-end') head = [l, t, clamp(x, l + 0.025, 1), clamp(y, t + 0.025, 1)]
    else {
      if (Math.abs(u - x) < 0.025 || Math.abs(v - y) < 0.025) return
      head = [Math.min(u, x), Math.min(v, y), Math.max(u, x), Math.max(v, y)]
    }
    setLayout({ ...layout, head })
  }
  const handle = (point: Point, type: Drag['type'], title: string, index?: number) => (
    <button
      key={title}
      className={'handle ' + (type === 'corner' ? 'corner' : 'box')}
      aria-label={title}
      title={title + ' · Drag or use arrow keys'}
      style={{ left: point[0] * 100 + '%', top: point[1] * 100 + '%' }}
      onPointerDown={(e) => start(e, type, index)}
      onKeyDown={(e) => {
        if (!e.key.startsWith('Arrow')) return
        e.preventDefault()
        const distance = e.shiftKey ? 0.025 : 0.004
        const dx = e.key === 'ArrowRight' ? distance : e.key === 'ArrowLeft' ? -distance : 0
        const dy = e.key === 'ArrowDown' ? distance : e.key === 'ArrowUp' ? -distance : 0
        adjust({ type, index, pos: point, layout }, [point[0] + dx, point[1] + dy])
      }}
    />
  )
  const [l, t, r, b] = layout.head
  return (
    <div className="editor-region">
      {!readOnly && (
        <div className="section-top wrap">
          <div className="switcher">
            <button
              disabled={lockGrid}
              title={lockGrid ? 'Shelf fixed for this survey' : undefined}
              aria-pressed={mode === 'shelf'}
              onClick={() => changeMode('shelf')}
            >
              <Grid2X2 />
              Shelf corners
            </button>
            <button
              ref={shopperButton}
              aria-pressed={mode === 'head'}
              onClick={() => changeMode('head')}
            >
              <ScanFace />
              Shopper
            </button>
          </div>
          <button
            className="icon"
            title="Reset positions"
            aria-label="Reset positions"
            onClick={() =>
              setLayout({
                ...layout,
                head: initial().head,
                corners: lockGrid ? layout.corners : initial().corners,
              })
            }
          >
            <RotateCcw />
          </button>
        </div>
      )}
      <div className="editor-space">
        <div
          className={'editor-frame ' + (readOnly ? 'static' : mode)}
          ref={frame}
          style={
            {
              aspectRatio: media.width / media.height,
              width: 'min(100%, ' + (media.width / media.height) * 48 + 'vh)',
              '--ratio': media.width / media.height,
            } as CSSProperties
          }
          onPointerDown={(e) => {
            if (mode === 'head') start(e, 'draw')
          }}
          onPointerMove={(e) => {
            if (drag.current && frame.current?.hasPointerCapture(e.pointerId))
              adjust(drag.current, pos(e))
          }}
          onLostPointerCapture={() => {
            drag.current = null
          }}
        >
          <img
            src={source ?? mediaUrl(media.id!, 'frame.webp')}
            alt={source ? 'Survey photo' : 'First frame of clip'}
            draggable={false}
          />
          <svg viewBox="0 0 1000 1000" preserveAspectRatio="none">
            {Object.entries(grid(layout)).map(([id, poly]) => (
              <polygon
                key={id}
                points={poly.map(([x, y]) => [x * 1000, y * 1000].join(',')).join(' ')}
                stroke="#74f3ff"
                strokeWidth="1.8"
                fill={pick === id ? '#13c9a482' : pick ? '#1457ff11' : '#1457ff33'}
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
          {zones(layout.rows, layout.cols).map((id, i) => {
            const [x, y] = project(
              layout.corners,
              ((i % layout.cols) + 0.5) / layout.cols,
              (Math.floor(i / layout.cols) + 0.5) / layout.rows,
            )
            return (
              <span
                key={id}
                className={'editor-label' + (pick === id ? ' result-label' : '')}
                style={{ left: x * 100 + '%', top: y * 100 + '%' }}
              >
                {id}
              </span>
            )
          })}
          <div
            className="head-marker"
            style={{
              left: l * 100 + '%',
              top: t * 100 + '%',
              width: (r - l) * 100 + '%',
              height: (b - t) * 100 + '%',
            }}
            onPointerDown={(e) => {
              if (!readOnly) {
                changeMode('head')
                start(e, 'move')
              }
            }}
          />
          {readOnly && point && (
            <span
              className="photo-peak"
              aria-label="Estimated target"
              style={{ left: point[0] * 100 + '%', top: point[1] * 100 + '%' }}
            />
          )}
          {readOnly ? null : mode === 'shelf' ? (
            layout.corners.map((p, i) => handle(p, 'corner', cornerTitles[i], i))
          ) : (
            <>
              {handle([l, t], 'head-start', 'Head box top left')}
              {handle([r, b], 'head-end', 'Head box bottom right')}
            </>
          )}
        </div>
      </div>
      <p>
        {readOnly
          ? 'The marked grid shows the estimated target when available.'
          : mode === 'shelf'
            ? 'Drag the cyan corners to the shelf edges. Each row and column spans an equal share of the shelf plane.'
            : 'Draw a tight orange box around one visible head, including the hair. Drag inside the box to move it.'}
      </p>
      {!readOnly && !lockGrid && mode === 'shelf' && (
        <button className="text-btn editor-markers" onClick={() => openRegistration(true)}>
          <QrCode />
          Use QR cards
        </button>
      )}
      {register && !readOnly && !lockGrid && (
        <Registration
          media={media}
          close={() => openRegistration(false)}
          apply={(corners) => {
            setLayout({ ...layout, corners })
            openRegistration(false)
          }}
        />
      )}
    </div>
  )
}

export function cleanLayout(layout: Layout) {
  const names = Object.fromEntries(
    Object.entries(layout.names)
      .map(([id, name]) => [id, name.trim()])
      .filter(([id, value]) => value && zones(layout.rows, layout.cols).includes(id)),
  )
  return { ...layout, names }
}

export function GridFields({ layout, setLayout }: { layout: Layout; setLayout: (l: Layout) => void }) {
  return (
    <>
      <div className="two">
        {(['rows', 'cols'] as const).map((k) => (
          <label key={k}>
            {k === 'rows' ? 'Rows' : 'Columns'}
            <select
              value={layout[k]}
              onChange={(e) => setLayout({ ...layout, [k]: Number(e.target.value) })}
            >
              {[1, 2, 3, 4].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <label>
        Zone names <small>Optional</small>
      </label>
      <div className="name-grid">
        {zones(layout.rows, layout.cols).map((id) => (
          <label key={id}>
            <span>{id}</span>
            <input
              maxLength={40}
              value={layout.names[id] || ''}
              placeholder={'Zone ' + id}
              onChange={(e) =>
                setLayout({ ...layout, names: { ...layout.names, [id]: e.target.value } })
              }
            />
          </label>
        ))}
      </div>
    </>
  )
}

export function SourceSelector({ photos, change }: { photos: boolean; change: () => void }) {
  return (
    <div className="switcher source-type" role="group" aria-label="Media type">
      <button
        aria-pressed={!photos}
        onClick={() => {
          if (photos) change()
        }}
      >
        Video clip
      </button>
      <button
        aria-pressed={photos}
        onClick={() => {
          if (!photos) change()
        }}
      >
        Photo survey
      </button>
    </div>
  )
}
