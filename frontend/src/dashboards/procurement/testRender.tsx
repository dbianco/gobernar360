import type { ReactElement } from 'react'

import type { AccessLevel } from '../../platform/types'
import { makeMe } from '../../test/fixtures'
import { renderApp } from '../../test/render'

export const BASE = '/dashboards/procurement'

/** Render a purchases screen for a member with the given level. */
export function renderProcurement(
  ui: ReactElement,
  options: { level?: AccessLevel; route?: string } = {},
) {
  return renderApp(ui, {
    me: makeMe({ dashboards: { procurement: options.level ?? 'editor' } }),
    route: options.route ?? '/d/procurement',
  })
}
