/**
 * A self-contained shelf in binary glTF 2.0. One mesh per zone allows spatial
 * selection. Its label texture is drawn from totals alone, with no image input.
 */
type Grid = {
  width: number
  height: number
  rows: number
  cols: number
  method: string
}
type Zone = { id: string; name: string }

export type ShelfMap = Grid & {
  unit?: 'time'
  zones: (Zone & { duration_ms: number })[]
  duration_ms: number
  off_ms: number
  unknown_ms: number
  synthetic: boolean
}

export type PhotoShelfMap = Grid & {
  unit: 'photos'
  zones: (Zone & { count: number })[]
  photos: number
  on_shelf: number
  off: number
  unknown: number
  selected?: number
  synthetic: true | null
}

export type ShelfSurface = ShelfMap | PhotoShelfMap

type XYZ = [number, number, number]
const size = (n: number) => Number.isFinite(n) && n >= 0.1 && n <= 20
const count = (n: number) => Number.isInteger(n) && n >= 1 && n <= 4
const time = (n: number) => Number.isInteger(n) && n >= 0 && n <= 45000
const pictureCount = (n: number) => Number.isInteger(n) && n >= 0 && n <= 100
const label = (s: string) => typeof s === 'string' && s.length <= 160

/** Copy only the public fields, including on each nested record, before awaiting anything. */
function snapshot(source: ShelfSurface): ShelfSurface {
  const { width, height, rows, cols, method } = source
  if (!size(width) || !size(height) || !count(rows) || !count(cols))
    throw Error('Check the shelf dimensions and grid.')
  if (
    !Array.isArray(source.zones) ||
    source.zones.length !== rows * cols ||
    !label(method) ||
    !method.trim()
  )
    throw Error('Incomplete shelf report.')
  const grid = { width, height, rows, cols, method }
  const ids = Array.from(
    { length: rows * cols },
    (_, i) => String.fromCharCode(65 + Math.floor(i / cols)) + (1 + (i % cols)),
  )
  if (source.unit === 'photos') {
    const { photos, on_shelf, off, unknown, selected, synthetic } = source
    if (synthetic !== null && synthetic !== true) throw Error('Unknown photo source.')
    const zones = ids.map((id) => {
      const item = source.zones.find((z) => z?.id === id)
      if (!item || !label(item.name) || !pictureCount(item.count))
        throw Error('A zone or its assigned photo count is missing.')
      return { id, name: item.name, count: item.count }
    })
    if (
      !photos ||
      ![photos, on_shelf, off, unknown].every(pictureCount) ||
      (selected !== undefined && (!pictureCount(selected) || selected < photos)) ||
      on_shelf + off + unknown !== photos ||
      zones.reduce((sum, z) => sum + z.count, 0) !== on_shelf
    )
      throw Error('Shelf counts do not add up to the analyzed photos.')
    return { ...grid, unit: 'photos', zones, photos, on_shelf, off, unknown, selected, synthetic }
  }
  const { duration_ms, off_ms, unknown_ms, synthetic } = source
  if ((source.unit !== undefined && source.unit !== 'time') || typeof synthetic !== 'boolean')
    throw Error('Incomplete shelf report.')
  const zones = ids.map((id) => {
    const item = source.zones.find((z) => z?.id === id)
    if (!item || !label(item.name) || !time(item.duration_ms))
      throw Error('A zone or its assigned time is missing.')
    return { id, name: item.name, duration_ms: item.duration_ms }
  })
  if (
    !duration_ms ||
    ![duration_ms, off_ms, unknown_ms].every(time) ||
    zones.reduce((sum, z) => sum + z.duration_ms, off_ms + unknown_ms) !== duration_ms
  )
    throw Error('Shelf times do not add up to the clip duration.')
  return { ...grid, zones, duration_ms, off_ms, unknown_ms, synthetic }
}

/** Use the same denominator and colour scale in both shelf views and the exported texture. */
export function shelfSummary(s: ShelfSurface) {
  const total = s.unit === 'photos' ? s.photos : s.duration_ms
  const unknown = s.unit === 'photos' ? s.unknown : s.unknown_ms
  const values = s.unit === 'photos' ? s.zones.map((z) => z.count) : s.zones.map((z) => z.duration_ms)
  return { total, values, peak: Math.max(...values), unresolved: unknown === total }
}
export const photoLabel = (n: number) => n + (n === 1 ? ' photo' : ' photos')

export function shelfPaint(ratio: number, unresolved: boolean) {
  const from = [12, 35, 75]
  const to = [78, 231, 248]
  const rgb = unresolved ? [44, 59, 81] : from.map((c, i) => Math.round(c + (to[i] - c) * ratio))
  // Choose the foreground with greater WCAG contrast against this colour.
  const light = rgb.reduce((v, c, i) => {
    const n = c / 255
    return v + [0.2126, 0.7152, 0.0722][i] * (n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4)
  }, 0)
  return { background: 'rgb(' + rgb.join(',') + ')', ink: light > 0.179 ? '#000000' : '#ffffff' }
}

function seconds(ms: number) {
  return (ms / 1000).toFixed(ms % 10 ? 3 : ms % 100 ? 2 : 1) + ' s'
}

function panel(s: Grid) {
  // A bounded central label area prevents type stretching on long, thin strips.
  const aspect = s.width / s.cols / (s.height / s.rows)
  const face = Math.max(0.8, Math.min(2.4, aspect))
  return {
    w: Math.round(512 * Math.min(face, 1)),
    h: Math.round(512 / Math.max(face, 1)),
    xScale: Math.max(1, aspect / face),
    yScale: Math.max(1, face / aspect),
  }
}

function atlas(s: ShelfSurface, summary = shelfSummary(s)) {
  const { values, total, peak, unresolved } = summary
  const canvas = document.createElement('canvas')
  const { w, h } = panel(s)
  // Retain mipmap support on viewers limited to power-of-two textures.
  canvas.width = 2 ** Math.ceil(Math.log2(w * s.cols))
  canvas.height = 2 ** Math.ceil(Math.log2(h * s.rows))
  const pen = canvas.getContext('2d', { alpha: false })
  if (!pen) throw Error('A canvas is needed to draw the shelf labels.')
  pen.scale(canvas.width / (w * s.cols), canvas.height / (h * s.rows))
  s.zones.forEach((cell, i) => {
    const { background, ink } = shelfPaint(peak ? values[i] / peak : 0, unresolved)
    pen.save()
    pen.translate(w * (i % s.cols), h * Math.floor(i / s.cols))
    pen.beginPath()
    pen.rect(0, 0, w, h)
    pen.clip()
    pen.fillStyle = '#0a1831'
    pen.fillRect(0, 0, w, h)
    const u = Math.min(w, h)
    const edge = Math.ceil(0.006 * u)
    pen.fillStyle = background
    pen.fillRect(edge, edge, w - 2 * edge, h - 2 * edge)
    pen.fillStyle = ink
    if (unresolved) {
      pen.globalAlpha = 0.055
      pen.save()
      pen.rotate(Math.PI / 4)
      for (let x = 0; x < w + h; x += u * 0.07) pen.fillRect(x, -w, u * 0.017, w + h)
      pen.restore()
      pen.globalAlpha = 1
    }
    pen.textBaseline = 'middle'
    const padding = 0.08 * u
    const font = (height: number, weight = 640) => {
      pen.font = weight + ' ' + height + 'px Inter, system-ui, sans-serif'
    }
    font(0.092 * u, 740)
    pen.fillText(cell.id, padding, h * 0.18)
    const x = padding + pen.measureText(cell.id).width + u * 0.065
    const available = w - padding - x
    font(0.083 * u)
    let name = cell.name.trim()
    if (pen.measureText(name).width > available) {
      const chars = Array.from(name)
      while (chars.length && pen.measureText(chars.join('') + '…').width > available) chars.pop()
      name = chars.join('') + '…'
    }
    pen.fillText(name, x, h * 0.18)
    const caption = unresolved
      ? 'Unresolved'
      : s.unit === 'photos'
        ? photoLabel(values[i])
        : seconds(values[i])
    font(0.242 * u, 720)
    const factor = Math.min(1, (w - 2 * padding) / pen.measureText(caption).width)
    font(0.242 * u * factor, 720)
    pen.fillText(caption, padding, h * 0.5)
    font(0.083 * u, 570)
    if (unresolved) pen.fillText('No estimate', padding, h * 0.82)
    else {
      const share = values[i] / total
      const shareLabel =
        share > 0 && share < 0.001
          ? '<0.1%'
          : share > 0.999 && share < 1
            ? '>99.9%'
            : (100 * share).toFixed(1) + '%'
      const bar = w - 2 * padding - pen.measureText('>99.9%').width - u * 0.068
      pen.fillText(shareLabel, w - padding - pen.measureText(shareLabel).width, h * 0.82)
      pen.globalAlpha = 0.23
      pen.fillRect(padding, h * 0.82 - 0.015 * u, bar, 0.03 * u)
      pen.globalAlpha = 1
      pen.fillRect(padding, h * 0.82 - 0.015 * u, bar * share, 0.03 * u)
    }
    pen.restore()
  })
  return canvas
}

async function encode(canvas: HTMLCanvasElement) {
  const png = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(Error('Could not encode the shelf labels.'))),
      'image/png',
    )
  })
  return new Uint8Array(await png.arrayBuffer())
}

// In very long cells, extend the outer colour into the wings while preserving
// the text's aspect ratio and the metric perimeter of the entire shelf.
function stops(scale: number) {
  if (scale <= 1.01)
    return [
      [0, 0],
      [1, 1],
    ]
  const e = 0.02 / scale
  const a = 0.5 - 0.48 / scale
  return [
    [0, 0],
    [e, 0.019],
    [a, 0.02],
    [1 - a, 0.98],
    [1 - e, 0.981],
    [1, 1],
  ]
}

/** Map the entire canvas from top left to bottom right onto a calibrated quadrilateral. */
export function shelfFace(source: ShelfSurface): HTMLCanvasElement {
  const s = snapshot(source)
  const image = atlas(s)
  const { xScale, yScale } = panel(s)
  const knots = stops(Math.max(xScale, yScale))
  if (knots.length === 2) return image
  // On very long cells the GLB stretches only the margins. Apply those
  // same UV coordinates now, so the UI can project a single rectangle.
  const preview = document.createElement('canvas')
  preview.width = image.width
  preview.height = image.height
  const pen = preview.getContext('2d', { alpha: false })
  if (!pen) throw Error('A canvas is needed to project the shelf labels.')
  const horizontal = xScale > yScale
  const n = horizontal ? s.cols : s.rows
  const length = (horizontal ? image.width : image.height) / n
  for (let i = 0; i < n; i++)
    for (let j = 1; j < knots.length; j++) {
      const [x0, u0] = knots[j - 1],
        [x1, u1] = knots[j]
      const src = (i + u0) * length,
        span = (u1 - u0) * length
      const dest = Math.round((i + x0) * length)
      const extent = Math.round((i + x1) * length) - dest
      if (extent === 0) continue
      if (horizontal) pen.drawImage(image, src, 0, span, image.height, dest, 0, extent, image.height)
      else pen.drawImage(image, 0, src, image.width, span, 0, dest, image.width, extent)
    }
  return preview
}

type Face = { positions: number[]; texture: number[]; normals: number[] }
const triangles = [0, 1, 2, 0, 2, 3]
function front(s: Grid, i: number): Face {
  const row = Math.floor(i / s.cols),
    col = i % s.cols
  const face: Face = { positions: [], texture: [], normals: [] }
  const { xScale, yScale } = panel(s)
  const x = stops(xScale),
    y = stops(yScale)
  for (let j = 1; j < x.length; j++)
    for (let k = 1; k < y.length; k++) {
      const vertices = [
        [j - 1, k - 1],
        [j - 1, k],
        [j, k],
        [j, k - 1],
      ]
      for (const v of triangles) {
        const [dx, u] = x[vertices[v][0]]
        const [dy, t] = y[vertices[v][1]]
        face.positions.push(
          (s.width * (col + dx)) / s.cols,
          (s.height * (s.rows - row - dy)) / s.rows,
          0,
        )
        face.texture.push((col + u) / s.cols, (row + t) / s.rows)
        face.normals.push(0, 0, 1)
      }
    }
  return face
}

function backing({ width: w, height: h }: Grid): Face {
  const z = -Math.min(0.02, 0.015 * w, 0.015 * h)
  const face: Face = { positions: [], texture: [], normals: [] }
  function quad(normal: XYZ, ...vertices: XYZ[]) {
    for (const v of triangles) {
      face.positions.push(...vertices[v])
      face.normals.push(...normal)
    }
  }
  quad([0, 0, -1], [0, 0, z], [0, h, z], [w, h, z], [w, 0, z])
  quad([0, -1, 0], [0, 0, z], [w, 0, z], [w, 0, 0], [0, 0, 0])
  quad([0, 1, 0], [0, h, 0], [w, h, 0], [w, h, z], [0, h, z])
  quad([-1, 0, 0], [0, 0, z], [0, 0, 0], [0, h, 0], [0, h, z])
  quad([1, 0, 0], [w, 0, 0], [w, 0, z], [w, h, z], [w, h, 0])
  return face
}

const padded = (length: number) => Math.ceil(length / 4) * 4

/** glTF 2.0 section 4.4. Chunk starts are 4-byte aligned and all headers little-endian. */
function packageGlb(json: object, chunks: Uint8Array[], size: number) {
  const data = new TextEncoder().encode(JSON.stringify(json))
  const binary = 20 + padded(data.length)
  const out = new Uint8Array(binary + 8 + padded(size))
  const header = new DataView(out.buffer)
  function put(at: number, value: number) {
    header.setUint32(at, value, true)
  }
  put(0, 0x46546c67) // glTF
  put(4, 2)
  put(8, out.length)
  put(12, padded(data.length))
  put(16, 0x4e4f534a) // JSON
  out.set(data, 20)
  out.fill(32, 20 + data.length, binary)
  put(binary, padded(size))
  put(binary + 4, 0x004e4942) // BIN
  let next = binary + 8
  for (const chunk of chunks) {
    out.set(chunk, next)
    next += padded(chunk.length)
  }
  return new Blob([out], { type: 'model/gltf-binary' })
}

export async function makeShelfGlb(source: ShelfSurface): Promise<Blob> {
  const { json, pack } = await shelfAsset(source, 'full')
  return pack(json)
}

/** Share the validated local geometry and embedded texture across both exports. */
export async function shelfAsset(source: ShelfSurface, labels: 'full' | 'ids') {
  const s = snapshot(source)
  // Scrub the copy before painting. Removing names from JSON alone leaves them in the PNG.
  if (labels === 'ids') for (const zone of s.zones) zone.name = ''
  const summary = shelfSummary(s)
  const { total, peak, unresolved } = summary
  const texture = await encode(atlas(s, summary))
  const chunks: Uint8Array[] = []
  const bufferViews: object[] = []
  const accessors: object[] = []
  let length = 0
  function append(bytes: Uint8Array, vertex: boolean) {
    const index = bufferViews.length
    chunks.push(bytes)
    bufferViews.push({
      buffer: 0,
      byteOffset: length,
      byteLength: bytes.length,
      ...(vertex ? { target: 34962 } : {}),
    })
    length += padded(bytes.length)
    return index
  }
  function attribute(values: number[], kind: 'VEC2' | 'VEC3', position = false) {
    const data = new Uint8Array(values.length * 4)
    const view = new DataView(data.buffer)
    values.forEach((n, i) => view.setFloat32(i * 4, n, true))
    const bounds = (fn: typeof Math.min) =>
      [0, 1, 2].map((k) => Math.fround(fn(...values.filter((_, i) => i % 3 === k))))
    const index = accessors.length
    accessors.push({
      bufferView: append(data, true),
      type: kind,
      count: values.length / (kind === 'VEC3' ? 3 : 2),
      componentType: 5126,
      ...(position ? { min: bounds(Math.min), max: bounds(Math.max) } : {}),
    })
    return index
  }
  const meshes = [...s.zones.map((_, i) => front(s, i)), backing(s)].map((face) => ({
    primitives: [
      {
        material: face.texture.length ? 0 : 1,
        attributes: {
          POSITION: attribute(face.positions, 'VEC3', true),
          NORMAL: attribute(face.normals, 'VEC3'),
          ...(face.texture.length ? { TEXCOORD_0: attribute(face.texture, 'VEC2') } : {}),
        },
      },
    ],
  }))
  const nodes = [
    ...s.zones.map((z, i) => ({
      name: z.id,
      mesh: i,
      extras:
        'count' in z
          ? { ...z, share_of_photos: z.count / total }
          : { ...z, share_of_clip: z.duration_ms / total },
    })),
    { name: 'Backing', mesh: s.zones.length },
  ]
  const image = append(texture, false)
  const json = {
    asset: { version: '2.0', generator: 'Sightline' },
    extensionsUsed: ['KHR_materials_unlit'],
    scene: 0,
    scenes: [
      {
        nodes: nodes.map((_, i) => i),
        extras: {
          schema: s.unit === 'photos' ? 'sightline-photo-shelf/1' : 'sightline-shelf/1',
          width_m: s.width,
          height_m: s.height,
          rows: s.rows,
          cols: s.cols,
          origin: 'bottom left',
          axes: ['right facing display', 'up', 'into aisle'],
          method: s.method,
          synthetic: s.synthetic,
          ...(s.unit === 'photos'
            ? {
                unit: s.unit,
                photos: s.photos,
                on_shelf: s.on_shelf,
                off: s.off,
                unknown: s.unknown,
                ...(s.selected === undefined
                  ? {}
                  : { selected: s.selected, skipped: s.selected - s.photos }),
              }
            : {
                duration_ms: s.duration_ms,
                off_ms: s.off_ms,
                unknown_ms: s.unknown_ms,
                on_shelf_ms: s.duration_ms - s.off_ms - s.unknown_ms,
              }),
          unresolved,
          scale: {
            colour: 'Interpolate encoded sRGB channels from zero to the largest assigned share',
            maximum_share: peak / total,
            low: '#0c234b',
            high: '#4ee7f8',
            bars:
              s.unit === 'photos'
                ? 'Fraction of analyzed photos including unknown'
                : 'Fraction of total clip time including unknown',
          },
        },
      },
    ],
    nodes,
    meshes,
    accessors,
    bufferViews,
    buffers: [{ byteLength: length }],
    images: [{ mimeType: 'image/png', bufferView: image }],
    samplers: [{ wrapS: 33071, wrapT: 33071, magFilter: 9729, minFilter: 9987 }],
    textures: [{ sampler: 0, source: 0 }],
    materials: [
      {
        extensions: { KHR_materials_unlit: {} },
        pbrMetallicRoughness: { baseColorTexture: { index: 0 }, metallicFactor: 0, roughnessFactor: 1 },
      },
      {
        pbrMetallicRoughness: {
          baseColorFactor: [0.015, 0.033, 0.076, 1],
          metallicFactor: 0,
          roughnessFactor: 0.72,
        },
      },
    ],
  }
  return { json, pack: (model: object) => packageGlb(model, chunks, length) }
}
