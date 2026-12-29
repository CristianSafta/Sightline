import { useId, useRef, useState } from 'react'
import { MoveHorizontal, RotateCcw } from 'lucide-react'
import type { Point } from './api'
import { photoLabel, shelfPaint, shelfSummary, type ShelfSurface } from './glb'
import { corners, rotate, type Pose, type V3 } from './pose'
import { clamp, percent, seconds } from './utils'

const W = 760,
  H = 455
const coord = (p: Point) => p.join(',')
const radians = (deg: number) => (Math.PI * deg) / 180
const add = (a: V3, b: V3): V3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
const center = (ps: Point[]) =>
  ps.reduce<Point>((t, p) => [t[0] + p[0] / ps.length, t[1] + p[1] / ps.length], [0, 0])

/** Parallel projection of real metric points. Orbit angles affect the diagram only. */
function viewport(extents: V3[], yaw: number, elevation: number) {
  const r = radians(yaw),
    t = radians(elevation)
  const flatten = ([x, y, z]: V3): Point => [
    Math.cos(r) * x + Math.sin(r) * z,
    -Math.cos(t) * y + Math.sin(t) * (Math.cos(r) * z - Math.sin(r) * x),
  ]
  const mapped = extents.map(flatten)
  const xs = mapped.map((p) => p[0]),
    ys = mapped.map((p) => p[1])
  const lo = Math.min(...xs),
    hi = Math.max(...xs),
    top = Math.min(...ys),
    bottom = Math.max(...ys)
  const k = Math.min((W - 148) / (hi - lo), (H - 130) / (bottom - top))
  const view = (point: V3): Point => {
    const [x, y] = flatten(point)
    return [W / 2 + k * (x - (hi + lo) / 2), H / 2 + k * (y - (top + bottom) / 2) - 3]
  }
  return { view, k }
}

type Props = {
  shelf: ShelfSurface
  pose: Pose | null
  origin?: V3
  selected: string
  pick: (id: string) => void
  face?: boolean
}
export function ShelfOrbit({ shelf, pose, origin, selected, pick, face = false }: Props) {
  const uid = useId()
  const [yaw, turn] = useState(24)
  const [elevation, tilt] = useState(26)
  const start = useRef<{
    x: number
    y: number
    yaw: number
    pitch: number
    dragged: boolean
    zone?: string
  } | null>(null)
  const { width: w, height: h, rows, cols, zones } = shelf
  const corners3 = corners(shelf)
  const depth = Math.min(w, h) * 0.09
  const camera = pose && !face ? pose.position : null
  const extents = [...corners3, ...(camera ? [camera] : []), ...(origin && !face ? [origin] : [])]
  const { view, k } = viewport(extents, face ? 0 : yaw, face ? 0 : elevation)
  const locations = (v: V3[]) => v.map((p) => coord(view(p))).join(' ')
  const [a, b, c, d] = corners3
  const back = (p: V3) => add(p, [0, 0, -depth])
  const { total, peak, values, unresolved: none } = shelfSummary(shelf)
  const photos = shelf.unit === 'photos'
  const step =
    [0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 25, 50, 100].find((s) => s * k >= 36) ?? 100
  const range = Array.from({ length: 37 }, (_, i) => (i - 18) * step)
  const line = (x: V3, y: V3) => 'M' + coord(view(x)) + 'L' + coord(view(y))
  const direction = (dx: number, dy: number, angle = yaw, pitch = elevation) => {
    turn(clamp(angle + dx, -57, 65))
    tilt(clamp(pitch + dy, 5, 67))
  }
  const mark = (a: V3, b: V3, text: string, off: Point) => {
    const p = view(a),
      q = view(b),
      [x, y] = center([p, q])
    const theta = (Math.atan2(q[1] - p[1], q[0] - p[0]) * 180) / Math.PI
    return (
      <text
        x={x + off[0]}
        y={y + off[1]}
        transform={'rotate(' + theta + ' ' + (x + off[0]) + ' ' + (y + off[1]) + ')'}
        fill="#b1c8e1"
        fontSize={14}
      >
        {text}
      </text>
    )
  }
  const cam = camera ? view(camera) : null
  const cameraBody = (camera: V3, p: Pose) => {
    const radius = 15 / k
    const point = (x: number, y: number, z: number): V3 =>
      add(camera, rotate(p.rotation, [x * radius, y * radius, z * radius]))
    const rect = (s: number, z: number): V3[] => [
      point(-s, s * 0.7, z),
      point(s, s * 0.7, z),
      point(s, -s * 0.7, z),
      point(-s, -s * 0.7, z),
    ]
    const body = rect(1, 2.2)
    const front = rect(1, 0.7)
    return (
      <g stroke="#cde4ff" strokeWidth={1.1} strokeLinejoin="round">
        <polygon points={locations(rect(0.68, 0))} fill="#37ead2" />
        {[0, 1, 2, 3].map((i) => (
          <polygon
            key={i}
            fill={i === 0 ? '#729ce4' : '#1a4096'}
            points={locations([front[i], front[(i + 1) % 4], body[(i + 1) % 4], body[i]])}
          />
        ))}
        <polygon points={locations(body)} fill="#436bfd" />
      </g>
    )
  }
  return (
    <div className={'shelf-orbit' + (face ? ' face' : '')}>
      <svg
        viewBox={'0 0 ' + W + ' ' + H}
        role="group"
        aria-label={face ? 'Front of shelf' : camera ? 'Orbit the shelf and camera' : 'Orbit the shelf'}
        tabIndex={face ? -1 : 0}
        onKeyDown={(e) => {
          if (face || e.altKey || e.ctrlKey || e.metaKey) return
          if (e.key === 'Home') {
            turn(24)
            tilt(26)
            e.preventDefault()
            return
          }
          if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) {
            e.preventDefault()
            direction(
              e.key === 'ArrowLeft' ? -5 : e.key === 'ArrowRight' ? 5 : 0,
              e.key === 'ArrowDown' ? -5 : e.key === 'ArrowUp' ? 5 : 0,
            )
          }
        }}
        onPointerDown={(e) => {
          if (e.button !== 0) return
          const zone =
            (e.target as SVGElement).closest('g[data-zone]')?.getAttribute('data-zone') ?? undefined
          start.current = { x: e.clientX, y: e.clientY, yaw, pitch: elevation, dragged: false, zone }
          e.currentTarget.setPointerCapture(e.pointerId)
        }}
        onPointerMove={(e) => {
          const s = start.current
          if (!s || !e.currentTarget.hasPointerCapture(e.pointerId)) return
          const x = e.clientX - s.x,
            y = e.clientY - s.y
          if (Math.hypot(x, y) > 4) s.dragged = true
          if (!face && s.dragged) direction(0.38 * x, -0.24 * y, s.yaw, s.pitch)
        }}
        onPointerCancel={() => {
          start.current = null
        }}
        onPointerUp={(e) => {
          if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
          const s = start.current
          if (s?.zone && !s.dragged) pick(s.zone)
          start.current = null
          e.currentTarget.releasePointerCapture(e.pointerId)
        }}
      >
        <defs>
          <pattern
            id={uid + '-gap-lines'}
            patternUnits="userSpaceOnUse"
            width={10}
            height={10}
            patternTransform="rotate(35)"
          >
            <rect width={10} height={10} fill="#1e304c" />
            <path d="M0 0V10" stroke="#405777" strokeWidth={4} />
          </pattern>
          <linearGradient id={uid + '-sight-cone'} x1="0%" y1="0%" x2="100%" y2="50%">
            <stop offset="0%" stopColor="#8de7ff" stopOpacity=".05" />
            <stop offset="100%" stopColor="#5784fe" stopOpacity=".32" />
          </linearGradient>
        </defs>
        {!face && (
          <>
            <path
              d={range
                .map(
                  (x) =>
                    line([x, 0, -step * 22], [x, 0, step * 22]) +
                    line([-step * 22, 0, x], [step * 22, 0, x]),
                )
                .join(' ')}
              fill="none"
              stroke="#6585b5"
              opacity=".20"
              strokeWidth="1"
            />
            <path
              d={line(d, [0, 0, step * 22]) + line(d, [step * 22, 0, 0])}
              fill="none"
              stroke="#aacaff"
              strokeDasharray="4 5"
              opacity=".36"
            />
            <polygon fill="#274571" stroke="#82aede" points={locations([a, b, back(b), back(a)])} />
            <polygon
              fill="#172f54"
              stroke="#92bfde"
              points={locations(yaw >= 0 ? [a, back(a), back(d), d] : [b, back(b), back(c), c])}
            />
          </>
        )}
        {camera && (
          <g fill={'url(#' + uid + '-sight-cone)'}>
            <polygon points={locations([a, b, camera])} />
            <polygon points={locations([c, d, camera])} />
            <polygon points={locations(yaw >= 0 ? [b, c, camera] : [a, d, camera])} />
          </g>
        )}
        <polygon points={locations(corners3)} fill="#102038" stroke="#bce3ff" strokeWidth={2} />
        {zones.map((item, i) => {
          const x = ((i % cols) * w) / cols,
            y = ((rows - Math.floor(i / cols) - 1) * h) / rows
          const points: V3[] = [
            [x, y, 0],
            [x + w / cols, y, 0],
            [x + w / cols, y + h / rows, 0],
            [x, y + h / rows, 0],
          ]
          const projected = points.map(view)
          const [cx, cy] = center(projected)
          const value = peak ? values[i] / peak : 0
          const [u, v] = projected
          const available = projected[1][0] - projected[0][0]
          const height = projected[0][1] - projected[3][1]
          const large = available > 45 && height > 45
          const size = Math.min(21, available * 0.34, height * 0.53)
          const label = none ? '?' : photos ? photoLabel(values[i]) : seconds(values[i])
          const share = photos && !none ? percent(values[i] / total, 1) : ''
          const caption = share ? label + ' · ' + share : label
          const heading = share && large ? item.id + ' · ' + share : item.id
          const maxWidth = (text: string) => available / (0.63 * text.length + 0.45)
          const { ink, background } = shelfPaint(value, none)
          return (
            <g
              key={item.id}
              role="button"
              aria-pressed={selected === item.id}
              aria-label={item.id + ' ' + item.name + ' ' + (none ? 'unresolved' : caption)}
              data-zone={item.id}
              tabIndex={0}
              onKeyDown={(e) => {
                if (['Enter', ' '].includes(e.key)) {
                  pick(item.id)
                  e.preventDefault()
                }
              }}
              onClick={(e) => {
                if (e.detail === 0) pick(item.id)
              }}
            >
              <title>{item.id + ' · ' + item.name + ' · ' + (none ? 'Unresolved' : caption)}</title>
              <polygon
                points={projected.map(coord).join(' ')}
                fill={none ? 'url(#' + uid + '-gap-lines)' : background}
                stroke={selected === item.id ? '#fff' : '#98c6ee'}
                strokeWidth={selected === item.id ? 3 : 1.1}
              />
              {size >= 9 && (
                <g
                  fill={ink}
                  transform={
                    'translate(' +
                    cx +
                    ' ' +
                    cy +
                    ') skewY(' +
                    (Math.atan2(v[1] - u[1], v[0] - u[0]) * 180) / Math.PI +
                    ')'
                  }
                >
                  <text
                    fontSize={large ? Math.min(14, maxWidth(heading)) : size}
                    fontWeight="550"
                    y={large ? -7 : 4}
                  >
                    {heading}
                  </text>
                  {large && (
                    <text
                      y={16}
                      fontWeight={650}
                      fontSize={Math.min(size, photos ? maxWidth(label) : available / 3.55)}
                    >
                      {label}
                    </text>
                  )}
                </g>
              )}
            </g>
          )
        })}
        {mark(d, c, Number(w.toFixed(3)) + ' m', [0, 26])}
        {mark(d, a, Number(h.toFixed(3)) + ' m', [-20, 0])}
        {camera && pose && cam && (
          <g pointerEvents="none">
            {corners3.map((v, i) => (
              <path
                key={i}
                d={line(v, camera)}
                fill="none"
                stroke="#68ddff"
                strokeWidth="1.5"
                opacity={i === 0 || i === 3 ? 0.48 : 0.85}
                strokeDasharray={i === 0 || i === 3 ? '5 5' : undefined}
              />
            ))}
            {origin && (
              <g>
                <circle
                  cx={view(origin)[0]}
                  cy={view(origin)[1]}
                  r={10}
                  fill="none"
                  stroke="#ffbd73"
                  strokeDasharray="3 3"
                  strokeWidth={2}
                />
                <path d={line(origin, camera)} stroke="#ffbd73" strokeWidth={3} />
              </g>
            )}
            {cameraBody(camera, pose)}
            <circle cx={cam[0]} cy={cam[1]} r={4} fill="#90fffb" stroke="#03333f" />
            <text x={cam[0]} y={cam[1] - 33} fill="white" fontWeight="550" fontSize={15}>
              Camera
            </text>
          </g>
        )}
        <circle cx={view(d)[0]} cy={view(d)[1]} r={4.5} fill="#fff" stroke="#3767ec" strokeWidth={2.5} />
      </svg>
      {!face && (
        <div className="orbit-tools">
          <span>
            <MoveHorizontal />
            Drag to orbit
          </span>
          <button
            onClick={() => {
              turn(24)
              tilt(26)
            }}
            aria-label="Reset camera diagram"
            title="Reset view"
          >
            <RotateCcw />
          </button>
        </div>
      )}
    </div>
  )
}
