import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { AmountsModal } from './AmountsModal'
import { makeDetail, RESOURCE_FIGURES } from './testData'
import { BASE, renderBudget } from './testRender'
import type { LineDetail, Phase } from './types'

const label = (key: string, options = {}) => t(`budget.amounts.${key}`, options)
const cell = (phase: Phase, month: string) =>
  screen.getByRole('textbox', {
    name: t('budget.line.phaseOf', { phase: t(`budget.phases.${phase}`), month }),
  })
const approved = (key = 'approved') =>
  screen.findByRole('textbox', { name: t(`budget.lineForm.${key}`) })
const save = () => screen.getByRole('button', { name: t('app.save') })
const result = () => screen.getByRole('region', { name: label('result') })

function renderModal(line: LineDetail = makeDetail()) {
  mockApi('get', `${BASE}/lines/l-1`, line as never)
  const onClose = vi.fn()
  renderBudget(<AmountsModal lineId="l-1" onClose={onClose} />)
  return onClose
}

async function retype(user: ReturnType<typeof userEvent.setup>, field: HTMLElement, text: string) {
  await user.clear(field)
  if (text) await user.type(field, text)
}

it('shows the amounts of a line and what comes out of them', async () => {
  renderModal()

  expect(await approved()).toHaveValue('1.000,00')
  expect(screen.getByText('1.01 · Pavimento (presupuesto 2026)')).toBeInTheDocument()
  expect(cell('committed', 'enero')).toHaveValue('600,25')
  expect(cell('paid', 'enero')).toHaveValue('300,00')
  expect(cell('committed', 'febrero')).toHaveValue('')
  // Today is in November.
  expect(cell('paid', 'noviembre')).toBeEnabled()
  expect(cell('paid', 'diciembre')).toBeDisabled()
  expect(cell('paid', 'diciembre')).toHaveAttribute('placeholder', label('future'))
  expect(screen.getByText(/^Además tiene \$\s200,00 en modificaciones/)).toBeInTheDocument()
  expect(result()).toHaveTextContent('25 %')
})

it('says nothing was different before while nothing is corrected', async () => {
  const line = makeDetail()
  // 23.2453 %, which the API gives as 0.2325 and everything else shows as 23,3.
  line.months[0] = { ...line.months[0], committed: '42887500.00', paid: '34310000.00' }
  line.figures = {
    approved: '184500000.00',
    modifications: '0.00',
    current: '184500000.00',
    executed: '42887500.00',
    paid: '34310000.00',
    available: '141612500.00',
    executed_ratio: 0.2325,
    paid_ratio: 0.186,
  }
  renderModal(line)
  await approved()

  expect(result()).toHaveTextContent('23,3 %')
  expect(result()).not.toHaveTextContent('antes')
})

it('works the percentages out again while an amount is corrected', async () => {
  renderModal()
  const user = userEvent.setup()
  await approved()

  await retype(user, cell('paid', 'enero'), '600')
  expect(result()).toHaveTextContent('50 %antes 25 %')
  await retype(user, await approved(), '800')
  expect(result()).toHaveTextContent('60 %antes 25 %')
  expect(result()).toHaveTextContent(/\$\s399,75antes \$\s600,00/)
  // Of nothing there is no percentage.
  await retype(user, await approved(), '')
  await retype(user, cell('committed', 'febrero'), '100.5')
  const total = screen.getByRole('row', { name: new RegExp(`^${label('total')}`) })
  expect(total).toHaveTextContent(/\$\s700,75\$\s600,00$/)
})

it('sends only what was corrected', async () => {
  const onClose = renderModal()
  const requests = mockApi('put', `${BASE}/lines/l-1/amounts`, makeDetail() as never)
  const user = userEvent.setup()

  await retype(user, await approved(), '1234.56')
  await retype(user, cell('committed', 'enero'), '')
  await retype(user, cell('committed', 'marzo'), '-5,1')
  await retype(user, cell('paid', 'marzo'), '0')
  // The same amount, written in another way.
  await retype(user, cell('paid', 'enero'), '300')
  await user.type(screen.getByRole('textbox', { name: t('budget.reason.label') }), 'Error de coma')
  await user.click(save())

  await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
  // Emptied is not loaded, which is not zero.
  expect(requests.map(({ body }) => body)).toEqual([
    {
      approved: '1234.56',
      months: { 1: { committed: null }, 3: { committed: '-5.10', paid: '0.00' } },
      reason: 'Error de coma',
    },
  ])
})

it('sends nothing when nothing changed', async () => {
  const onClose = renderModal()
  const requests = mockApi('put', `${BASE}/lines/l-1/amounts`, makeDetail() as never)
  await approved()

  await userEvent.click(save())

  expect(onClose).toHaveBeenCalledOnce()
  expect(requests).toHaveLength(0)
})

it('does not send what is not an amount', async () => {
  const onClose = renderModal()
  const requests = mockApi('put', `${BASE}/lines/l-1/amounts`, makeDetail() as never)
  const user = userEvent.setup()
  await approved()

  await retype(user, cell('paid', 'enero'), '3OO')
  await user.click(save())

  expect(screen.getByText(t('app.money.invalid'))).toBeInTheDocument()
  // Nor does it say what would come out of it.
  expect(result()).toHaveTextContent(/—antes 50 %.*—antes 25 %.*—antes \$\s600,00/)
  expect(onClose).not.toHaveBeenCalled()
  expect(requests).toHaveLength(0)
})

it('keeps what was typed when it was not saved', async () => {
  const onClose = renderModal()
  mockApiError('put', `${BASE}/lines/l-1/amounts`, 403, 'forbidden')
  const user = userEvent.setup()

  await retype(user, await approved(), '5')
  await user.click(save())

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  expect(await approved()).toHaveValue('5,00')
  expect(onClose).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: t('app.cancel') }))
  expect(onClose).toHaveBeenCalledOnce()
})

it('corrects what a resource was expected to bring and what it brought', async () => {
  const line = makeDetail({ kind: 'resource', figures: RESOURCE_FIGURES, modifications: [] })
  line.months[0] = { month: 1, committed: null, paid: null, estimated: '80.00', collected: '400.00' }
  renderModal(line)
  const requests = mockApi('put', `${BASE}/lines/l-1/amounts`, line as never)
  const user = userEvent.setup()

  expect(await approved('estimated')).toHaveValue('1.000,00')
  expect(screen.queryByText(/en modificaciones/)).not.toBeInTheDocument()
  expect(within(result()).queryByText(t('budget.figures.paidRatio'))).not.toBeInTheDocument()
  // What is expected of a month can be said before it comes.
  await user.type(cell('estimated', 'diciembre'), '90')
  expect(cell('collected', 'diciembre')).toBeDisabled()
  await retype(user, cell('collected', 'enero'), '500')
  expect(result()).toHaveTextContent('50 %antes 40 %')
  await user.click(save())

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({
    months: { 1: { collected: '500.00' }, 12: { estimated: '90.00' } },
    reason: '',
  })
})

it.each([
  [2025, true],
  [2027, false],
])('lets the months of %i be executed: %s', async (year, open) => {
  renderModal(makeDetail({ year }))
  await approved()

  for (const month of ['enero', 'diciembre']) {
    if (open) expect(cell('paid', month)).toBeEnabled()
    else expect(cell('paid', month)).toBeDisabled()
  }
})

it('says why a line cannot be corrected', async () => {
  mockApiError('get', `${BASE}/lines/l-1`, 404, 'not_found')
  renderBudget(<AmountsModal lineId="l-1" onClose={vi.fn()} />)

  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
})
