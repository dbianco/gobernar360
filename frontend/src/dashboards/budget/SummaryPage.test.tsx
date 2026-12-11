import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { SummaryPage } from './SummaryPage'
import {
  AREAS,
  BUDGET,
  FIGURES,
  FUNCTIONS,
  LAST_YEAR,
  makeGroup,
  makeSummary,
  NEXT_YEAR,
  RESOURCE_FIGURES,
  SOURCES,
} from './testData'
import { BASE, renderBudget } from './testRender'

const label = (key: string, options = {}) => t(`budget.summary.${key}`, options)
const region = async (key: string) => within(await screen.findByRole('region', { name: label(key) }))

function mockSummary(summary = makeSummary()) {
  const breakdown = mockApi('get', `${BASE}/summary/by/:id`, [makeGroup()] as never)
  return { breakdown, requests: mockApi('get', `${BASE}/summary`, summary as never) }
}

it('shows the execution against the plan, and what is left', async () => {
  const { requests } = mockSummary()
  renderBudget(<SummaryPage />)

  const expenses = await region('expenses')
  expect(expenses.getByText(/^\$\s1\.200$/)).toBeInTheDocument()
  expect(expenses.getByText(/^\$\s1\.000 aprobado, \$\s200 en modificaciones$/)).toBeVisible()
  expect(expenses.getByText(label('ofCurrent', { ratio: '50 %' }))).toBeInTheDocument()
  expect(expenses.getByText(label('ofCurrent', { ratio: '25 %' }))).toBeInTheDocument()
  expect(expenses.getByText(label('exceeded', { count: 1 }))).toBeInTheDocument()
  const resources = await region('resources')
  expect(resources.getByText(label('ofEstimated', { ratio: '40 %' }))).toBeInTheDocument()
  // The latest year that started, up to the last month loaded.
  expect(requests[0].url.searchParams.get('year')).toBe('2026')
  expect(requests[0].url.searchParams.get('through')).toBeNull()
  expect(screen.getByLabelText(label('through'))).toHaveValue('9')
})

it('writes the headline amounts in millions and keeps the full figure under the pointer', async () => {
  const big = {
    ...FIGURES,
    approved: '4744000000.00',
    modifications: '35000000.00',
    current: '4779000000.00',
    executed: '3839909615.00',
    paid: '3519671407.00',
    available: '939090385.00',
  }
  mockSummary(makeSummary({ expenses: big }))
  renderBudget(<SummaryPage />)

  const expenses = await region('expenses')
  const current = expenses.getByText(/^\$\s4\.779 M$/)
  expect(current).toHaveAttribute('title', expect.stringMatching(/^\$\s4\.779\.000\.000$/))
  expect(expenses.getByText(/^\$\s3\.839,9 M$/)).toBeVisible()
  expect(expenses.getByText(/^\$\s939,1 M$/)).toBeVisible()
  expect(expenses.getByText(/^\$\s4\.744 M aprobado, \$\s35 M en modificaciones$/)).toBeVisible()
})

it('shows each area with the way to its lines, and the whole', async () => {
  mockSummary()
  renderBudget(<SummaryPage />)

  const areas = await region('byArea')
  const works = areas.getByRole('row', { name: /^Obras/ })
  expect(within(works).getByRole('link', { name: 'Obras' })).toHaveAttribute(
    'href',
    '/d/budget/lines?year=2026&kind=expense&category_id=a-1',
  )
  expect(works).toHaveTextContent(t('budget.figures.lines', { count: 2 }))
  const without = areas.getByRole('row', { name: new RegExp(t('budget.figures.withoutArea')) })
  expect(within(without).queryByRole('link')).not.toBeInTheDocument()
  expect(without).toHaveTextContent('108,3 %')
  expect(without).toHaveTextContent(/-\$\s100/)
  expect(areas.getByRole('row', { name: /^Total/ })).toHaveTextContent('50 %')
})

it('goes to another year, and to an earlier month', async () => {
  const { requests } = mockSummary()
  renderBudget(<SummaryPage />)
  const user = userEvent.setup()
  await region('byArea')

  await user.selectOptions(screen.getByLabelText(label('through')), '3')
  await waitFor(() => expect(requests.at(-1)!.url.searchParams.get('through')).toBe('3'))
  await user.selectOptions(screen.getByLabelText(label('budget')), '2025')

  await waitFor(() => expect(requests.at(-1)!.url.searchParams.get('year')).toBe('2025'))
  // Another year starts from its own last month.
  expect(requests.at(-1)!.url.searchParams.get('through')).toBeNull()
})

it.each([
  ['/d/budget?year=2025', '2025'],
  // A year without a budget.
  ['/d/budget?year=1999', '2026'],
])('opens the year of its address: %s', async (route, year) => {
  const { requests } = mockSummary()
  renderBudget(<SummaryPage />, { route, budgets: [NEXT_YEAR, BUDGET, LAST_YEAR] })

  await waitFor(() => expect(requests[0]?.url.searchParams.get('year')).toBe(year))
  await region('byArea')
})

it('opens next year when it is the only one', async () => {
  const { requests } = mockSummary()
  renderBudget(<SummaryPage />, { budgets: [NEXT_YEAR] })

  await waitFor(() => expect(requests[0]?.url.searchParams.get('year')).toBe('2027'))
  await region('byArea')
})

it('offers the budget to download', async () => {
  mockSummary()
  renderBudget(<SummaryPage />)

  expect(await screen.findByRole('link', { name: label('downloadLines') })).toHaveAttribute(
    'href',
    '/api/dashboards/budget/export/lines.csv?budget_id=b-26',
  )
  expect(screen.getByRole('link', { name: label('downloadPackage') })).toHaveAttribute(
    'href',
    '/api/dashboards/budget/export/package.zip?budget_id=b-26',
  )
})

it('shows every month as a table too', async () => {
  mockSummary()
  renderBudget(<SummaryPage />)
  const user = userEvent.setup()
  const months = await region('months')

  await user.click(months.getByRole('button', { name: t('app.chart.showTable') }))

  expect(months.getAllByRole('row')).toHaveLength(13)
  expect(months.getByRole('row', { name: /^Enero \$\s600 \$\s300$/ })).toBeInTheDocument()
  await user.click(months.getByRole('button', { name: t('app.chart.showChart') }))
  expect(months.queryByRole('table')).not.toBeInTheDocument()
  const resources = await region('resourceMonths')
  await user.click(resources.getByRole('button', { name: t('app.chart.showTable') }))
  expect(resources.getByRole('row', { name: /^Enero \$\s400 \$\s80$/ })).toBeInTheDocument()
})

it('leaves out the monthly estimate of a municipality that has none', async () => {
  const summary = makeSummary()
  mockSummary({ ...summary, months: summary.months.map((row) => ({ ...row, estimated: null })) })
  renderBudget(<SummaryPage />)
  const resources = await region('resourceMonths')

  await userEvent.click(resources.getByRole('button', { name: t('app.chart.showTable') }))

  expect(resources.getByRole('row', { name: /^Enero \$\s400$/ })).toBeInTheDocument()
})

it('shows the budget by any other classification, of expenses or of resources', async () => {
  const { breakdown } = mockSummary()
  renderBudget(<SummaryPage />)
  const user = userEvent.setup()
  const section = await region('breakdown')

  expect(await section.findByRole('row', { name: /^01 Obras/ })).toBeInTheDocument()
  // The areas have their own table.
  expect(section.queryByRole('option', { name: AREAS.name })).not.toBeInTheDocument()
  expect(breakdown[0].url.pathname).toMatch(new RegExp(`/${FUNCTIONS.id}$`))
  expect(Object.fromEntries(breakdown[0].url.searchParams)).toEqual({
    year: '2026',
    through: '9',
    kind: 'expense',
  })
  expect(section.queryByLabelText(label('show'))).not.toBeInTheDocument()
  await user.selectOptions(section.getByLabelText(label('classification')), SOURCES.id)
  await user.selectOptions(section.getByLabelText(label('show')), 'resource')

  await waitFor(() => expect(breakdown.at(-1)!.url.searchParams.get('kind')).toBe('resource'))
  expect(breakdown.at(-1)!.url.pathname).toMatch(new RegExp(`/${SOURCES.id}$`))
  // Resources are collected, and nobody pays them.
  expect(section.getByText(t('budget.figures.collected'))).toBeInTheDocument()
  expect(section.queryByText(t('budget.figures.paid'))).not.toBeInTheDocument()
})

it('names the lines without an entry, and says when there are none', async () => {
  mockSummary()
  mockApi('get', `${BASE}/summary/by/${FUNCTIONS.id}`, [makeGroup({ id: null, lines: 1 })] as never)
  mockApi('get', `${BASE}/summary/by/${SOURCES.id}`, [])
  renderBudget(<SummaryPage />)
  const section = await region('breakdown')

  expect(await section.findByText(t('budget.figures.without'))).toBeInTheDocument()
  await userEvent.selectOptions(section.getByLabelText(label('classification')), SOURCES.id)

  expect(await section.findByText(t('app.chart.noData'))).toBeInTheDocument()
})

it('says what is missing of a budget just approved', async () => {
  const nothing = { ...FIGURES, modifications: '0.00', executed: '0.00' }
  const summary = makeSummary()
  mockSummary({
    ...summary,
    last_loaded_month: null,
    expenses: nothing,
    resources: RESOURCE_FIGURES,
    exceeded_lines: 0,
    by_area: [],
    months: summary.months.map(({ month }) => ({
      month,
      committed: '0.00',
      paid: '0.00',
      estimated: null,
      collected: '0.00',
    })),
  })
  renderBudget(<SummaryPage />, { classifications: [] })

  expect(await screen.findByText(label('notLoaded'))).toBeInTheDocument()
  expect(screen.getByText(label('currentUnchanged'))).toBeInTheDocument()
  expect(screen.getByText(label('noneExceeded'))).toBeInTheDocument()
  expect(screen.getByText(label('noAreas'))).toBeInTheDocument()
  expect(screen.getAllByText(t('app.chart.noData'))).toHaveLength(2)
  expect(screen.queryByRole('region', { name: label('breakdown') })).not.toBeInTheDocument()
})

it('sends whoever loads data to load the first budget', async () => {
  renderBudget(<SummaryPage />, { budgets: [] })

  expect(await screen.findByRole('link', { name: label('goToLoad') })).toHaveAttribute(
    'href',
    '/d/budget/load',
  )
})

it('tells whoever only reads that there is none yet', async () => {
  renderBudget(<SummaryPage />, { budgets: [], level: 'viewer' })

  expect(await screen.findByText(label('emptyViewerBody'))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('goToLoad') })).not.toBeInTheDocument()
})

it('says why the summary cannot be shown', async () => {
  mockApiError('get', `${BASE}/summary`, 403, 'forbidden')
  renderBudget(<SummaryPage />)

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

it('says why a breakdown cannot be shown, with the rest on screen', async () => {
  mockSummary()
  mockApiError('get', `${BASE}/summary/by/:id`, 404, 'not_found')
  renderBudget(<SummaryPage />)

  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
  await region('byArea')
})
