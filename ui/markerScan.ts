/** All setup photos are processed in browser memory, separately from the study. */
import type { MarkResult } from './markerGeometry'
import { exampleFile, portable } from './portable'
import Scanner from './markerWorker?worker&inline'
import version from '../spatial/markers/version.json'

export const calibration = '/api/registration/'
export async function sampleCardImage(signal: AbortSignal) {
  const path = calibration + 'setup.png'
  if (portable) return exampleFile(path, 'setup.png', signal)
  const response = await fetch(path, { signal })
  if (!response.ok) throw Error('Sample setup image unavailable.')
  return new File([await response.blob()], 'setup.png', { type: 'image/png' })
}

async function scanner(signal: AbortSignal) {
  const path = calibration + 'scanner.wasm'
  const source = portable
    ? await exampleFile(path, 'scanner.wasm', signal)
    : await fetch(path, { signal })
  const bytes = await source.arrayBuffer()
  const hash = await crypto.subtle.digest('SHA-256', bytes)
  if (
    Array.from(new Uint8Array(hash), (v) => v.toString(16).padStart(2, '0')).join('') !== version.sha256
  )
    throw Error('Could not verify the QR module. Check the app version.')
  return bytes
}
export type InputImage = { image: ArrayBuffer; preview: string; width: number; height: number }
export type Scanned = MarkResult & { attempts: number }
export async function prepareMarks(
  file: File,
  media: { width: number; height: number },
): Promise<InputImage> {
  if (!['image/jpeg', 'image/png'].includes(file.type) || !file.size || file.size > 16 * 1024 * 1024)
    throw Error('Choose one JPEG or PNG up to 16 MiB.')
  return prepareFrame(file, media)
}

export async function prepareFrame(
  file: Blob,
  media: { width: number; height: number },
): Promise<InputImage> {
  const input = await createImageBitmap(file, { imageOrientation: 'from-image' }).catch(() => {
    throw Error('This setup image could not be opened.')
  })
  try {
    const { width: w, height: h } = input
    if (w * h > 26000000) throw Error('Resize this photo to at most 26 megapixels.')
    if (Math.abs(w * media.height - h * media.width) > 2 * Math.max(w, h, media.width, media.height))
      throw Error('The setup image and study have different shapes. Use the same camera framing.')
    const ratio = Math.min(1, 1920 / Math.max(w, h))
    const width = Math.round(w * ratio),
      height = Math.round(h * ratio)
    if (Math.min(width, height) < 96)
      throw Error('The setup image is too small. Include all four cards in one frame.')
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const context = canvas.getContext('2d', { alpha: false, willReadFrequently: true })
    if (!context) throw Error('Enable canvas support for QR calibration.')
    context.fillStyle = 'white'
    context.fillRect(0, 0, width, height)
    context.imageSmoothingQuality = 'high'
    context.drawImage(input, 0, 0, width, height)
    const rgba = context.getImageData(0, 0, width, height).data
    const gray = new Uint8Array(width * height)
    for (let i = 0; i < gray.length; i++) {
      const s = i * 4
      gray[i] = (77 * rgba[s] + 150 * rgba[s + 1] + 29 * rgba[s + 2] + 128) >> 8
    }
    return { width, height, image: gray.buffer, preview: canvas.toDataURL('image/jpeg', 0.94) }
  } finally {
    input.close()
  }
}

export async function scanFrame(
  { image, width, height }: InputImage,
  signal: AbortSignal,
): Promise<Scanned> {
  const binary = await scanner(signal)
  signal.throwIfAborted()
  return new Promise((resolve, reject) => {
    const worker = new Scanner()
    const clean = () => {
      worker.terminate()
      window.clearTimeout(timer)
      signal.removeEventListener('abort', abort)
    }
    const abort = () => {
      clean()
      reject(Error('The scan was cancelled.'))
    }
    const failure = () => {
      clean()
      reject(Error('QR scanning is unavailable. Mark the corners directly on the shelf.'))
    }
    const timer = window.setTimeout(failure, 15000)
    signal.addEventListener('abort', abort, { once: true })
    worker.onerror = failure
    worker.onmessageerror = failure
    worker.onmessage = (e) => {
      if (!e.data) {
        failure()
        return
      }
      clean()
      resolve(e.data)
    }
    try {
      worker.postMessage({ binary, image, width, height }, [binary, image])
    } catch {
      failure()
    }
  })
}
