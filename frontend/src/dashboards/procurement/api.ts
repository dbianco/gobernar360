import { useQuery } from '@tanstack/react-query'

import { api, type Query } from '../../api/client'
import { useAction as usePlatformAction } from '../../platform/useAction'
import type { Party } from '../../platform/parties/types'
import type { Page, Settings, Summary, Tender, TenderEvent, TenderRow } from './types'

export const BASE = '/dashboards/procurement'
export const BASE_PATH = '/d/procurement'
export const KEY = 'procurement'
/**
 * What a change refreshes: the purchases, the general overview, what others may link to and
 * what can be published.
 */
export const REFRESH = [KEY, 'overview', 'subjects', 'publication']

function useGet<T>(name: string, path: string, query?: Query) {
  return useQuery({
    queryKey: [KEY, name, path, query ?? null],
    queryFn: () => api<T>(`${BASE}${path}`, { query }),
    // Keep what is on screen while the next year, page or search loads.
    placeholderData: (previous) => previous,
  })
}

export const useSummary = (query: Query) => useGet<Summary>('summary', '/summary', query)
export const useTenders = (query: Query) => useGet<Page<TenderRow>>('tenders', '/tenders', query)
export const useTender = (id: string) => useGet<Tender>('tender', `/tenders/${id}`)
export const useHistory = (id: string, query: Query) =>
  useGet<Page<TenderEvent>>('history', `/tenders/${id}/history`, query)
export const useSettings = () => useGet<Settings>('settings', '/settings')
export const useParties = (q: string) => useGet<Party[]>('parties', '/parties', { q, limit: 20 })

export const useAction = () => usePlatformAction(REFRESH)

/** A change; deletions that answer nothing give true. */
export const send = <T = unknown>(
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  path: string,
  body?: unknown,
) => api<T>(`${BASE}${path}`, { method, body }).then((answer) => answer ?? (true as T))
