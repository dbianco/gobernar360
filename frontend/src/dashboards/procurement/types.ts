import type { Subject, SubjectRef } from '../../platform/subjects/types'

// The codes of the Open Contracting Data Standard, as the API has them.
export const STATUSES = [
  'planning',
  'planned',
  'active',
  'complete',
  'unsuccessful',
  'cancelled',
  'withdrawn',
] as const
export type Status = (typeof STATUSES)[number]
export const METHODS = ['open', 'selective', 'limited', 'direct'] as const
export type Method = (typeof METHODS)[number]
export const CATEGORIES = ['goods', 'works', 'services'] as const
export type Category = (typeof CATEGORIES)[number]
export const OFFER_STATUSES = ['valid', 'disqualified', 'withdrawn'] as const
export type OfferStatus = (typeof OFFER_STATUSES)[number]
export type AwardStatus = 'pending' | 'active' | 'cancelled' | 'unsuccessful'
export type ContractStatus = 'pending' | 'active' | 'cancelled' | 'terminated'

/** A supplier or a tenderer, as the API shows it to whoever is signed in. */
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

export interface Payment {
  id: string
  date: string
  amount: string
  reference: string
}

export interface Milestone {
  id: string
  title: string
  due_on: string
  met_on: string | null
  overdue: boolean
}

export interface Contract {
  id: string
  reference: string
  description: string
  status: ContractStatus
  signed_on: string | null
  starts_on: string | null
  ends_on: string | null
  ended_on: string | null
  value: string
  paid: string
  payments: Payment[]
  milestones: Milestone[]
}

export interface Award {
  id: string
  supplier: Party
  description: string
  status: AwardStatus
  date: string
  ended_on: string | null
  value: string
  contracts: Contract[]
}

export interface Offer {
  id: string
  tenderer: Party
  received_on: string
  /** Null when it has no single price. */
  amount: string | null
  status: OfferStatus
  /** Null for whoever only reads. */
  notes: string | null
}

/** A purchase in a list. Amounts are decimals as text, e.g. "1500.00". */
export interface TenderRow {
  id: string
  number: number
  year: number
  reference: string
  title: string
  status: Status
  method: Method
  method_details: string
  category: Category
  currency: string
  value: string | null
  closes_on: string | null
  closes_at: string | null
  receiving: boolean
  /** Null until there is an award in force. */
  awarded: string | null
  suppliers: Party[]
}

export interface Tender extends TenderRow {
  ocid: string
  description: string
  method_rationale: string
  rationale: string
  opens_on: string | null
  budget_line: Subject | null
  project: Subject | null
  moves: Status[]
  status_since: string
  /** Null for whoever only reads. */
  internal_notes: string | null
  /** Null while they are reserved. */
  offers: Offer[] | null
  awards: Award[]
}

export interface EventChange {
  field: string
  before: string | null
  after: string | null
}

export type EventTarget = 'tender' | 'offer' | 'award' | 'contract' | 'payment' | 'milestone'

export interface TenderEvent {
  id: string
  happened_at: string
  author: string
  target: EventTarget
  action: 'created' | 'updated' | 'deleted' | 'moved'
  label: string
  party: Party | null
  status: string | null
  date: string | null
  reason: string
  changes: EventChange[]
}

export interface Settings {
  buyer_name: string
  buyer_tax_id: string
  closing_alert_days: number
}

export interface Group<K extends string> {
  key: K
  awards: number
  awarded: string
  share: number | null
}

export interface Summary {
  year: number
  years: number[]
  currency: string
  currencies: string[]
  statuses: Partial<Record<Status, number>>
  closing: {
    id: string
    number: number
    title: string
    method: Method
    closes_on: string
    closes_at: string | null
  }[]
  awarded: string
  awards: number
  contracted: string
  paid: string
  overdue_milestones: number
  by_method: Group<Method>[]
  by_category: Group<Category>[]
  by_supplier: { supplier: Party; awards: number; awarded: string; share: number | null }[]
}

export interface Page<T> {
  items: T[]
  total: number
}

/** The reference of a party that can be chosen again, or null. */
export function refOfParty(party: Party | null): SubjectRef | null {
  if (party?.access !== 'visible' || !party.ref) return null
  return { dashboard_key: party.dashboard_key, kind: party.kind, ref: party.ref }
}
