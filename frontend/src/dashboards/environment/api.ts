import { dashboardApi } from '../../platform/dashboardApi'
import type { Series, Subcategory, Summary, Value, Variable } from './types'

const KEY = 'environment'

const shared = dashboardApi(KEY, { placeholder: 'never' })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useSubcategories = () => useGet<Subcategory[]>('subcategories', '/subcategories')
export const useVariables = () => useGet<Variable[]>('variables', '/variables')
export const useValues = (year: number) => useGet<Value[]>('values', '/values', { year })
export const useSummary = (year: number) => useGet<Summary>('summary', '/summary', { year })
export const useSeries = (variableId: string, year: number) =>
  useGet<Series>('series', `/variables/${variableId}/series`, { year }, Boolean(variableId))

