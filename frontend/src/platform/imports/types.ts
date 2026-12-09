export type RowAction = 'created' | 'updated' | 'skipped' | 'rejected'
export const ROW_ACTIONS: RowAction[] = ['created', 'updated', 'skipped', 'rejected']

export interface ImportField {
  key: string
  label: string
  required: boolean
}

/** A kind of file the signed-in person may load into a dashboard. */
export interface ImportKind {
  kind: string
  name: string
  description: string
  fields: ImportField[]
  /** Columns remembered from earlier files. */
  templates: { id: string; name: string }[]
}

export interface ImportOption {
  key: string
  label: string
  kind: 'choice' | 'integer' | 'switch'
  hint: string
  choices: { value: string; label: string }[]
}

export type OptionValue = string | number | boolean | null

export interface ImportSettings {
  sheet: number
  /** From 1, as the spreadsheet numbers it. */
  header_row: number
  /** The column each field is in, from 0. */
  columns: Record<string, number>
  options: Record<string, OptionValue>
}

export interface ImportPreview {
  counts: Record<RowAction, number>
  totals: { label: string; amount: string; currency: string }[]
  notes: string[]
  /** Rows that say something else than what is loaded. */
  conflicts: number
}

/** A large file being loaded or undone, or how that failed. */
export interface ImportJob {
  step: 'apply' | 'undo'
  state: 'running' | 'done' | 'failed'
  done: number
  total: number
  /** The code of the error that stopped it. */
  error: string | null
}

/** A file that was loaded, undone, or left unfinished. */
export interface ImportRecord {
  id: string
  kind: string
  kind_name: string
  file_name: string
  status: 'draft' | 'applied' | 'undone'
  created_at: string
  applied_at: string | null
  undone_at: string | null
  author: string | null
  preview: ImportPreview | null
  /** Null when nothing is being done with it, or it went well. */
  job: ImportJob | null
}

/** A file still being loaded, with what is needed to choose its columns. */
export interface ImportDraft extends ImportRecord {
  sheets: string[]
  columns: { index: number; header: string; sample: string[] }[]
  fields: ImportField[]
  options: ImportOption[]
  settings: ImportSettings
  /** Names of the required fields that have no column yet. */
  missing: string[]
  /** The kind of file it looks like, when it was given as another. */
  better_kind: { kind: string; name: string } | null
}

/** Whether what is loaded stays or what the file says takes its place. */
export type RowDecision = 'keep' | 'replace'

export interface ImportRow {
  line: number
  action: RowAction
  label: string
  problems: { field: string | null; message: string }[]
  conflicts: { field: string; current: string; given: string }[]
  /** What was chosen for this row; null leaves it to what was said for the whole file. */
  decision: RowDecision | null
}
