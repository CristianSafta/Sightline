/** The worker receives only luminance and a verified local WebAssembly binary. */
import init from '../spatial/markers/sightline_marks.js'
import { scanMarks } from './markerGeometry'

self.onmessage = async ({
  data,
}: {
  data: { binary: ArrayBuffer; image: ArrayBuffer; width: number; height: number }
}) => {
  try {
    const api = await init({ module_or_path: data.binary })
    const result = scanMarks(api, new Uint8Array(data.image), data.width, data.height)
    self.postMessage(result)
  } catch {
    self.postMessage(null)
  }
}
