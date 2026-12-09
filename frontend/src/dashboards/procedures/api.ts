import { type Query } from '../../api/client'
import { dashboardApi } from '../../platform/dashboardApi'
import type {
  Named,
  Opportunities,
  Page,
  Procedure,
  ProcedureDetail,
  Requirement,
  Source,
  Summary,
} from './types'

export const KEY = 'procedures'

const shared = dashboardApi(KEY)
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useAreas = () => useGet<Named[]>('areas', '/areas')
export const useSources = () => useGet<Source[]>('sources', '/sources')
export const useRequirements = (q = '') => useGet<Requirement[]>('requirements', '/requirements', { q })
export const useProcedures = (query: Query) =>
  useGet<Page<Procedure>>('procedures', '/procedures', query)
export const useProcedure = (id: string) => useGet<ProcedureDetail>('procedure', `/procedures/${id}`)
export const useSummary = () => useGet<Summary>('summary', '/summary')
export const useOpportunities = () => useGet<Opportunities>('opportunities', '/opportunities')

