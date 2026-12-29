/** Offline position join. No client, credentials, network calls or image files. */
import { readFileSync, statSync } from 'node:fs'
import { locate, readMapJson, maxLookupBytes, validate } from '../ui/domain.ts'

const demo = new URL('../docs/domain-example.json', import.meta.url)
const usage =
  'node scripts/map-product.mjs --demo [top|bottom|partial|missing] | INPUT.json [RAW-POSITIONS.json]'
function read(path) {
  const stat = statSync(path)
  if (!stat.isFile() || stat.size > maxLookupBytes) throw Error('Choose a file up to 128 KiB.')
  return readMapJson(readFileSync(path))
}
function run(args) {
  if (args.length < 1 || args.length > 2) throw Error(usage)
  const [file, extra] = args
  const isSample = file === '--demo'
  const input = validate(read(isSample ? demo : file))
  if (isSample && extra !== undefined) {
    if (!['top', 'bottom', 'partial', 'missing'].includes(extra)) throw Error(usage)
    input.lookup.sku = extra
  } else if (extra !== undefined) {
    if (Object.keys(input.positions).length)
      throw Error('Use an empty positions object to include a separate raw response.')
    input.positions = read(extra)
  }
  const output = locate(input)
  process.stdout.write(JSON.stringify(output, null, 2) + '\n')
  if (!output.zone) process.exitCode = 2
}
try {
  run(process.argv.slice(2))
} catch (e) {
  console.error(e.code ? 'Could not open a location input file.' : e.message)
  process.exitCode = 1
}
