import type { LocatedKind } from '../../platform/geo/types'

/** Where an incident was is shown to editors and above; viewers get counts per zone. */
export const INCIDENTS: LocatedKind = {
  dashboard: 'traffic',
  record: 'incidents',
  individualLevel: 'editor',
  path: (id) => `/d/traffic/incidents/${id}`,
}
