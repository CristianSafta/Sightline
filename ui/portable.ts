import { gunzipSync } from 'fflate'

/** Both reviewer builds use the packaged data snapshot. Only the static site
 * loads large assets on demand, from the same origin as its page. */
type PublishedFile = { file: string; type: string; bytes: number; preview?: string }
type Binary = { type: string; encoding?: 'gzip' } & ({ data: string } | { base85: string })
type Package = {
  json: Record<string, unknown>
  assets: Record<string, Binary>
  files?: Record<string, PublishedFile>
}
const embedded = typeof document === 'undefined' ? null : document.getElementById('sightline-demo')
const bundle: Package | null = embedded ? JSON.parse(embedded.textContent || 'null') : null
export const portable = bundle !== null
export const hosted = !!bundle?.files
const urls = new Map<string, string>()

export function packagedData<T>(path: string): T {
  if (!bundle || !Object.hasOwn(bundle.json, path))
    throw new Error('This data is unavailable in the review build.')
  return bundle.json[path] as T
}

export function decodeBase64(data: string): Uint8Array<ArrayBuffer> {
  if ('fromBase64' in Uint8Array && typeof Uint8Array.fromBase64 === 'function')
    return Uint8Array.fromBase64(data)

  // Older browsers: avoid Uint8Array.from's per-character iterator for multi-MB clips.
  const raw = atob(data)
  const bytes = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
  return bytes
}

/** Python b85encode with '<' replaced by ':' for inert HTML script blocks. */
function decodeBase85(id: string) {
  const text = document.getElementById(id)?.textContent
  if (text == null) throw Error('The embedded sample is missing.')
  const alphabet =
    '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;:=>?@^_`{|}~'
  const digits = new Uint8Array(128)
  for (let i = 0; i < alphabet.length; i++) digits[alphabet.charCodeAt(i)] = i
  // Pad once to keep the inner loop on complete big-endian words for multi-MB clips.
  const words = Math.ceil(text.length / 5)
  const padded = text.padEnd(words * 5, '~')
  const bytes = new Uint8Array(words * 4)
  const view = new DataView(bytes.buffer)
  for (let i = 0, j = 0; i < padded.length; i += 5, j += 4) {
    const word =
      digits[padded.charCodeAt(i)] * 85 ** 4 +
      digits[padded.charCodeAt(i + 1)] * 85 ** 3 +
      digits[padded.charCodeAt(i + 2)] * 85 ** 2 +
      digits[padded.charCodeAt(i + 3)] * 85 +
      digits[padded.charCodeAt(i + 4)]
    view.setUint32(j, word)
  }
  return bytes.subarray(0, Math.floor((text.length * 4) / 5))
}

function decode(binary: Binary) {
  const bytes = 'base85' in binary ? decodeBase85(binary.base85) : decodeBase64(binary.data)
  const content = binary.encoding === 'gzip' ? new Uint8Array(gunzipSync(bytes)) : bytes
  return new Blob([content], { type: binary.type })
}
/** Load a practice photo directly from the embedded bytes, even with connect-src 'none'. */
export function embeddedFile(path: string, name: string): File {
  if (!bundle || !Object.hasOwn(bundle.assets, path))
    throw new Error('This sample is unavailable in this build.')
  const binary = bundle.assets[path]
  return new File([decode(binary)], name, { type: binary.type })
}

function publication(path: string) {
  const files = bundle?.files
  return files && Object.hasOwn(files, path) ? files[path] : undefined
}

function locationFor(file: string) {
  if (!/^media\/[a-f0-9]{64}\.(?:jpg|jpeg|webp|mp4|wasm|png|pdf|txt)$/.test(file))
    throw Error('The example file path is invalid.')
  return new URL(file, window.location.href).href
}

/** A thumbnail is for the film strip only. Guides, exports and model inputs
 * always read the original synthetic file. No operator input reaches this path. */
export function thumbnail(path: string) {
  const preview = publication(path)?.preview
  return preview ? locationFor(preview) : asset(path)
}

export async function exampleFile(path: string, name: string, signal?: AbortSignal) {
  const file = publication(path)
  if (!file) return embeddedFile(path, name)
  const response = await fetch(locationFor(file.file), {
    signal,
    mode: 'same-origin',
    credentials: 'omit',
    redirect: 'error',
    referrerPolicy: 'no-referrer',
  })
  if (!response.ok) throw Error('The example is unavailable. Check the connection and retry.')
  const bytes = await response.arrayBuffer()
  const expected = file.file.slice(6, 70)
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  const actual = Array.from(hash, (v) => v.toString(16).padStart(2, '0')).join('')
  signal?.throwIfAborted()
  if (bytes.byteLength !== file.bytes || actual !== expected)
    throw Error('The example does not match this build. Reload the complete site.')
  return new File([bytes], name, { type: file.type })
}
export function asset(path: string) {
  if (!bundle) return path
  const file = publication(path)
  if (file) return locationFor(file.file)
  const cached = urls.get(path)
  if (cached) return cached
  const binary = bundle.assets[path]
  let blob: Blob
  if (binary) {
    blob = decode(binary)
  } else if (Object.hasOwn(bundle.json, path)) {
    blob = new Blob([JSON.stringify(bundle.json[path], null, 2)], { type: 'application/json' })
  } else return ''
  const url = URL.createObjectURL(blob)
  urls.set(path, url)
  return url
}

export function downloadJson(data: unknown, filename: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
  )
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}
