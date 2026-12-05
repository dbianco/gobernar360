import type { TFunction } from 'i18next'

import type { DatasetChanges } from './types'

/** What a version changed, as the public log and whoever manages the dataset read it. */
export function describeChanges(t: TFunction, changes: DatasetChanges, rows: number): string[] {
  const label = (key: string, options = {}) => t(`datasetChanges.${key}`, options)
  const before = changes.rows_before
  if (before === null) return [label('first', { count: rows })]
  const said: string[] = []
  const parts = (['added', 'changed', 'removed'] as const).flatMap((kind) => {
    const names = changes[`parts_${kind}`] ?? []
    return names.length > 0 ? [label(`parts.${kind}`, { names: names.join(', ') })] : []
  })
  said.push(...parts)
  // Saying that some rows changed adds nothing to saying which part did.
  if (changes.data && (parts.length === 0 || before !== rows)) {
    said.push(
      before === rows
        ? label('sameRows', { count: rows })
        : label('rows', { before, after: rows }),
    )
  }
  if (changes.columns_added.length > 0) {
    said.push(label('columnsAdded', { names: changes.columns_added.join(', ') }))
  }
  if (changes.columns_removed.length > 0) {
    said.push(label('columnsRemoved', { names: changes.columns_removed.join(', ') }))
  }
  if (changes.fields.length > 0) {
    const names = changes.fields.map((field) => label(`fields.${field}`))
    said.push(label('details', { names: names.join(', ') }))
  }
  return said
}
