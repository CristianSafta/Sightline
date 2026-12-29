/** Only the static build aliases the inline URL and reader entry here.
 * The reader consumes the live URL binding when it runs, after verification.
 */
import { exampleFile } from '../ui/portable'
import { readPack as decode } from '../ui/packReader'
export { gtin } from '../ui/packReader'

let url = ''
let loading
export { url as default }

async function load() {
  const binary = await exampleFile('/api/reader.wasm', 'reader.wasm')
  url = await new Promise((resolve, reject) => {
    const stream = new FileReader()
    stream.onload = () => resolve(stream.result)
    stream.onerror = stream.onabort = () => reject(stream.error)
    stream.readAsDataURL(binary)
  })
}

export async function readPack(file) {
  if (!url) {
    try {
      await (loading ??= load())
    } catch {
      loading = undefined
      throw Error('Could not load the local scanner. Check your connection or enter the digits by hand.')
    }
  }
  return decode(file)
}
