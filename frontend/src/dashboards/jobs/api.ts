import { api, downloadUrl, type Query } from '../../api/client'
import type { Party } from '../../platform/parties/types'
import { dashboardApi } from '../../platform/dashboardApi'
import type {
  Applicant,
  ApplicantRow,
  Application,
  Offer,
  Page,
  Settings,
  Summary,
} from './types'

export const KEY = 'jobs'

const shared = dashboardApi(KEY, { placeholder: 'query' })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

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

/** For what answers nothing: says that it was done. */
export const done = async (method: 'PUT' | 'DELETE', path: string) => {
  await send(method, path)
  return true
}

export const get = <T>(path: string, query?: Query) => api<T>(`${BASE}${path}`, { query })
