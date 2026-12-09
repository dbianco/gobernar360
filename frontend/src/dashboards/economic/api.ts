import { api, type Query } from '../../api/client'
import { dashboardApi } from '../../platform/dashboardApi'
import type {
  Actor,
  ActorDetail,
  Assignment,
  EconomicPerson,
  Named,
  Page,
  PersonDetail,
  Reports,
  Summary,
  Tool,
  ToolSubcategory,
} from './types'

const KEY = 'economic'

const shared = dashboardApi(KEY)
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useActorTypes = () => useGet<Named[]>('actor-types', '/actor-types')
export const useSectors = () => useGet<Named[]>('sectors', '/sectors')
export const useToolCategories = () => useGet<Named[]>('tool-categories', '/tool-categories')
export const useToolSubcategories = () =>
  useGet<ToolSubcategory[]>('tool-subcategories', '/tool-subcategories')
export const useTools = () => useGet<Tool[]>('tools', '/tools')

export const useActors = (query: Query) => useGet<Page<Actor>>('actors', '/actors', query)
export const useActor = (id: string) => useGet<ActorDetail>('actor', `/actors/${id}`)
export const usePeople = (query: Query, enabled = true) =>
  useGet<Page<EconomicPerson>>('people', '/people', query, enabled)
export const usePerson = (id: string) => useGet<PersonDetail>('person', `/people/${id}`)
export const useAssignments = (query: Query) =>
  useGet<Page<Assignment>>('assignments', '/assignments', query)
export const useSummary = (year: number) => useGet<Summary>('summary', '/summary', { year })
export const useReports = (year: number) => useGet<Reports>('reports', '/reports', { year })

export const get = <T>(path: string, query?: Query) => api<T>(`${BASE}${path}`, { query })
