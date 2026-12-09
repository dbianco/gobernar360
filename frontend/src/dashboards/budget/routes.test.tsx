import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import App from '../../App'
import type { AccessLevel } from '../../platform/types'
import { t } from '../../test/render'
import { mockApi } from '../../test/server'
import BudgetRoutes from './routes'
import { makeDetail, makeLine, makeSummary } from './testData'
import { BASE, renderBudget } from './testRender'

function renderRoutes(level: AccessLevel, route = '/d/budget') {
  mockApi('get', `${BASE}/summary`, makeSummary() as never)
  mockApi('get', `${BASE}/summary/by/:id`, [])
  mockApi('get', `${BASE}/budgets/:id/lines`, { items: [makeLine()], total: 1 } as never)
  mockApi('get', `${BASE}/lines/l-1`, makeDetail() as never)
  mockApi('get', `${BASE}/lines/l-1/history`, { items: [], total: 0 })
  mockApi('get', '/imports/dashboards/budget/kinds', [])
  mockApi('get', '/imports/dashboards/budget', { items: [], total: 0 })
  return renderBudget(
    <Routes>
      <Route path="/d/budget/*" element={<BudgetRoutes />} />
    </Routes>,
    { level, route },
  )
}

// The one of the files is called the same in every dashboard.
const nameOf = (key: string) => t(key === 'load' ? 'imports.tab' : `budget.tabs.${key}`)
const tab = (key: string) => screen.queryByRole('tab', { name: nameOf(key) })
const tabs = () => screen.getAllByRole('tab').map((element) => element.textContent)

it.each([
  ['viewer', ['summary', 'lines']],
  ['editor', ['summary', 'lines', 'load']],
  ['admin', ['summary', 'lines', 'load', 'parameters']],
] as const)('offers a %s the sections they can use', async (level, sections) => {
  renderRoutes(level)

  await screen.findByRole('region', { name: t('budget.summary.byArea') })
  expect(tabs()).toEqual(sections.map(nameOf))
})

it.each([
  ['viewer', 'load'],
  ['editor', 'parameters'],
] as const)('keeps a %s out of %s', async (level, section) => {
  renderRoutes(level, `/d/budget/${section}`)

  expect(await screen.findByText(t('dashboards.forbiddenTitle'))).toBeInTheDocument()
})

it('moves between sections with the tabs', async () => {
  renderRoutes('admin')
  const user = userEvent.setup()

  await user.click(await screen.findByRole('tab', { name: t('budget.tabs.lines') }))
  expect(await screen.findByRole('link', { name: '1.01' })).toBeInTheDocument()
  await user.click(screen.getByRole('link', { name: '1.01' }))
  // A line is part of the lines.
  expect(await screen.findByRole('heading', { name: '1.01 · Pavimento' })).toBeInTheDocument()
  expect(tab('lines')).toHaveAttribute('aria-selected', 'true')
  await user.click(tab('load')!)
  expect(await screen.findByText(t('imports.noHistory'))).toBeInTheDocument()
  await user.click(tab('parameters')!)
  expect(await screen.findByText(t('budget.parameters.classifications'))).toBeInTheDocument()
  await user.click(tab('summary')!)

  await waitFor(() => expect(tab('summary')).toHaveAttribute('aria-selected', 'true'))
})

it('is one of the dashboards of the application', async () => {
  renderRoutes('viewer').unmount()

  renderBudget(<App />, { level: 'viewer' })

  expect(await screen.findByRole('heading', { name: t('budget.title'), level: 2 })).toBeVisible()
  expect(await screen.findByRole('region', { name: t('budget.summary.byArea') })).toBeVisible()
})

it('goes to the summary from an address that does not exist', async () => {
  renderRoutes('viewer', '/d/budget/nothing')

  expect(
    await screen.findByRole('region', { name: t('budget.summary.byArea') }),
  ).toBeInTheDocument()
})
