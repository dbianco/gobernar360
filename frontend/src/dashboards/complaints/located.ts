import type { LocatedKind } from '../../platform/geo/types'

export const COMPLAINTS: LocatedKind = {
  dashboard: 'complaints',
  record: 'complaints',
  individualLevel: 'viewer',
  path: (id) => `/d/complaints/complaints/${id}`,
}
