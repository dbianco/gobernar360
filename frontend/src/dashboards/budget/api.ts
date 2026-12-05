import { useQuery } from '@tanstack/react-query'

import { api, type Query } from '../../api/client'
import { useAction as usePlatformAction } from '../../platform/useAction'
import type {
  Budget,
  Category,
  Classification,
  Group,
  Line,
  LineDetail,
  LineEvent,
  Page,
  Summary,
} from './types'

export const BASE = '/dashboards/budget'
export const BASE_PATH = '/d/budget'
export const KEY = 'budget'
/**
 * What a change to the budget refreshes: it, the general overview, the kinds of file (their
 * columns are the classifications) and the lines projects are charged to.
 */
export const REFRESH = [KEY, 'overview', 'imports', 'subjects', 'projects']

function useGet<T>(name: string, path: string, query?: Query, enabled = true) {
  return useQuery({
    queryKey: [KEY, name, path, query ?? null],
    queryFn: () => api<T>(`${BASE}${path}`, { query }),
    enabled,
    // Keep what is on screen while the next year, page or search loads.
    placeholderData: (previous) => previous,
  })
}

export const useBudgets = () => useGet<Budget[]>('budgets', '/budgets')
export const useClassifications = () => useGet<Classification[]>('classifications', '/classifications')
export const useCategories = (classificationId?: string) =>
  useGet<Category[]>('categories', '/categories', { classification_id: classificationId })
export const useSummary = (query: Query, enabled: boolean) =>
  useGet<Summary>('summary', '/summary', query, enabled)
export const useBreakdown = (classificationId: string, query: Query) =>
  useGet<Group[]>('breakdown', `/summary/by/${classificationId}`, query)
export const useLines = (budgetId: string, query: Query) =>
  useGet<Page<Line>>('lines', `/budgets/${budgetId}/lines`, query)
export const useLine = (id: string) => useGet<LineDetail>('line', `/lines/${id}`)

export const useLineHistory = (id: string, query: Query) =>
  useGet<Page<LineEvent>>('history', `/lines/${id}/history`, query)

export const useAction = () => usePlatformAction(REFRESH)

/** A change; deletions, which answer nothing, give true. */
export const send = <T = unknown>(
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  path: string,
  body?: unknown,
) => api<T>(`${BASE}${path}`, { method, body }).then((answer) => answer ?? (true as T))
