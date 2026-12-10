import { useQuery } from '@tanstack/react-query'

import { api, downloadUrl } from '../../api/client'
import type { SubjectRef } from '../subjects/types'
import { useAction } from '../useAction'
import type { Inspection, InspectionInput, Visit } from './types'

/** First part of these queries' keys, for changes that must refresh them. */
export const FIELD = 'field'
const BASE = '/field'

export function useVisits() {
  return useQuery({ queryKey: [FIELD, 'visits'], queryFn: () => api<Visit[]>(`${BASE}/visits`) })
}

/** What was seen at a record, newest first. */
export function useInspections({ dashboard_key, kind, ref }: SubjectRef) {
  return useQuery({
    queryKey: [FIELD, 'inspections', dashboard_key, kind, ref],
    queryFn: () => api<Inspection[]>(`${BASE}/inspections`, { query: { dashboard_key, kind, ref } }),
  })
}

export const useFieldAction = () => useAction([FIELD])

export const giveVisit = (body: { subject: SubjectRef; assignee_id: string; note: string }) =>
  api<Visit>(`${BASE}/visits`, { method: 'POST', body })

export const orderVisits = (ids: string[]) =>
  api(`${BASE}/visits/order`, { method: 'PUT', body: { ids } })

export const dropVisit = (id: string) => api(`${BASE}/visits/${id}`, { method: 'DELETE' })

/** The id is the phone's: sending the same one again answers what was stored. */
export const sendInspection = (input: InspectionInput) =>
  api<Inspection>(`${BASE}/inspections/${input.id}`, {
    method: 'PUT',
    body: { ...input, id: undefined },
  })

export const sendPhoto = (inspectionId: string, photoId: string, photo: Blob) =>
  api(`${BASE}/inspections/${inspectionId}/photos/${photoId}`, { method: 'PUT', file: photo })

export const photoUrl = (inspectionId: string, photoId: string) =>
  downloadUrl(`${BASE}/inspections/${inspectionId}/photos/${photoId}`)

/** The phone's maps, with the way to a place. */
export const directionsUrl = ([latitude, longitude]: [number, number]) =>
  `https://www.google.com/maps/dir/?api=1&destination=${latitude},${longitude}`
