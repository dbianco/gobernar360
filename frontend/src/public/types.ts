import type { IndicatorUnit } from '../platform/indicators/types'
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
  higher_is_better: boolean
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
  contents: { budget?: { budgets: PublicBudget[] } }
  reports: { year: number; month: number; version: number; closed_at: string }[]
}
