import type { Query } from '../../api/client'
import { COMMITMENTS, NOTICES } from '../../platform/commitments/api'
import type { Page } from '../../platform/types'
import { dashboardApi } from '../../platform/dashboardApi'
import type {
  AgendaProposal,
  Commitment,
  MeetingDetail,
  MeetingRow,
  Summary,
} from './types'

export const KEY = 'cabinet'

const shared = dashboardApi(KEY, { refresh: [KEY, COMMITMENTS, NOTICES, 'overview'] })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useSummary = () => useGet<Summary>('summary', '/summary')
export const useMeetings = (query: Query) => useGet<Page<MeetingRow>>('meetings', '/meetings', query)
export const useMeeting = (id: string) => useGet<MeetingDetail>('meeting', `/meetings/${id}`)
export const useAgendaProposal = (date: string) =>
  useGet<AgendaProposal>('proposal', '/agenda-proposal', { date }, date !== '')
export const useCommitments = (query: Query) =>
  useGet<Page<Commitment>>('commitments', '/commitments', query)

/** The meeting being prepared or held, if any: it is always the latest. */
export function useOpenMeeting() {
  const latest = useMeetings({ limit: 1, offset: 0 })
  return { ...latest, open: latest.data?.items.find((meeting) => !meeting.closed) ?? null }
}

/** For answers without a body, so that a success can be told from a failure. */
export async function done(request: Promise<unknown>): Promise<true> {
  await request
  return true
}
