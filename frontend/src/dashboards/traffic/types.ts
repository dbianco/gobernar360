export interface Page<T> {
  items: T[]
  total: number
}

export const KINDS = ['collision', 'run_over', 'fall', 'other'] as const
export type Kind = (typeof KINDS)[number]
export const VEHICLES = [
  'car',
  'motorcycle',
  'bicycle',
  'pickup',
  'truck',
  'bus',
  'farm',
  'other',
] as const
export type Vehicle = (typeof VEHICLES)[number]
/** The worst that happened to anybody. */
export const SEVERITIES = ['fatal', 'injured', 'damage'] as const
export type Severity = (typeof SEVERITIES)[number]

export interface Incident {
  id: string
  /** YYYY-MM-DD */
  date: string
  /** HH:MM */
  time: string | null
  kind: Kind
  severity: Severity
  injured: number
  killed: number
  vehicles: Vehicle[]
  /** null, like the next two, for whoever may not know them. */
  address: string | null
  zones: { id: string; name: string }[] | null
  circumstances: string | null
}

export interface Infraction {
  id: string
  name: string
}

export interface FineCount {
  infraction_id: string
  year: number
  month: number
  count: number
}

export interface Toll {
  incidents: number
  injured: number
  killed: number
}

export interface Summary {
  year: number
  /** Up to which day it is compared with the year before. */
  compared_to: string
  totals: Toll
  before: Toll
  by_kind: (Toll & { kind: Kind })[]
  by_vehicle: { vehicle: Vehicle; incidents: number }[]
  by_band: { band: string; incidents: number }[]
  monthly: {
    month: number
    incidents: number
    incidents_before: number
    /** null: nobody loaded that month. */
    fines: number | null
  }[]
  fines: number
  by_infraction: { infraction: string; fines: number }[]
}
