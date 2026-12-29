/** Only lens and image correspondences cross this boundary. No encoder readings. */
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'
import { createSolver } from '../../ui/pose.ts'

const bytes = readFileSync('spatial/sightline_pose.wasm')
const pinned = JSON.parse(readFileSync('spatial/version.json', 'utf8'))
assert.equal(createHash('sha256').update(bytes).digest('hex'), pinned.sha256)
const solve = await createSolver(bytes)
const cases = JSON.parse(readFileSync(0, 'utf8'))
const solved = cases.map((input) => solve(input))
console.log(JSON.stringify(solved))
