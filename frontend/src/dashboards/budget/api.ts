import { type Query } from '../../api/client'
import { dashboardApi } from '../../platform/dashboardApi'
import type {
  Budget,
  Category,
  Classification,
  Group,
  Line,
  LineDetail,
  LineEvent,
  Page,
  Summary,
} from './types'

export const KEY = 'budget'
/**
 * What a change to the budget refreshes: it, the general overview, the kinds of file (their
 * columns are the classifications) and the lines projects are charged to.
 */
export const REFRESH = [KEY, 'overview', 'imports', 'subjects', 'projects']

const shared = dashboardApi(KEY, { refresh: REFRESH, answerless: true })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useBudgets = () => useGet<Budget[]>('budgets', '/budgets')
export const useClassifications = () => useGet<Classification[]>('classifications', '/classifications')
export const useCategories = (classificationId?: string) =>
  useGet<Category[]>('categories', '/categories', { classification_id: classificationId })
export const useSummary = (query: Query, enabled: boolean) =>
  useGet<Summary>('summary', '/summary', query, enabled)
export const useBreakdown = (classificationId: string, query: Query) =>
  useGet<Group[]>('breakdown', `/summary/by/${classificationId}`, query)
export const useLines = (budgetId: string, query: Query) =>
  useGet<Page<Line>>('lines', `/budgets/${budgetId}/lines`, query)
export const useLine = (id: string) => useGet<LineDetail>('line', `/lines/${id}`)

export const useLineHistory = (id: string, query: Query) =>
  useGet<Page<LineEvent>>('history', `/lines/${id}/history`, query)

