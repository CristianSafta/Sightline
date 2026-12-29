import { exampleFile, portable } from './portable'

/** Tie the bytes on screen to a particular recorded reading across all three builds. */
export async function checked(
  src: { file: string; sha256: string },
  signal?: AbortSignal,
  base: '/api/interactions/' | '/api/photo-study/demo/' = '/api/interactions/',
) {
  const path = base + src.file
  const blob = portable
    ? await exampleFile(path, src.file, signal)
    : await fetch(path, { signal, mode: 'same-origin', redirect: 'error' }).then((r) => {
        if (!r.ok) throw Error('The inspection image did not load.')
        return r.blob()
      })
  if (!globalThis.crypto?.subtle) throw Error('Open the demo locally or over HTTPS to check the photo.')
  const digest = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer())
  const hash = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
  if (hash !== src.sha256)
    throw Error('The photo does not match the saved reading. Reload the complete build.')
  return blob
}
