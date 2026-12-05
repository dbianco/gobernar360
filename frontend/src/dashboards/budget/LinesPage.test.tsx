import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { answerConfirm } from '../../test/confirm'
import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { LinesPage } from './LinesPage'
import {
  AREAS,
  BUDGET,
  FIGURES,
  LAST_YEAR,
  makeDetail,
  makeLine,
  RESOURCE_FIGURES,
  SOURCES,
} from './testData'
import { BASE, renderBudget } from './testRender'
import type { Line } from './types'

const label = (key: string, options = {}) => t(`budget.list.${key}`, options)
const form = (key: string) => t(`budget.lineForm.${key}`)
const budgetForm = (key: string) => t(`budget.budgetForm.${key}`)
const ROUTE = '/d/budget/lines'
const TAXES_LINE = makeLine({
  id: 'l-2',
  kind: 'resource',
  code: '11',
  name: 'Tasas',
  categories: [],
  figures: { ...RESOURCE_FIGURES, available: '-5.00' },
})
const OVER = makeLine({
  id: 'l-3',
  code: '1.02',
  name: 'Luces',
  figures: { ...FIGURES, available: '-100.00' },
})

function mockLines(items: Line[] = [makeLine(), OVER, TAXES_LINE], total = items.length) {
  return mockApi('get', `${BASE}/budgets/:id/lines`, { items, total } as never)
}

const dialog = async (name: string) => within(await screen.findByRole('dialog', { name }))
const button = (name: string) => screen.getByRole('button', { name })

it('lists the lines of the budget with what each has left', async () => {
  const requests = mockLines()
  renderBudget(<LinesPage />, { route: ROUTE })

  const pavement = await screen.findByRole('row', { name: /Pavimento/ })
  expect(within(pavement).getByRole('link', { name: '1.01' })).toHaveAttribute(
    'href',
    '/d/budget/lines/l-1',
  )
  await waitFor(() => expect(pavement).toHaveTextContent('Obras'))
  expect(pavement).toHaveTextContent('50 %')
  expect(within(pavement).queryByText(label('exceeded'))).not.toBeInTheDocument()
  const lights = screen.getByRole('row', { name: /Luces/ })
  expect(within(lights).getByText(label('exceeded'))).toBeInTheDocument()
  // Collecting more than expected is not going over.
  const taxes = screen.getByRole('row', { name: /Tasas/ })
  expect(within(taxes).queryByText(label('exceeded'))).not.toBeInTheDocument()
  expect(taxes).toHaveTextContent(t('budget.kind.resource'))
  expect(requests[0].url.pathname).toMatch(/b-26/)
  expect(screen.getByText(label('ordinance', { ordinance: BUDGET.ordinance }))).toBeInTheDocument()
})

it('searches and filters on the server', async () => {
  const requests = mockLines()
  renderBudget(<LinesPage />, { route: ROUTE })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.type(screen.getByRole('searchbox', { name: t('app.search') }), 'pav')
  await user.selectOptions(screen.getByLabelText(label('kind')), 'expense')
  await screen.findByRole('option', { name: 'Salud' })
  await user.selectOptions(screen.getByLabelText(label('area')), 'Salud')

  await waitFor(() =>
    expect(Object.fromEntries(requests.at(-1)!.url.searchParams)).toEqual({
      q: 'pav',
      kind: 'expense',
      category_id: 'a-2',
      limit: '10',
      offset: '0',
    }),
  )
  await user.selectOptions(screen.getByLabelText(label('kind')), '')
  await waitFor(() => expect(requests.at(-1)!.url.searchParams.get('kind')).toBeNull())
})

it.each([
  ['', 'executedRatio'],
  ['expense', 'committedRatio'],
  ['resource', 'collectedRatio'],
])('says what the percentage of "%s" is', async (kind, ratio) => {
  mockLines()
  renderBudget(<LinesPage />, { route: `${ROUTE}?kind=${kind}` })

  const named = t(`budget.figures.${ratio}`)
  const headers = await screen.findAllByRole('columnheader')
  expect(headers.some((header) => header.textContent.startsWith(named))).toBe(true)
})

it('opens with the filters of its address, as the summary links them', async () => {
  const requests = mockLines()
  renderBudget(<LinesPage />, { route: `${ROUTE}?year=2025&kind=expense&category_id=a-1` })

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].url.pathname).toMatch(/b-25/)
  expect(requests[0].url.searchParams.get('category_id')).toBe('a-1')
  await screen.findByRole('option', { name: 'Obras' })
  expect(screen.getByLabelText(label('area'))).toHaveValue('a-1')
})

it('goes to another year', async () => {
  const requests = mockLines()
  renderBudget(<LinesPage />, { route: ROUTE })
  await screen.findByRole('row', { name: /Pavimento/ })

  await userEvent.selectOptions(screen.getByLabelText(t('budget.summary.budget')), '2025')

  await waitFor(() => expect(requests.at(-1)!.url.pathname).toMatch(/b-25/))
})

it('tells an empty budget from a search that finds nothing', async () => {
  mockLines([])
  renderBudget(<LinesPage />, { route: ROUTE, classifications: [SOURCES] })

  expect(await screen.findByText(label('noLines'))).toBeInTheDocument()
  // Without areas there is nothing to filter by.
  expect(screen.queryByLabelText(label('area'))).not.toBeInTheDocument()
  await userEvent.type(screen.getByRole('searchbox', { name: t('app.search') }), 'x')

  expect(await screen.findByText(label('empty'))).toBeInTheDocument()
})

it('takes the most general of the classifications of who spends as the areas', async () => {
  mockLines()
  const units = { ...AREAS, id: 'c-unit', name: 'Dirección', level: 2 }
  renderBudget(<LinesPage />, { route: ROUTE, classifications: [units, AREAS] })

  expect(await screen.findByRole('row', { name: /Pavimento.*Obras/ })).toBeInTheDocument()
})

it('adds a line with an entry of each classification that applies to it', async () => {
  mockLines()
  const requests = mockApi('post', `${BASE}/lines`, makeLine() as never, 201)
  renderBudget(<LinesPage />, { route: ROUTE })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.click(button(label('create')))
  const modal = await dialog(label('createTitle'))
  await user.type(modal.getByRole('textbox', { name: form('code') }), '2.01')
  await user.type(modal.getByRole('textbox', { name: form('name') }), 'Médicos')
  await user.type(modal.getByRole('textbox', { name: form('approved') }), '1.234.567,89')
  await user.selectOptions(modal.getByLabelText('Área'), 'a-2')
  await user.selectOptions(modal.getByLabelText('Fuente'), 's-1')
  expect(modal.queryByLabelText('Rubro')).not.toBeInTheDocument()
  // Nothing is being corrected yet.
  expect(modal.queryByLabelText(t('budget.reason.label'))).not.toBeInTheDocument()
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({
    budget_id: 'b-26',
    kind: 'expense',
    code: '2.01',
    name: 'Médicos',
    approved: '1234567.89',
    category_ids: ['a-2', 's-1'],
  })
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('adds a resource, which has no area', async () => {
  mockLines()
  const requests = mockApi('post', `${BASE}/lines`, makeLine() as never, 201)
  renderBudget(<LinesPage />, { route: ROUTE })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.click(button(label('create')))
  const modal = await dialog(label('createTitle'))
  await user.selectOptions(modal.getByLabelText('Área'), 'a-1')
  await user.selectOptions(modal.getByLabelText(form('kind')), 'resource')
  expect(modal.queryByLabelText('Área')).not.toBeInTheDocument()
  await user.type(modal.getByRole('textbox', { name: form('code') }), '11')
  await user.type(modal.getByRole('textbox', { name: form('name') }), 'Tasas')
  await user.type(modal.getByRole('textbox', { name: form('estimated') }), '5')
  await user.selectOptions(modal.getByLabelText('Rubro'), 'r-1')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toMatchObject({ kind: 'resource', category_ids: ['r-1'] })
})

it('says why a line was not added, and closes on cancel', async () => {
  mockLines()
  mockApiError('post', `${BASE}/lines`, 409, 'conflict')
  mockApiError('get', `${BASE}/categories`, 403, 'forbidden')
  renderBudget(<LinesPage />, { route: ROUTE })
  mockApiError('get', `${BASE}/categories`, 403, 'forbidden')
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.click(button(label('create')))
  const modal = await dialog(label('createTitle'))
  await user.type(modal.getByRole('textbox', { name: form('code') }), '1.01')
  await user.type(modal.getByRole('textbox', { name: form('name') }), 'x')
  await user.type(modal.getByRole('textbox', { name: form('approved') }), '1')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  expect(await modal.findByText(t('errors.conflict'))).toBeInTheDocument()
  expect(modal.getByText(t('errors.forbidden'))).toBeInTheDocument()
  await user.click(modal.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('corrects the amounts of a line from the list', async () => {
  mockLines()
  mockApi('get', `${BASE}/lines/l-1`, makeDetail() as never)
  const requests = mockApi('put', `${BASE}/lines/l-1/amounts`, makeDetail() as never)
  renderBudget(<LinesPage />, { route: ROUTE })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })
  const named = t('budget.amounts.editNamed', { name: 'Pavimento' })

  await user.click(button(named))
  let modal = await dialog(t('budget.amounts.title'))
  const approved = await modal.findByRole('textbox', { name: form('approved') })
  await user.clear(approved)
  await user.type(approved, '1500,5')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(requests.map(({ body }) => body)).toEqual([{ approved: '1500.50', reason: '' }])
  // Nothing typed is left for the next time.
  await user.click(button(named))
  modal = await dialog(t('budget.amounts.title'))
  expect(await modal.findByRole('textbox', { name: form('approved') })).toHaveValue('1.000,00')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('starts the budget of another year and shows it', async () => {
  const lines = mockLines()
  const created = { ...BUDGET, id: 'b-27', year: 2027 }
  const requests = mockApi('post', `${BASE}/budgets`, created as never, 201)
  renderBudget(<LinesPage />, { route: ROUTE })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.click(button(label('newBudget')))
  const modal = await dialog(label('newBudget'))
  const year = modal.getByRole('spinbutton', { name: budgetForm('year') })
  expect(year).toHaveValue(2026)
  await user.clear(year)
  await user.type(year, '2027')
  const currency = modal.getByRole('textbox', { name: budgetForm('currency') })
  await user.clear(currency)
  await user.type(currency, 'usd')
  await user.type(modal.getByRole('textbox', { name: budgetForm('ordinance') }), 'Ordenanza 1')
  mockApi('get', `${BASE}/budgets`, [created, BUDGET, LAST_YEAR] as never)
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(lines.at(-1)!.url.pathname).toMatch(/b-27/))
  expect(requests[0].body).toEqual({ year: 2027, currency: 'USD', ordinance: 'Ordenanza 1' })
})

it('edits a budget, whose year stays', async () => {
  mockLines()
  const requests = mockApi('patch', `${BASE}/budgets/b-26`, BUDGET as never)
  renderBudget(<LinesPage />, { route: ROUTE })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.click(button(label('editBudget')))
  const modal = await dialog(label('editBudget'))
  expect(modal.queryByRole('spinbutton', { name: budgetForm('year') })).not.toBeInTheDocument()
  await user.clear(modal.getByRole('textbox', { name: budgetForm('ordinance') }))
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({ currency: 'ARS', ordinance: '' })
})

it('says why a budget was not created, and closes on cancel and with Escape', async () => {
  mockLines()
  mockApiError('post', `${BASE}/budgets`, 409, 'conflict')
  renderBudget(<LinesPage />, { route: ROUTE })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.click(button(label('newBudget')))
  let modal = await dialog(label('newBudget'))
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  expect(await modal.findByText(t('errors.conflict'))).toBeInTheDocument()
  await user.click(modal.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

  for (const [open, title] of [
    ['newBudget', 'newBudget'],
    ['create', 'createTitle'],
  ]) {
    await user.click(button(label(open)))
    modal = await dialog(label(title))
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  }
})

it('deletes a whole year only after asking, and only for administrators', async () => {
  mockLines()
  const requests = mockApi('delete', `${BASE}/budgets/b-26`, null, 204)
  renderBudget(<LinesPage />, { route: `${ROUTE}?year=2026`, level: 'admin' })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.click(button(label('deleteBudget')))
  expect(await answerConfirm(user, false)).toContain(label('deleteBudgetConfirm', { year: 2026 }))
  expect(requests).toHaveLength(0)
  mockApi('get', `${BASE}/budgets`, [LAST_YEAR] as never)
  await user.click(button(label('deleteBudget')))
  await answerConfirm(user, true)

  await waitFor(() => expect(screen.getByLabelText(t('budget.summary.budget'))).toHaveValue('2025'))
  expect(requests).toHaveLength(1)
})

it('says why a budget was not deleted', async () => {
  mockLines()
  mockApiError('delete', `${BASE}/budgets/b-26`, 403, 'forbidden')
  renderBudget(<LinesPage />, { route: ROUTE, level: 'admin' })
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.click(button(label('deleteBudget')))
  await answerConfirm(user, true)

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

it('offers whoever only reads nothing to change', async () => {
  mockLines()
  renderBudget(<LinesPage />, { route: ROUTE, level: 'viewer' })
  await screen.findByRole('row', { name: /Pavimento/ })

  for (const key of ['create', 'editBudget', 'newBudget', 'deleteBudget']) {
    expect(screen.queryByRole('button', { name: label(key) })).not.toBeInTheDocument()
  }
  expect(screen.queryByText(t('budget.amounts.edit'))).not.toBeInTheDocument()
})

it('lets whoever loads data start the first budget', async () => {
  renderBudget(<LinesPage />, { route: ROUTE, budgets: [] })

  expect(await screen.findByText(t('budget.summary.emptyTitle'))).toBeInTheDocument()
  expect(button(label('newBudget'))).toBeEnabled()
  expect(screen.queryByRole('button', { name: label('create') })).not.toBeInTheDocument()
})

it('says why the lines or the budgets cannot be shown', async () => {
  mockApiError('get', `${BASE}/budgets/:id/lines`, 403, 'forbidden')
  const view = renderBudget(<LinesPage />, { route: ROUTE })
  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  view.unmount()

  renderBudget(<LinesPage />, { route: ROUTE })
  mockApiError('get', `${BASE}/budgets`, 404, 'not_found')

  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
})
