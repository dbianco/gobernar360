import { downloadUrl, type Query } from '../../api/client'
import { dashboardApi } from '../../platform/dashboardApi'
import type { Page, Results, Summary, Survey, SurveyRow } from './types'

export const KEY = 'surveys'

const shared = dashboardApi(KEY, { placeholder: 'query' })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useSummary = () => useGet<Summary>('summary', '/summary')
export const useSurveys = (query: Query) => useGet<Page<SurveyRow>>('surveys', '/surveys', query)
export const useSurvey = (id: string) => useGet<Survey>('survey', `/surveys/${id}`)
export const useResults = (id: string) => useGet<Results>('results', `/surveys/${id}/results`)

export const resultsCsv = (id: string) => downloadUrl(`${BASE}/surveys/${id}/results.csv`)

