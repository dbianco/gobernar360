import { api, type Query } from '../../api/client'
import { dashboardApi } from '../../platform/dashboardApi'
import type {
  Benefit,
  Delivery,
  Household,
  HouseholdDetail,
  Intervention,
  Named,
  Page,
  Reports,
  SocialPerson,
  Summary,
} from './types'

const KEY = 'social'

const shared = dashboardApi(KEY)
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useBenefitCategories = () =>
  useGet<Named[]>('benefit-categories', '/benefit-categories')
export const useBenefits = () => useGet<Benefit[]>('benefits', '/benefits')
export const useInterventionTypes = () =>
  useGet<Named[]>('intervention-types', '/intervention-types')

export const usePeople = (query: Query, enabled = true) =>
  useGet<Page<SocialPerson>>('people', '/people', query, enabled)
export const usePerson = (id: string) => useGet<SocialPerson>('person', `/people/${id}`)
export const useHouseholds = (query: Query) =>
  useGet<Page<Household>>('households', '/households', query)
export const useHousehold = (id: string) =>
  useGet<HouseholdDetail>('household', `/households/${id}`)
export const useDeliveries = (query: Query) =>
  useGet<Page<Delivery>>('deliveries', '/deliveries', query)
export const useInterventions = (query: Query) =>
  useGet<Page<Intervention>>('interventions', '/interventions', query)
export const useSummary = (year: number) => useGet<Summary>('summary', '/summary', { year })
export const useReports = (year: number) => useGet<Reports>('reports', '/reports', { year })

export const get = <T>(path: string, query?: Query) => api<T>(`${BASE}${path}`, { query })
