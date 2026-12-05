export const LINE_KINDS = ['expense', 'resource'] as const
export type LineKind = (typeof LINE_KINDS)[number]
export const PHASES = {
  expense: ['committed', 'paid'],
  resource: ['estimated', 'collected'],
} as const
export type Phase = (typeof PHASES)[LineKind][number]

/** What a classification stands for, whatever the municipality calls it. */
export const CONCEPTS = [
  'administrative',
  'programme',
  'functional',
  'object',
  'economic',
  'funding',
  'revenue',
  'other',
] as const
export type Concept = (typeof CONCEPTS)[number]
export const APPLIES_TO = ['expense', 'resource', 'both'] as const
export type AppliesTo = (typeof APPLIES_TO)[number]
export const COFOG = ['01', '02', '03', '04', '05', '06', '07', '08', '09', '10'] as const

export interface Classification {
  id: string
  name: string
  concept: Concept
  level: number
  applies_to: AppliesTo
}

export interface Category {
  id: string
  classification_id: string
  code: string
  name: string
  /** What it does, in words for residents. */
  description: string
  cofog: string | null
}

export interface Budget {
  id: string
  year: number
  currency: string
  ordinance: string
}

/** Amounts are decimals as text, e.g. "1500.00": `amounts.ts` adds them up in cents. */
export interface Figures {
  approved: string
  modifications: string
  current: string
  /** Committed, or collected. */
  executed: string
  /** Null for resources. */
  paid: string | null
  available: string
  executed_ratio: number | null
  paid_ratio: number | null
}

export interface Line {
  id: string
  budget_id: string
  year: number
  currency: string
  kind: LineKind
  code: string
  name: string
  categories: { id: string; classification_id: string; code: string; name: string }[]
  figures: Figures
}

export interface Modification {
  id: string
  date: string
  amount: string
  reference: string
}

export type MonthAmounts = { month: number } & Record<Phase, string | null>

export interface LineDetail extends Line {
  modifications: Modification[]
  months: MonthAmounts[]
}

/** One value of a line, before and after, as text; null when there was none. */
export interface LineChange {
  field: 'code' | 'name' | 'approved' | 'category' | 'modification' | Phase
  /** The month's number, or the classification's name. */
  detail: string
  before: string | null
  after: string | null
}

export interface LineEvent {
  id: string
  happened_at: string
  author: string
  source: 'manual' | 'import' | 'undo'
  file_name: string
  /** Why it was corrected by hand, when they said so. */
  reason: string
  /** Whether it is how the line began. */
  created: boolean
  changes: LineChange[]
}

/** The lines of one entry of a classification, together; null id, those without one. */
export interface Group {
  id: string | null
  code: string
  name: string
  lines: number
  figures: Figures
}

export interface MonthTotals {
  month: number
  committed: string
  paid: string
  /** Null when the municipality loads no monthly estimate. */
  estimated: string | null
  collected: string
}

export interface Summary {
  budget: Budget
  /** The figures are up to the end of this month. */
  month: number
  last_loaded_month: number | null
  expenses: Figures
  resources: Figures
  exceeded_lines: number
  months: MonthTotals[]
  by_area: Group[]
}

export interface Page<T> {
  items: T[]
  total: number
}
