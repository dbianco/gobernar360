import type { ReactElement } from 'react'

import type { AccessLevel } from '../../platform/types'
import { makeMe } from '../../test/fixtures'
import { renderApp } from '../../test/render'
import { mockApi } from '../../test/server'
import {
  AREAS,
  BUDGET,
  DEBT,
  FUNCTIONS,
  HEALTH,
  LAST_YEAR,
  OWN,
  REVENUES,
  SOURCES,
  TAXES,
  URBAN,
  WORKS,
} from './testData'
import type { Budget, Classification } from './types'

export const BASE = '/dashboards/budget'

/** Mock the municipality's budgets and its classifier; returns the requests received. */
export function mockCatalog(
  budgets: Budget[] = [BUDGET, LAST_YEAR],
  classifications: Classification[] = [AREAS, FUNCTIONS, SOURCES, REVENUES],
) {
  const entries = [WORKS, HEALTH, URBAN, DEBT, OWN, TAXES]
  return {
    budgets: mockApi('get', `${BASE}/budgets`, budgets as never),
    classifications: mockApi('get', `${BASE}/classifications`, classifications as never),
    categories: mockApi('get', `${BASE}/categories`, ({ url }) => {
      const wanted = url.searchParams.get('classification_id')
      return entries.filter((row) => !wanted || row.classification_id === wanted) as never
    }),
  }
}

/** Render a budget screen for a member with the given level. */
export function renderBudget(
  ui: ReactElement,
  options: {
    level?: AccessLevel
    route?: string
    budgets?: Budget[]
    classifications?: Classification[]
  } = {},
) {
  const requests = mockCatalog(options.budgets, options.classifications)
  const view = renderApp(ui, {
    me: makeMe({ dashboards: { budget: options.level ?? 'editor' } }),
    route: options.route ?? '/d/budget',
  })
  return { ...view, requests }
}
