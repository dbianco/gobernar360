import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, downloadUrl, type Query } from '../../api/client'
import type { Party } from '../../platform/parties/types'
import { useAction as usePlatformAction } from '../../platform/useAction'
import type {
  Applicant,
  ApplicantRow,
  Application,
  Offer,
  Page,
  Settings,
  Summary,
} from './types'

export const BASE = '/dashboards/jobs'
export const BASE_PATH = '/d/jobs'
export const KEY = 'jobs'

function useGet<T>(name: string, path: string, query?: Query) {
  return useQuery({
    queryKey: [KEY, name, path, query ?? null],
    queryFn: () => api<T>(`${BASE}${path}`, { query }),
    // Keep the rows on screen while the next page or search loads.
    placeholderData: query ? keepPreviousData : undefined,
  })
}

export const useSummary = (year: number) => useGet<Summary>('summary', '/summary', { year })
export const useOffers = (query: Query) => useGet<Page<Offer>>('offers', '/offers', query)
export const useOffer = (id: string) => useGet<Offer>('offer', `/offers/${id}`)
export const useApplicationsOf = (of: 'offers' | 'applicants', id: string) =>
  useGet<Application[]>('applications', `/${of}/${id}/applications`)
export const useApplicants = (query: Query) =>
  useGet<Page<ApplicantRow>>('applicants', '/applicants', query)
export const useApplicant = (id: string) => useGet<Applicant>('applicant', `/applicants/${id}`)
export const useEmployers = (q: string) => useGet<Party[]>('employers', '/employers', { q })
export const useSettings = () => useGet<Settings>('settings', '/settings')

export const csv = (name: 'offers' | 'applications', year: number) =>
  downloadUrl(`${BASE}/export/${name}.csv`, { year })

/** Changes refresh every jobs query and the general overview. */
export const useAction = () => usePlatformAction([KEY, 'overview'])

export const send = <T = unknown>(
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  path: string,
  body?: unknown,
) => api<T>(`${BASE}${path}`, { method, body })

/** For what answers nothing: says that it was done. */
export const done = async (method: 'PUT' | 'DELETE', path: string) => {
  await send(method, path)
  return true
}

export const get = <T>(path: string, query?: Query) => api<T>(`${BASE}${path}`, { query })
