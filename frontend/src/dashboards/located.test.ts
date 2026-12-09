import { expect, it } from 'vitest'

import { dashboards } from './registry'

it('opens the screen of each record that has a place', () => {
  const located = dashboards.flatMap((dashboard) =>
    (dashboard.located ?? []).map((kind) => [dashboard.key, kind] as const),
  )

  expect(located.map(([key, kind]) => [key, kind.dashboard, kind.record, kind.path('x')])).toEqual([
    ['projects', 'projects', 'projects', '/d/projects/projects/x'],
    ['economic', 'economic', 'actors', '/d/economic/actors/x'],
    ['social', 'social', 'households', '/d/social/households/x'],
    ['complaints', 'complaints', 'complaints', '/d/complaints/complaints/x'],
    ['traffic', 'traffic', 'incidents', '/d/traffic/incidents/x'],
  ])
  // Where a family lives and where an incident was are kept from viewers.
  expect(located.map(([, kind]) => kind.individualLevel)).toEqual([
    'viewer',
    'viewer',
    'editor',
    'viewer',
    'editor',
  ])
  // Every one hangs from its dashboard's own address.
  for (const [key, kind] of located) {
    const { basePath } = dashboards.find((dashboard) => dashboard.key === key)!
    expect(kind.path('x').startsWith(`${basePath}/`)).toBe(true)
  }
})
