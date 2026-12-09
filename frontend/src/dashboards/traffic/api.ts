import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, downloadUrl, type Query } from '../../api/client'
import { useAction as usePlatformAction } from '../../platform/useAction'
import type { FineCount, Incident, Infraction, Page, Summary } from './types'

export const BASE = '/dashboards/traffic'
export const BASE_PATH = '/d/traffic'
export const KEY = 'traffic'

function useGet<T>(name: string, path: string, query?: Query) {
  return useQuery({
    queryKey: [KEY, name, path, query ?? null],
    queryFn: () => api<T>(`${BASE}${path}`, { query }),
    // Keep the rows on screen while the next page or search loads.
    placeholderData: query ? keepPreviousData : undefined,
  })
}

export const useSummary = (year: number) => useGet<Summary>('summary', '/summary', { year })
export const useIncidents = (query: Query) =>
  useGet<Page<Incident>>('incidents', '/incidents', query)
export const useIncident = (id: string) => useGet<Incident>('incident', `/incidents/${id}`)
export const useInfractions = () => useGet<Infraction[]>('infractions', '/infractions')
export const useFines = (year: number) => useGet<FineCount[]>('fines', '/fines', { year })

export const csv = (name: 'incidents' | 'fines', year: number) =>
  downloadUrl(`${BASE}/export/${name}.csv`, { year })

/** Changes refresh every traffic query, the map and the general overview. */
export const useAction = () => usePlatformAction([KEY, 'geo', 'overview'])

export const send = <T = unknown>(
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  path: string,
  body?: unknown,
) => api<T>(`${BASE}${path}`, { method, body })
