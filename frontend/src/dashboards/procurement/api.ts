import { type Query } from '../../api/client'
import { dashboardApi } from '../../platform/dashboardApi'
import type { Party } from '../../platform/parties/types'
import type { Page, Settings, Summary, Tender, TenderEvent, TenderRow } from './types'

export const KEY = 'procurement'
/**
 * What a change refreshes: the purchases, the general overview, what others may link to and
 * what can be published.
 */
export const REFRESH = [KEY, 'overview', 'subjects', 'publication']

const shared = dashboardApi(KEY, { refresh: REFRESH, answerless: true })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useSummary = (query: Query) => useGet<Summary>('summary', '/summary', query)
export const useTenders = (query: Query) => useGet<Page<TenderRow>>('tenders', '/tenders', query)
export const useTender = (id: string) => useGet<Tender>('tender', `/tenders/${id}`)
export const useHistory = (id: string, query: Query) =>
  useGet<Page<TenderEvent>>('history', `/tenders/${id}/history`, query)
export const useSettings = () => useGet<Settings>('settings', '/settings')
export const useParties = (q: string) => useGet<Party[]>('parties', '/parties', { q, limit: 20 })

