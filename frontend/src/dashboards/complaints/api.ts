import { api, downloadUrl, type Query } from '../../api/client'
import type { DocumentQuery, Lookup } from '../../platform/people/types'
import { dashboardApi } from '../../platform/dashboardApi'
import type {
  Calendar,
  Complaint,
  ComplaintDetail,
  ComplaintType,
  Intake,
  Named,
  Page,
  Queue,
  Summary,
} from './types'

export const KEY = 'complaints'

const shared = dashboardApi(KEY, { placeholder: 'query' })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useAreas = () => useGet<Named[]>('areas', '/areas')
export const useZones = () => useGet<Named[]>('zones', '/zones')
export const useTypes = () => useGet<ComplaintType[]>('types', '/types')
export const useCalendar = () => useGet<Calendar>('calendar', '/calendar')
export const useIntake = () => useGet<Intake>('intake', '/intake')
export const useComplaints = (query: Query) =>
  useGet<Page<Complaint>>('complaints', '/complaints', query)
export const useComplaint = (id: string) =>
  useGet<ComplaintDetail>('complaint', `/complaints/${id}`)
export const useQueues = () => useGet<Queue[]>('queues', '/queues')
// Another area's rows must never stand in for this one's while it loads.
export const useQueue = (areaId: string) =>
  useGet<Complaint[]>('queue', `/queues/${areaId}`, undefined, {
    enabled: areaId !== '',
    keepPrevious: false,
  })
export const useSummary = (query: Query) => useGet<Summary>('summary', '/summary', query)

export const lookupPerson = (document: DocumentQuery) =>
  api<Lookup>(`${BASE}/people/lookup`, { query: document })

export const photoUrl = (complaintId: string, photoId: string) =>
  downloadUrl(`${BASE}/complaints/${complaintId}/photos/${photoId}`)

