// Rebuild the actual TypeScript exporter and have a different implementation
// recheck each file. Synthetic counts only. Nothing is read from a library.
import { spawnSync } from 'node:child_process'
import { build } from 'vite'
const bundle = await build({
  configFile: false,
  logLevel: 'error',
  build: { write: false, lib: { entry: 'ui/visitCompare.ts', formats: ['es'] } },
})
const chunk = (Array.isArray(bundle) ? bundle[0] : bundle).output.find((x) => x.type === 'chunk')
const { comparisonFile, choices } = await import(
  'data:text/javascript;base64,' + Buffer.from(chunk.code).toString('base64')
)
let seed = 311372
function random(n) {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
  return Math.floor((n * seed) / 4294967296)
}
function table(n) {
  const counts = new Map()
  for (let i = 0; i < n; i++) {
    const look = 'ABXU'[random(4)],
      reach = 'ABNU'[random(4)],
      item = 'RHSU'[random(4)]
    const code = look + reach + item
    if (!counts.has(code)) counts.set(code, { look, reach, item, n: 0 })
    counts.get(code).n++
  }
  return { reader: 'operator', source: 'local', counts: [...counts.values()] }
}
const rows = []
for (let n = 0; n < 240; n++) {
  const a = random(18) + 1,
    b = random(18) + 1,
    x = table(a),
    y = table(b)
  for (const key of choices) rows.push(comparisonFile(x, y, key, random(a + b + 1)))
}
for (const key of choices) rows.push(comparisonFile(table(1000), table(1000), key, 1000))
rows.push(
  comparisonFile(
    { source: 'local', reader: 'operator', counts: [{ look: 'A', reach: 'B', item: 'H', n: 1000 }] },
    { source: 'local', reader: 'operator', counts: [{ look: 'A', reach: 'A', item: 'R', n: 1000 }] },
    'return',
    570,
  ),
)

const python =
  process.argv[2] ?? (process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
const checker = `
import sys
from collections import Counter
from scripts.visit_comparison import RULES, parse
checks=Counter()
for index,raw in enumerate(sys.stdin.buffer,1):
    try:
        checks[parse(raw)["question"]]+=1
    except Exception as exc:
        raise ValueError(f"Failed comparison {index}") from exc
if set(checks)!=set(RULES) or min(checks.values())!=241 or checks.total()!=1929:
    raise ValueError(f"Incomplete batch {checks}")
print(f"Recounted {checks.total()} comparisons across {len(checks)} questions.")
`
const run = spawnSync(python, ['-B', '-S', '-c', checker], {
  input: rows.map((x) => JSON.stringify(x)).join('\n') + '\n',
  encoding: 'utf8',
})
if (run.error) throw run.error
if (run.status !== 0) throw new Error(run.stderr || 'Comparison check failed.')
console.log(run.stdout.trim())
