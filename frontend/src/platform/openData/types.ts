export interface Catalog {
  title: string
  description: string
  publisher_name: string
  publisher_email: string
  license: string
}

export interface Choice {
  key: string
  name: string
}

export interface VersionRef {
  number: number
  published_at: string
  /** Who changed it; null when the platform brought new data by itself. */
  author: string | null
}

/** What is different from the version before. */
export interface DatasetChanges {
  data: boolean
  fields: string[]
  /** Null in the first version. */
  rows_before: number | null
  columns_added: string[]
  columns_removed: string[]
  /** Of the parts it is made of (the scale of each month, the ordinance of each year);
   *  versions from before there were parts have none. */
  parts_added?: string[]
  parts_changed?: string[]
  parts_removed?: string[]
}

export interface DatasetItem {
  key: string
  title: string
  description: string
  source: string
  /** The dashboard that offers it; null for the platform's own and the municipality's. */
  dashboard: string | null
  origin: 'platform' | 'file'
  /** Created by the municipality, which can delete it. */
  own: boolean
  /** The screen where its data is kept, if it has one of its own. */
  kept_in: '' | 'transparency'
  periodicity: string
  columns: string[]
  /** What would go out today; with none it is not in the catalogue, shown or not. */
  rows: number
  /** Cells left empty for naming somebody of the people registry. */
  withheld: number
  modified_at: string | null
  published: boolean
  /** The last one the public saw. */
  version: VersionRef | null
}

export interface OpenData {
  page_enabled: boolean
  slug: string
  /** False until the catalogue is saved once: what it holds until then is suggested. */
  ready: boolean
  catalog: Catalog
  licenses: { key: string; name: string; url: string }[]
  themes: Choice[]
  periodicities: Choice[]
  datasets: DatasetItem[]
}

export interface DatasetVersion extends VersionRef {
  note: string
  changes: DatasetChanges
  data_modified_at: string
  rows: number
  /** Whether the public can still download it, and whether somebody took it out. */
  available: boolean
  withdrawn: boolean
}

export type ColumnType = 'date' | 'integer' | 'number' | 'string'

export interface DatasetDetail extends DatasetItem {
  themes: string[]
  keywords: string[]
  periodicity_key: string
  /** Whether people keep its data: they may upload a file and say the day it is from. */
  external: boolean
  /** A file took the place of what the platform brings: it can go back. */
  replaced: boolean
  periodicity_fixed: boolean
  column_details: {
    name: string
    type: ColumnType
    description: string
    units: string
    count: boolean
  }[]
  versions: DatasetVersion[]
  /** The name that goes to the public log with the next change. */
  signed_as: string
  page_enabled: boolean
  slug: string
}

/** How a column of a file is read. */
export interface ColumnReading {
  name: string
  type: ColumnType
  description: string
  units: string
  count: boolean
  points_are_thousands: boolean
  /** What the file calls it. */
  header: string
  /** Its points may be thousands or decimals: only whoever knows the data can tell. */
  ambiguous: boolean
  personal: boolean
}

export interface Preview {
  columns: ColumnReading[]
  rows: number
  sample: (string | number | null)[][]
  withheld: { line: number; column: string }[]
  withheld_total: number
  masked: number
  rows_before: number | null
  columns_added: string[]
  columns_removed: string[]
}

export interface FileError {
  line: number
  code: string
  column: string
  value: string
}
