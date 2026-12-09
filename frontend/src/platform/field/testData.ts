import type { Subject } from '../subjects/types'
import type { Inspection, Visit } from './types'

export const PLAZA: Subject = {
  access: 'visible',
  kind: 'project',
  dashboard_key: 'projects',
  ref: 'pr-1',
  label: 'Plaza central',
  path: '/d/projects/projects/pr-1',
  color: null,
}
export const CORDON: Subject = {
  access: 'visible',
  kind: 'project',
  dashboard_key: 'projects',
  ref: 'pr-2',
  label: 'Cordón cuneta',
  path: '/d/projects/projects/pr-2',
  color: null,
}
export const HIDDEN: Subject = {
  access: 'restricted',
  kind: 'project',
  dashboard_key: null,
  ref: null,
  label: null,
  path: null,
  color: null,
}

export const FIRST: Visit = {
  id: 'v-1',
  subject: PLAZA,
  note: 'Mirar el cordón',
  state: 'open',
  position: 0,
  assignee_id: 'u-1',
  given_by: 'Leo Paz',
  place: [-31.5, -62.3],
  done_on: null,
}
export const SECOND: Visit = { ...FIRST, id: 'v-2', subject: CORDON, note: '', place: null, position: 1 }
export const MADE: Visit = {
  ...FIRST,
  id: 'v-3',
  state: 'done',
  done_on: '2026-03-10',
  subject: { ...PLAZA, label: 'Escuela 12', ref: 'pr-3' },
}

export const SEEN: Inspection = {
  id: 'i-1',
  subject: PLAZA,
  visit_id: null,
  inspector: 'Ana Gómez',
  note: 'Cordón roto',
  recorded_at: '2026-03-10T14:00:00Z',
  received_at: '2026-03-10T14:01:00Z',
  clock_off: false,
  location: { type: 'Point', coordinates: [-62.3, -31.5] },
  accuracy_m: 12,
  corrects_id: null,
  photo_ids: ['p-1', 'p-2'],
}
