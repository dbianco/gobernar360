export interface Pending {
  code: string
  params: Record<string, string | number>
}

export interface DatasetState {
  key: string
  title: string
  published: boolean
  rows: number
  version: number | null
  /** What is missing or looks forgotten. */
  pending: Pending[]
}

export interface Overview {
  page_enabled: boolean
  slug: string
  /** Whether the catalogue is presented: without it nothing can be shown. */
  ready: boolean
  datasets: DatasetState[]
}

export interface ScaleItem {
  post: string
  category: string
  basic_salary: number
}

export interface Scale {
  /** 2026-09. */
  month: string
  /** As the Province writes it: sept-26. */
  label: string
  /** The one that rules today; a later one waits for its month. */
  in_force: boolean
  items: ScaleItem[]
  revision: string
}

/** Somebody of the staff list, with the columns of the template. */
export interface Official {
  last_name: string
  first_name: string
  level: string
  post: string
  category: string
  duties: string
  reports_to: string
  start_date: string | null
  end_date: string | null
}

export interface Decision {
  publish: boolean
  reason: string
  decided_at: string
  decided_by: string
}

export interface Staff {
  rows: (Official & { basic_salary: number | null; in_office: boolean })[]
  revision: string
  publishes_names: boolean
  /** Only the administrators of the municipality decide. */
  can_decide: boolean
  decisions: Decision[]
}

export type OrdinanceKind = 'budget' | 'tariff'

export interface Ordinance {
  kind: OrdinanceKind
  year: number
  number: string
  approved_on: string | null
  link: string
  /** Of the document attached, if there is one. */
  bytes: number | null
}

/** A text of a table that names a person; row 0 is the note. */
export interface NamedText {
  row: number
  field: string
}
