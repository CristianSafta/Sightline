/** Compose an independently declared shelf plan with an aggregate, fixed-camera report.
 * All estimates remain zone-level counts, including in the presence of a product lookup.
 */
import { periodIssue, validateCounts, type Comparable } from './comparison'
import { derive, inDomain, locate, reasons, validate, type Mapping, type Basis } from './domain'
import { checkedGrid, type ShelfGrid } from './shelfGrid'
import type { Period } from './photo'
import type { V3 } from './pose'

export type FixturePlan = {
  schema: 'sightline-fixture-plan/1'
  location: Mapping
  grid: ShelfGrid
  window: Period
  zone_name: string
}
type Face = {
  id: string
  centre_m: V3
  corners_m: V3[]
  count: number
}
export type PlacedSurvey = {
  plan: FixturePlan
  report: Comparable
  basis: Basis
  target: string
  faces: Face[]
}
export type Match = { ok: true; placed: PlacedSurvey } | { ok: false; issues: string[] }
function fields(v: unknown, required: string) {
  const keys = required.split(' ')
  if (
    v === null ||
    Array.isArray(v) ||
    typeof v !== 'object' ||
    Object.keys(v).length !== keys.length ||
    keys.some((k) => !Object.hasOwn(v, k))
  )
    throw Error('Choose a Sightline fixture plan with the original fields.')
}
export function readPlan(input: unknown): FixturePlan {
  fields(input, 'schema location grid window zone_name')
  const p = input as FixturePlan
  if (p.schema !== 'sightline-fixture-plan/1') throw Error('Choose a fixture plan JSON.')
  const location = validate(p.location)
  const result = locate(location)
  if (!location.shelf || !result.zone)
    throw Error('Product location withheld. ' + reasons[result.decision])
  if (Object.keys(location.positions).length !== 1 || location.lookup.on_navmesh !== null)
    throw Error('Keep only the selected product and omit the robot stop from the plan.')
  const grid = checkedGrid(p.grid)
  if (grid.rows !== location.shelf.rows || grid.cols !== location.shelf.columns)
    throw Error('The camera grid and measured display have different numbers of rows or columns.')
  fields(p.window, 'view display start end')
  const issue = periodIssue(p.window)
  if (issue) throw Error(issue)
  if ([p.window.view, p.window.display].some((s) => s.trim() !== s))
    throw Error('Remove leading and trailing spaces from the view and layout names.')
  if (
    typeof p.zone_name !== 'string' ||
    [...p.zone_name].length > 40 ||
    /[\p{C}\p{Zl}\p{Zp}]/u.test(p.zone_name) ||
    p.zone_name.trim() !== p.zone_name
  )
    throw Error(
      'Use a zone label of up to 40 characters without surrounding spaces. Leave it empty only for an unnamed cell.',
    )
  return structuredClone({ schema: p.schema, location, grid, window: p.window, zone_name: p.zone_name })
}

export function createPlan(location: Mapping, grid: ShelfGrid, range: Period, label: string) {
  validate(location)
  const { sku } = location.lookup
  if (!Object.hasOwn(location.positions, sku))
    throw Error('The lookup returned no position for this product.')
  const reduced = {
    ...location,
    positions: { [sku]: location.positions[sku] },
    lookup: { ...location.lookup, on_navmesh: null },
  }
  return readPlan({
    schema: 'sightline-fixture-plan/1',
    location: reduced,
    grid,
    window: range,
    zone_name: label,
  })
}
const rounded = (n: number) => Math.round(n * 1e9) / 1e9 || 0
function vector(v: V3): V3 {
  return v.map(rounded) as V3
}

export function placeCounts(planInput: unknown, counts: unknown): Match {
  const plan = readPlan(planInput)
  const report = structuredClone(validateCounts(counts))
  const p = report.period,
    g = plan.grid,
    w = plan.window
  const s = plan.location.shelf!
  const target = locate(plan.location).zone!
  const issues: string[] = []
  if (p.view !== w.view) issues.push('The fixed view name differs from the plan.')
  if (p.display !== w.display) issues.push('The report names a different product layout.')
  if (p.start < w.start || p.end > w.end)
    issues.push('The survey falls outside the plan’s active dates.')
  if (p.width !== g.width || p.height !== g.height) issues.push('The image dimensions changed.')
  if (report.rows !== g.rows || report.cols !== g.cols)
    issues.push('The grid has different rows or columns.')
  if (p.corners.some(([x, y], i) => x !== g.corners[i][0] || y !== g.corners[i][1]))
    issues.push('The camera corners changed. Reuse the measured grid for a fixed camera.')
  if (report.zones.find((z) => z.id === target)?.name !== plan.zone_name)
    issues.push('The label at the product position differs from the plan.')
  if (issues.length) return { ok: false, issues }
  const basis = derive(s)!
  const point = (x: number, y: number) =>
    vector(inDomain(basis, [(x * s.width_m) / g.cols, (y * s.height_m) / g.rows, 0]))
  const faces = report.zones.map(({ id, count }, i) => {
    const x = i % g.cols
    const y = g.rows - Math.floor(i / g.cols)
    return {
      id,
      count,
      centre_m: point(x + 0.5, y - 0.5),
      corners_m: [point(x, y), point(x + 1, y), point(x + 1, y - 1), point(x, y - 1)],
    }
  })
  return { ok: true, placed: { plan, report, basis, target, faces } }
}

function identity(plan: FixturePlan) {
  const { domain_id, fixture, revision } = plan.location.lookup
  return { domain_id, fixture, revision }
}

export function storeRecord(p: PlacedSurvey) {
  const { photos, on_shelf, off, unknown, rows, cols, selection } = p.report
  const { basis, plan, target, faces } = p
  const shelf = plan.location.shelf!
  return {
    schema: 'sightline-domain-photos/1',
    ...identity(plan),
    synthetic: plan.location.synthetic ? true : null,
    verification: 'caller-declared',
    observation: 'assigned photos per zone',
    frame: 'right-handed-metres',
    corner_order: 'TL TR BR BL',
    measured_grid: { width_m: shelf.width_m, height_m: shelf.height_m, rows, columns: cols },
    domain_from_shelf: {
      origin: vector(basis.origin),
      x: vector(basis.right),
      y: vector(basis.up),
      z: vector(basis.aisle),
    },
    totals: {
      photos,
      on_shelf,
      off,
      unknown,
      ...(selection ? { selected: selection.selected, skipped: selection.selected - photos } : {}),
    },
    lookup_zone: target,
    zones: faces.map(({ id, count, corners_m, centre_m }) => ({ id, count, corners_m, centre_m })),
  }
}
export function storePose(p: PlacedSurvey) {
  return { ...identity(p.plan), basis: p.basis }
}

/** An offline test ray aims from 24 cm in front of a zone into the shelf.
 * The pinned Spatial Computer matrix parser uses row-major layout and local +Z.
 * Its orientation is deliberately different from the glTF shelf node. */
export function surfaceProbes(p: PlacedSurvey) {
  const { right, up, aisle } = p.basis
  const { domain_id: domainId, fixture, revision } = identity(p.plan)
  return {
    schema: 'sightline-surface-probes/1',
    synthetic: p.plan.location.synthetic ? true : null,
    fixture,
    revision,
    probes: p.faces.map(({ id, centre_m }) => {
      const ray = [0, 1, 2]
        .flatMap((i) => [-right[i], up[i], -aisle[i], centre_m[i] + 0.24 * aisle[i]])
        .map(rounded)
      return { zone: id, expected_m: centre_m, request: { domainId, ray: [...ray, 0, 0, 0, 1] } }
    }),
  }
}
