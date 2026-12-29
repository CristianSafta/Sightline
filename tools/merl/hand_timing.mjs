// Node 24 runs the exact TypeScript function used by the browser. The replay
// receives anonymous relative sample times and indices, never the labels.
import { readFileSync } from 'node:fs'
import { handPictures } from '../../ui/handPictures.ts'

const trials = JSON.parse(readFileSync(0, 'utf8'))
const replies = trials.map(({ clock, marks }) =>
  marks.map(([arrive, leave]) =>
    handPictures(clock, { first: 0, arrive, leave, last: clock.length - 1 }),
  ),
)
process.stdout.write(JSON.stringify(replies))
