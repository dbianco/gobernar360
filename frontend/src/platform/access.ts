import type { AccessLevel, Me } from './types'

const LEVEL_ORDER: AccessLevel[] = ['viewer', 'editor', 'admin']

/** Whether the user has at least `min` access to the dashboard in the active municipality. */
export function hasLevel(me: Me | null, key: string, min: AccessLevel): boolean {
  const level = me?.dashboards.find((dashboard) => dashboard.key === key)?.level
  return level !== undefined && LEVEL_ORDER.indexOf(level) >= LEVEL_ORDER.indexOf(min)
}

export function activeMembership(me: Me | null) {
  return me?.memberships.find((m) => m.municipality.id === me.active_municipality_id) ?? null
}

/** Whether the user may manage the open data of the active municipality. */
export function managesOpenData(me: Me | null): boolean {
  const membership = activeMembership(me)
  return membership !== null && (membership.is_admin || membership.manages_open_data)
}
