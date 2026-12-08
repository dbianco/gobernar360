import { useQuery } from '@tanstack/react-query'

import { api, type Query } from '../../api/client'
import type {
  ImportDraft,
  ImportKind,
  ImportRecord,
  ImportRow,
  ImportSettings,
  RowDecision,
} from './types'

const BASE = '/imports'
export const KEY = 'imports'

interface Page<T> {
  items: T[]
  total: number
}

function useGet<T>(name: string, path: string, query?: Query) {
  return useQuery({
    queryKey: [KEY, name, path, query ?? null],
    queryFn: () => api<T>(`${BASE}${path}`, { query }),
    placeholderData: (previous) => previous,
  })
}

export const useKinds = (dashboard: string) =>
  useGet<ImportKind[]>('kinds', `/dashboards/${dashboard}/kinds`)
export const useHistory = (dashboard: string, query: Query) =>
  useGet<Page<ImportRecord>>('history', `/dashboards/${dashboard}`, query)

/** The rows of a file. `version` changes with every check of it, which may change them all. */
export const useRows = (id: string, version: number, query: Query) =>
  useQuery({
    queryKey: [KEY, 'rows', id, version, query],
    queryFn: () => api<Page<ImportRow>>(`${BASE}/${id}/rows`, { query }),
    placeholderData: (previous) => previous,
  })

export const templatePath = (dashboard: string, kind: string) =>
  `${BASE}/dashboards/${dashboard}/kinds/${kind}/template.xlsx`
export const progressPath = (id: string) => `${BASE}/${id}/progress`
export const rejectedPath = (id: string) => `${BASE}/${id}/rejected.csv`

export const uploadFile = (dashboard: string, kind: string, file: File) =>
  api<ImportDraft>(`${BASE}/dashboards/${dashboard}/kinds/${kind}`, {
    method: 'POST',
    query: { file_name: file.name.slice(-200) },
    file,
  })
export const openDraft = (id: string) => api<ImportDraft>(`${BASE}/${id}`)
export const saveSettings = (
  id: string,
  settings: { [Key in keyof ImportSettings]: ImportSettings[Key] | null },
) => api<ImportDraft>(`${BASE}/${id}`, { method: 'PUT', body: settings })
export const changeKind = (id: string, kind: string) =>
  api<ImportDraft>(`${BASE}/${id}/kind`, { method: 'PUT', body: { kind } })
export const decideRow = (id: string, line: number, decision: RowDecision | null) =>
  api<ImportDraft>(`${BASE}/${id}/rows/${line}/decision`, { method: 'PUT', body: { decision } })
export const applyImport = (id: string) => api<ImportRecord>(`${BASE}/${id}/apply`, { method: 'POST' })
export const undoImport = (id: string) => api<ImportRecord>(`${BASE}/${id}/undo`, { method: 'POST' })
export const discardImport = (id: string) =>
  api<void>(`${BASE}/${id}`, { method: 'DELETE' }).then(() => true)
export const rememberColumns = (id: string, name: string) =>
  api(`${BASE}/${id}/template`, { method: 'POST', body: { name } })
export const forgetColumns = (id: string) =>
  api<void>(`${BASE}/templates/${id}`, { method: 'DELETE' }).then(() => true)
