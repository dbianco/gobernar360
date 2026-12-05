import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { answerConfirm } from '../../test/confirm'
import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { LinePage } from './LinePage'
import { makeDetail, RESOURCE_FIGURES } from './testData'
import { BASE, renderBudget } from './testRender'
import type { LineDetail } from './types'

const PATH = '/d/budget/lines'
const label = (key: string, options = {}) => t(`budget.line.${key}`, options)
const region = async (key: string) => within(await screen.findByRole('region', { name: label(key) }))

function renderLine(line: LineDetail | null = makeDetail(), level: AccessLevel = 'editor') {
  const requests = line ? mockApi('get', `${BASE}/lines/l-1`, line as never) : []
  renderBudget(
    <Routes>
      <Route path={`${PATH}/:id`} element={<LinePage />} />
      <Route path={PATH} element={<p>lines</p>} />
    </Routes>,
    { level, route: `${PATH}/l-1` },
  )
  return requests
}

it('shows what a line is, what it has and how it is classified', async () => {
  renderLine()

  expect(await screen.findByRole('heading', { name: '1.01 · Pavimento' })).toBeInTheDocument()
  expect(screen.getByText(label('of', { year: 2026 }))).toBeInTheDocument()
  expect(screen.getByText('01 Obras')).toBeInTheDocument()
  expect(await screen.findByText('Función')).toBeInTheDocument()
  // With its cents: this is where an amount is compared with the paper.
  expect(screen.getByText(/^\$\s1\.200,00$/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: label('back') })).toHaveAttribute(
    'href',
    '/d/budget/lines?year=2026',
  )
  const months = await region('months')
  expect(months.getByRole('row', { name: /^Enero \$\s600,25 \$\s300,00/ })).toBeInTheDocument()
  expect(months.getByRole('row', { name: /^Febrero — —/ })).toBeInTheDocument()
  const changes = await region('modifications')
  expect(changes.getByRole('row', { name: /^15\/04\/2026 \$\s200,00 Decreto 31/ })).toBeVisible()
  expect(changes.getByRole('row', { name: /^02\/05\/2026 -\$\s20,50 —/ })).toBeVisible()
})

it('shows a resource with its own words', async () => {
  const line = makeDetail({
    kind: 'resource',
    categories: [],
    figures: RESOURCE_FIGURES,
    modifications: [],
  })
  renderLine(line, 'viewer')

  const months = await region('months')
  expect(months.getByText(t('budget.phases.collected'))).toBeInTheDocument()
  expect(months.queryByText(t('budget.phases.paid'))).not.toBeInTheDocument()
  expect(screen.getByText(label('estimatedYear'))).toBeInTheDocument()
  expect(screen.getByText(t('budget.summary.pending'))).toBeInTheDocument()
  expect(screen.getByText(label('noModifications'))).toBeInTheDocument()
  // A viewer changes nothing.
  expect(screen.queryByRole('button', { name: t('app.edit') })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('addModification') })).not.toBeInTheDocument()
})

it('writes what a month moved, as it was typed', async () => {
  const loads = renderLine()
  const requests = mockApi('put', `${BASE}/lines/l-1/months/1`, makeDetail() as never)
  const user = userEvent.setup()
  const months = await region('months')

  await user.click(months.getByRole('button', { name: label('editMonth', { month: 'enero' }) }))
  const committed = months.getByRole('spinbutton', {
    name: label('phaseOf', { phase: t('budget.phases.committed'), month: 'enero' }),
  })
  expect(committed).toHaveValue(600.25)
  await user.clear(committed)
  await user.type(committed, '-5.10')
  await user.clear(
    months.getByRole('spinbutton', {
      name: label('phaseOf', { phase: t('budget.phases.paid'), month: 'enero' }),
    }),
  )
  await user.click(months.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  // Emptied is not loaded, which is not zero.
  expect(requests[0].body).toEqual({ committed: '-5.10', paid: null })
  await waitFor(() => expect(months.queryByRole('spinbutton')).not.toBeInTheDocument())
  expect(loads.length).toBeGreaterThan(1)
})

it('keeps a month open when it was not saved, and leaves it on cancel', async () => {
  renderLine()
  mockApiError('put', `${BASE}/lines/l-1/months/12`, 422, 'validation_error')
  const user = userEvent.setup()
  const months = await region('months')

  await user.click(months.getByRole('button', { name: label('editMonth', { month: 'diciembre' }) }))
  await user.click(months.getByRole('button', { name: t('app.save') }))
  expect(await months.findByText(t('errors.validation_error'))).toBeInTheDocument()
  await user.click(months.getByRole('button', { name: t('app.cancel') }))

  expect(months.queryByRole('spinbutton')).not.toBeInTheDocument()
})

it('adds a modification with its date and the act that decided it', async () => {
  renderLine()
  const requests = mockApi('post', `${BASE}/lines/l-1/modifications`, makeDetail() as never, 201)
  const user = userEvent.setup()
  const changes = await region('modifications')

  await user.click(changes.getByRole('button', { name: label('addModification') }))
  const modal = within(await screen.findByRole('dialog', { name: label('addModification') }))
  await user.type(modal.getByRole('textbox', { name: label('date') }), '30/06/2026')
  await user.type(modal.getByRole('spinbutton', { name: label('amount') }), '-100.5')
  await user.type(modal.getByRole('textbox', { name: label('reference') }), 'Ordenanza 14')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({
    date: '2026-06-30',
    amount: '-100.5',
    reference: 'Ordenanza 14',
  })
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('corrects a modification, and says why it could not', async () => {
  renderLine()
  const requests = mockApiError('put', `${BASE}/modifications/m-1`, 422, 'validation_error')
  const user = userEvent.setup()
  const changes = await region('modifications')
  const edit = () =>
    changes.getByRole('button', { name: label('editModificationNamed', { date: '15/04/2026' }) })

  await user.click(edit())
  const modal = within(await screen.findByRole('dialog', { name: label('editModification') }))
  expect(modal.getByRole('spinbutton', { name: label('amount') })).toHaveValue(200)
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  expect(await modal.findByText(t('errors.validation_error'))).toBeInTheDocument()
  expect(requests[0].body).toEqual({
    date: '2026-04-15',
    amount: '200.00',
    reference: 'Decreto 31',
  })
  await user.click(modal.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(edit())
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('deletes a modification after asking', async () => {
  renderLine()
  const requests = mockApi('delete', `${BASE}/modifications/m-2`, null, 204)
  const user = userEvent.setup()
  const changes = await region('modifications')
  const named = label('deleteModificationNamed', { date: '02/05/2026' })

  await user.click(changes.getByRole('button', { name: named }))
  expect(await answerConfirm(user, false)).toContain(named)
  expect(requests).toHaveLength(0)
  await user.click(changes.getByRole('button', { name: named }))
  await answerConfirm(user, true)
  await waitFor(() => expect(requests).toHaveLength(1))

  mockApiError('delete', `${BASE}/modifications/m-2`, 403, 'forbidden')
  await user.click(changes.getByRole('button', { name: named }))
  await answerConfirm(user, true)
  expect(await changes.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

it('edits the line, which stays in its budget and of its kind', async () => {
  renderLine()
  const requests = mockApi('patch', `${BASE}/lines/l-1`, makeDetail() as never)
  const user = userEvent.setup()
  const form = (key: string) => t(`budget.lineForm.${key}`)
  await screen.findByRole('heading', { name: '1.01 · Pavimento' })
  const edit = () => screen.getAllByRole('button', { name: t('app.edit') })[0]

  await user.click(edit())
  const modal = within(await screen.findByRole('dialog', { name: form('editTitle') }))
  expect(modal.queryByLabelText(form('kind'))).not.toBeInTheDocument()
  await waitFor(() => expect(modal.getByLabelText('Área')).toHaveValue('a-1'))
  await user.selectOptions(modal.getByLabelText('Función'), '')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({
    code: '1.01',
    name: 'Pavimento',
    approved: '1000.00',
    category_ids: ['a-1'],
  })
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(edit())
  await user.click(
    within(await screen.findByRole('dialog')).getByRole('button', { name: t('app.cancel') }),
  )
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(edit())
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('deletes the line after asking, and goes back to the list', async () => {
  renderLine()
  mockApiError('delete', `${BASE}/lines/l-1`, 409, 'in_use')
  const user = userEvent.setup()
  await screen.findByRole('heading', { name: '1.01 · Pavimento' })
  const remove = () => screen.getAllByRole('button', { name: t('app.delete') })[0]

  await user.click(remove())
  expect(await answerConfirm(user, false)).toContain(label('deleteConfirm', { name: 'Pavimento' }))
  await user.click(remove())
  await answerConfirm(user, true)
  expect(await screen.findByText(t('errors.in_use'))).toBeInTheDocument()
  mockApi('delete', `${BASE}/lines/l-1`, null, 204)
  await user.click(remove())
  await answerConfirm(user, true)

  expect(await screen.findByText('lines')).toBeInTheDocument()
})

it('shows the commitments taken about the line', async () => {
  mockApi('get', '/subjects/budget/line/l-1/commitments', [
    {
      id: 'k-1',
      ref: 'l-1',
      description: 'Pedir la ampliación',
      owner: 'Leo',
      due_date: '2026-12-01',
      overdue: false,
      times_postponed: 0,
      path: '/commitments/k-1',
    },
  ])
  renderLine()

  expect(await screen.findByText('Pedir la ampliación')).toBeInTheDocument()
})

it('says why a line cannot be shown', async () => {
  mockApiError('get', `${BASE}/lines/l-1`, 404, 'not_found')
  renderLine(null)

  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
  expect(screen.getByRole('link', { name: label('back') })).toHaveAttribute('href', PATH)
})
