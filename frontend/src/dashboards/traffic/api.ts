import { downloadUrl, type Query } from '../../api/client'
import { dashboardApi } from '../../platform/dashboardApi'
import type { FineCount, Incident, Infraction, Page, Summary } from './types'

export const KEY = 'traffic'

const shared = dashboardApi(KEY, { placeholder: 'query', refresh: [KEY, 'geo', 'overview'] })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useSummary = (year: number) => useGet<Summary>('summary', '/summary', { year })
export const useIncidents = (query: Query) =>
  useGet<Page<Incident>>('incidents', '/incidents', query)
export const useIncident = (id: string) => useGet<Incident>('incident', `/incidents/${id}`)
export const useInfractions = () => useGet<Infraction[]>('infractions', '/infractions')
export const useFines = (year: number) => useGet<FineCount[]>('fines', '/fines', { year })

export const csv = (name: 'incidents' | 'fines', year: number) =>
  downloadUrl(`${BASE}/export/${name}.csv`, { year })

