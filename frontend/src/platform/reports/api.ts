import { useQuery } from '@tanstack/react-query'

import { api, openFile } from '../../api/client'
import { useAction } from '../useAction'
import type { PublicationCheck, ReportPreview, ReportSummary } from './types'

const KEY = 'reports'

export function useReports() {
  return useQuery({ queryKey: [KEY], queryFn: () => api<ReportSummary[]>('/reports') })
}

export function usePreview(year: number, month: number) {
  return useQuery({
    queryKey: [KEY, 'preview', year, month],
    queryFn: () => api<ReportPreview>(`/reports/preview/${year}/${month}`),
  })
}

/** Closing, reopening and publishing; every change refreshes the list and the public page. */
export function useReportAction() {
  return useAction([KEY, 'publication'])
}

export function usePublicationCheck(id: string) {
  return useQuery({
    queryKey: [KEY, 'check', id],
    queryFn: () => api<PublicationCheck>(`/reports/${id}/publication-check`),
    // What the texts say can change by reopening and closing: always ask again.
    gcTime: 0,
  })
}

export const closeMonth = (
  year: number,
  month: number,
  comments: Record<string, string>,
  note: string,
) =>
  api<ReportSummary>(`/reports/${year}/${month}/close`, {
    method: 'POST',
    body: { comments, note },
  })

/** The document closing the month would give, with what is typed, in a tab of its own. */
export const openDraftPdf = (
  year: number,
  month: number,
  comments: Record<string, string>,
  note: string,
) => openFile(`/reports/preview/${year}/${month}/pdf`, { method: 'POST', body: { comments, note } })

/** The document the public would get if the report were published now. */
export const openPublicPdf = (id: string) => openFile(`/reports/${id}/public-preview.pdf`)

export const reopenReport = (id: string) =>
  api<ReportSummary>(`/reports/${id}/reopen`, { method: 'POST' })

/** True once it is done: the answer has no body to tell it by. */
export const setReportPublished = (id: string, published: boolean) =>
  api(`/reports/${id}/publication`, { method: 'PUT', body: { published } }).then(() => true)
