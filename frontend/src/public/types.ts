import type { IndicatorUnit } from '../platform/indicators/types'
import type { DatasetChanges, VersionRef } from '../platform/openData/types'
import type { StatusColor } from '../platform/status/types'

/** A value shown to the public: `value` is null and `below` set when it is a small count. */
export interface PublicPoint {
  year: number
  month: number
  value: number | null
  below: number | null
  target: number | null
}

export interface PublicIndicator {
  key: string
  name: string
  dashboard_key: string
  unit: IndicatorUnit
  higher_is_better: boolean | null
  value: number | null
  value_below: number | null
  previous_value: number | null
  previous_below: number | null
  change_previous_month: number | null
  last_year_value: number | null
  last_year_below: number | null
  change_last_year: number | null
  target: number | null
  on_track: boolean | null
  series: PublicPoint[]
}

/** An area's expenses of the year up to a month. Amounts are decimals as text. */
export interface PublicExecution {
  current: string
  committed: string
  paid: string
  committed_ratio: number | null
  paid_ratio: number | null
}

/** What is published of the budget of a year: only the views the municipality chose. */
export interface PublicBudget {
  year: number
  currency: string
  ordinance: string
  /** Whether the areas shown are the whole budget. */
  complete: boolean
  /** Whole units of every 100 that go to each area. */
  citizen?: { name: string; description: string; share: number }[]
  approved?: { total: string; areas: { name: string; approved: string }[] }
  execution?: {
    /** The last month loaded. */
    through: number
    quarters: {
      quarter: number
      through: number
      committed: string
      paid: string
      to_date: PublicExecution
    }[]
    areas: ({ name: string } & PublicExecution)[]
  }
}

/** A published purchase. Amounts are decimals as text. */
export interface PublicTender {
  number: number
  year: number
  reference: string
  title: string
  status: 'planned' | 'active' | 'cancelled' | 'unsuccessful' | 'complete'
  method: 'open' | 'selective' | 'limited' | 'direct'
  method_details: string
  category: 'goods' | 'works' | 'services'
  currency: string
  opens_on: string | null
  closes_on: string | null
  closes_at: string | null
  /** Without a supplier when it is a person, who is not named. */
  awards: { date: string; value: string; supplier: string | null }[]
}

/** A file of open data, at `/datasets/{key}`. */
export interface PublicDataset {
  key: string
  dashboard_key: string
  title: string
  updated_at: string
}

export interface PublicSite {
  slug: string
  name: string
  kind: 'municipality' | 'commune'
  small_count_threshold: number
  dashboards: {
    key: string
    name: string
    /** Oldest first. */
    lights: { year: number; month: number; color: StatusColor }[]
  }[]
  indicators: PublicIndicator[]
  /** What each dashboard shows besides lights and indicators. */
  contents: { budget?: { budgets: PublicBudget[] }; procurement?: { tenders: PublicTender[] } }
  datasets: PublicDataset[]
  reports: { year: number; month: number; version: number; closed_at: string }[]
  /** How many datasets its open-data catalogue has. */
  catalog_datasets: number
}

export interface Download {
  format: 'csv' | 'xlsx' | 'json' | 'api'
  /** Under the address of the public routes. */
  path: string
  /** The description of the API has none. */
  bytes: number | null
}

/** A file of a dataset besides its data (the scale of another month, an ordinance) or a link. */
export interface PublicResource {
  label: string
  title: string
  /** Null for a link, which leads to another site. */
  format: 'csv' | 'xlsx' | 'json' | 'pdf' | null
  path: string | null
  link: string | null
  bytes: number | null
}

/** An entry of the public log of a dataset. */
export interface PublicVersion extends VersionRef {
  note: string
  /** What its data was of, when it is one of several: sept-26. */
  label: string
  changes: DatasetChanges
  data_modified_at: string
  rows: number
  /** Its files were taken out after it was published. */
  withdrawn: boolean
  /** Empty when its files are not kept. */
  downloads: Download[]
}

export interface PublicCatalogDataset {
  key: string
  title: string
  description: string
  themes: string[]
  periodicity: string
  source: string
  /** First and last day the data is about, when it is about a period. */
  temporal: [string, string] | null
  /** When its data last changed. */
  modified_at: string
  version: VersionRef
  rows: number
  columns: { name: string; type: string; description: string; units: string }[]
  /** What its data is of, when it is one of several; the others are in `resources`. */
  label: string
  downloads: Download[]
  resources: PublicResource[]
}

export interface PublicCatalog {
  slug: string
  name: string
  kind: 'municipality' | 'commune'
  title: string
  description: string
  publisher_name: string
  publisher_email: string
  license: { name: string; url: string }
  datasets: PublicCatalogDataset[]
}
