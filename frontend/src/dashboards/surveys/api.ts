import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, downloadUrl, type Query } from '../../api/client'
import { useAction as usePlatformAction } from '../../platform/useAction'
import type { Page, Results, Summary, Survey, SurveyRow } from './types'

export const BASE = '/dashboards/surveys'
export const BASE_PATH = '/d/surveys'
export const KEY = 'surveys'

function useGet<T>(name: string, path: string, query?: Query) {
  return useQuery({
    queryKey: [KEY, name, path, query ?? null],
    queryFn: () => api<T>(`${BASE}${path}`, { query }),
    // Keep the rows on screen while the next page or search loads.
    placeholderData: query ? keepPreviousData : undefined,
  })
}

export const useSummary = () => useGet<Summary>('summary', '/summary')
export const useSurveys = (query: Query) => useGet<Page<SurveyRow>>('surveys', '/surveys', query)
export const useSurvey = (id: string) => useGet<Survey>('survey', `/surveys/${id}`)
export const useResults = (id: string) => useGet<Results>('results', `/surveys/${id}/results`)

export const resultsCsv = (id: string) => downloadUrl(`${BASE}/surveys/${id}/results.csv`)

/** Changes refresh every survey query and the general overview. */
export const useAction = () => usePlatformAction([KEY, 'overview'])

export const send = <T = unknown>(
  method: 'POST' | 'PATCH' | 'PUT' | 'DELETE',
  path: string,
  body?: unknown,
) => api<T>(`${BASE}${path}`, { method, body })
