import type { SubjectRef } from '../subjects/types'

/**
 * Somebody of a registry that others deal with (a supplier, an employer), as the API shows it to
 * whoever is signed in.
 */
export interface Party {
  /** `restricted`: a person they may not know. `deleted`: it no longer exists. */
  access: 'visible' | 'restricted' | 'deleted'
  dashboard_key: string
  kind: string
  ref: string | null
  name: string | null
  /** CUIT, digits only; empty when it is not known. */
  tax_id: string | null
  is_organisation: boolean | null
  /** Where it opens, for whoever sees its dashboard. */
  path: string | null
}

/** The reference of a party that can be chosen again, or null. */
export function refOfParty(party: Party | null): SubjectRef | null {
  if (party?.access !== 'visible' || !party.ref) return null
  return { dashboard_key: party.dashboard_key, kind: party.kind, ref: party.ref }
}

/** 30711111118 -> 30-71111111-8 */
export const formatTaxId = (digits: string): string =>
  digits.replace(/^(\d{2})(\d{8})(\d)$/, '$1-$2-$3')
