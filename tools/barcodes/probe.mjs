import { readPack as first } from '../../ui/packReader.ts?one'
import { readPack } from '../../ui/packReader.ts'
import { decodeBase64 } from '../../ui/portable'

window.scan = async (data) => {
  const file = new File([decodeBase64(data)], 'sample.jpg', { type: 'image/jpeg', lastModified: 0 })
  const run = async (method) => {
    try {
      return await method(file)
    } catch {
      return null
    }
  }
  return [await run(first), await run(readPack)]
}
