import type { Subject } from '../subjects/types'

export type VisitState = 'open' | 'done' | 'dropped'

/** Something the signed-in member was given to visit. */
export interface Visit {
  id: string
  subject: Subject
  note: string
  state: VisitState
  position: number
  assignee_id: string
  given_by: string
  /** [latitude, longitude] of the record, when it has a place. */
  place: [number, number] | null
  done_on: string | null
}

/** What somebody saw at a record. */
export interface Inspection {
  id: string
  subject: Subject
  visit_id: string | null
  inspector: string
  note: string
  recorded_at: string
  received_at: string
  /** The phone's clock and the server's disagree. */
  clock_off: boolean
  location: { type: 'Point'; coordinates: [number, number] } | null
  accuracy_m: number | null
  corrects_id: string | null
  photo_ids: string[]
}

/** What the phone sends: the ids are its own, which is what makes sending twice harmless. */
export interface InspectionInput {
  id: string
  subject: { dashboard_key: string; kind: string; ref: string }
  visit_id: string | null
  note: string
  recorded_at: string
  location: { type: 'Point'; coordinates: [number, number] } | null
  accuracy_m: number | null
  corrects_id: string | null
}

/** How far a photo of an inspection is sent. */
export const MAX_PHOTOS = 6
