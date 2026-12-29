import example from '../docs/domain-example.json'
import { validate, type Mapping } from './domain'

export const situations = {
  valid: 'Complete lookup',
  stop: 'Robot stop only',
  partial: 'Missing height',
  revision: 'Stale revision',
  edge: 'Near a divider',
  mirror: 'Reversed depth',
} as const
export type Situation = keyof typeof situations
export type Product = 'top' | 'bottom'
export function exampleLookup(sku: Product, situation: Situation): Mapping {
  const data = validate(structuredClone(example))
  const p = data.positions[sku]!
  data.lookup.sku = sku
  if (situation === 'stop') data.positions = {}
  if (situation === 'partial') delete p.y
  if (situation === 'revision') data.lookup.revision = 'r6'
  if (situation === 'edge') p.y = sku === 'top' ? 1.43 : 1.41
  if (situation === 'mirror') {
    const witness = data.shelf!.aisle!
    witness.domain_m[0] = 8 - witness.shelf_m[2]
  }
  return data
}
export function parseDomain(query: URLSearchParams) {
  const raw = query.get('case') ?? ''
  return {
    sku: query.get('sku') === 'bottom' ? ('bottom' as const) : ('top' as const),
    situation: (Object.hasOwn(situations, raw) ? raw : 'valid') as Situation,
  }
}
export function domainUrl(sku: Product, situation: Situation) {
  return new URLSearchParams({ study: 'domain', sku, case: situation }).toString()
}
