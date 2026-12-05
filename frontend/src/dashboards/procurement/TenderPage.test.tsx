import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { answerConfirm } from '../../test/confirm'
import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { TenderPage } from './TenderPage'
import {
  BUILDER,
  CONCRETE,
  HIDDEN,
  makeAward,
  makeContract,
  makeEvent,
  makeOffer,
  makeTender,
} from './testData'
import { BASE, renderProcurement } from './testRender'
import type { Tender, TenderEvent } from './types'

const PATH = '/d/procurement/tenders'
const text = (key: string, options = {}) => t(`procurement.${key}`, options)
const region = async (name: string) => within(await screen.findByRole('region', { name }))
const dialog = async (name: string) => within(await screen.findByRole('dialog', { name }))
const gone = () => waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

function renderTender(
  tender: Partial<Tender> | null = {},
  options: { level?: AccessLevel; events?: TenderEvent[] } = {},
) {
  const events = options.events ?? [makeEvent()]
  mockApi('get', `${BASE}/tenders/t-1/history`, { items: events, total: events.length } as never)
  mockApi('get', `${BASE}/parties`, [BUILDER, CONCRETE] as never)
  const requests = tender ? mockApi('get', `${BASE}/tenders/t-1`, makeTender(tender) as never) : []
  renderProcurement(
    <Routes>
      <Route path={`${PATH}/:id`} element={<TenderPage />} />
      <Route path={PATH} element={<p>lista</p>} />
    </Routes>,
    { level: options.level, route: `${PATH}/t-1` },
  )
  return requests
}

/** Opens a form with a button, within a section or anywhere. */
async function open(user: ReturnType<typeof userEvent.setup>, button: string, title = button) {
  await user.click(await screen.findByRole('button', { name: button }))
  return dialog(title)
}

async function retype(user: ReturnType<typeof userEvent.setup>, field: HTMLElement, value: string) {
  await user.clear(field)
  if (value) await user.type(field, value)
}

it('shows what a purchase is, and the way to its open data', async () => {
  renderTender({
    receiving: true,
    method_details: 'Licitación provincial',
    description: 'Diez cuadras.',
    rationale: 'Calles de tierra.',
    method_rationale: 'Supera el límite.',
    internal_notes: 'Pedir garantía.',
    budget_line: {
      access: 'visible',
      kind: 'line',
      dashboard_key: 'budget',
      ref: 'l-1',
      label: '20.03 · Pavimentación (2026)',
      path: '/d/budget/lines/l-1',
      color: null,
    },
    project: {
      access: 'restricted',
      kind: 'project',
      dashboard_key: 'projects',
      ref: null,
      label: null,
      path: null,
      color: null,
    },
  })

  expect(await screen.findByRole('heading', { name: 'Pavimento' })).toBeInTheDocument()
  expect(screen.getByText('N.º 7 · Licitación 3/2026 · 2026')).toBeInTheDocument()
  expect(
    screen.getByText(text('detail.receiving', { until: '10/11/2026, 10:00' })),
  ).toBeInTheDocument()
  for (const shown of [
    'Licitación provincial',
    'Diez cuadras.',
    'Calles de tierra.',
    'Supera el límite.',
    'Pedir garantía.',
    'ocds-000000-noetinger-7',
    t('subjects.restricted.projects.project'),
  ]) {
    expect(screen.getByText(shown)).toBeInTheDocument()
  }
  expect(screen.getByRole('link', { name: '20.03 · Pavimentación (2026)' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: text('detail.downloadRelease') })).toHaveAttribute(
    'href',
    `/api${BASE}/tenders/t-1/release.json`,
  )
})

it('shows whoever only reads what is not reserved, and nothing to change', async () => {
  renderTender(
    {
      offers: null,
      internal_notes: null,
      awards: [makeAward({ supplier: HIDDEN, contracts: [makeContract()] })],
    },
    { level: 'viewer' },
  )

  const offers = await region(text('offers.title'))
  expect(offers.getByText(text('offers.reserved'))).toBeInTheDocument()
  expect(screen.getByText(text('party.restricted'))).toBeInTheDocument()
  expect(screen.getByText(text('history.hintViewer'))).toBeInTheDocument()
  // Besides the explanations of the columns, there is nothing to press.
  const buttons = (await screen.findAllByRole('button')).map((button) => button.getAttribute('aria-label'))
  expect(buttons.filter((name) => !name?.startsWith('Qué significa'))).toEqual([])
})

it('says why a purchase cannot be shown', async () => {
  mockApiError('get', `${BASE}/tenders/t-1`, 404, 'not_found')
  renderTender(null)

  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
  expect(screen.getByRole('link', { name: text('detail.back') })).toHaveAttribute('href', PATH)
})

it('shows the commitments taken about the purchase', async () => {
  mockApi('get', '/subjects/procurement/tender/t-1/commitments', [
    {
      id: 'k-1',
      ref: 't-1',
      description: 'Pedir la garantía',
      owner: 'Leo',
      due_date: '2026-12-01',
      overdue: false,
      times_postponed: 0,
      path: '/commitments/k-1',
    },
  ])
  renderTender()

  expect(await screen.findByText('Pedir la garantía')).toBeInTheDocument()
})

// Its data


it('corrects a purchase, and what it is linked to', async () => {
  mockApi('get', '/subjects/kinds', [
    { dashboard_key: 'budget', kind: 'line', funds: true, project: false },
    { dashboard_key: 'projects', kind: 'project', funds: false, project: true },
  ])
  const line = {
    access: 'visible' as const,
    kind: 'line',
    dashboard_key: 'budget',
    ref: 'l-1',
    label: '20.03 · Pavimentación (2026)',
    path: '/d/budget/lines/l-1',
    color: null,
  }
  mockApi('get', '/subjects/search', ({ url }) =>
    (url.searchParams.get('kind') === 'project'
      ? [{ ...line, kind: 'project', dashboard_key: 'projects', ref: 'p-9', label: 'Diez cuadras' }]
      : [line]) as never,
  )
  const loads = renderTender({ budget_line: line, year: 2010, offers: [makeOffer()] })
  const requests = mockApi('patch', `${BASE}/tenders/t-1`, makeTender() as never)
  const user = userEvent.setup()

  const modal = await open(user, t('app.edit'), text('form.editTitle'))
  // An old purchase keeps its year, and one with offers its currency.
  expect(modal.getByLabelText(t('app.year'))).toHaveValue('2010')
  expect(modal.getByRole('textbox', { name: text('form.currency') })).toBeDisabled()
  expect(modal.getByText(text('form.currencyLocked'))).toBeInTheDocument()
  await retype(user, modal.getByRole('textbox', { name: text('form.title') }), 'Otro')
  await retype(user, modal.getByRole('textbox', { name: text('form.value') }), '')
  await retype(user, modal.getByRole('textbox', { name: text('form.closesOn') }), '20/11/2026')
  await user.click(await modal.findByRole('combobox', { name: text('form.project') }))
  await user.click(await screen.findByRole('option', { name: 'Diez cuadras' }))
  await user.type(modal.getByRole('textbox', { name: text('reason.label') }), 'Se prorrogó')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await gone()
  expect(requests[0].body).toEqual({
    title: 'Otro',
    reference: 'Licitación 3/2026',
    description: '',
    year: 2010,
    category: 'works',
    currency: 'ARS',
    method: 'open',
    method_details: '',
    method_rationale: '',
    value: null,
    opens_on: '2026-11-01',
    closes_on: '2026-11-20',
    closes_at: '10:00',
    rationale: '',
    internal_notes: '',
    budget_line: { dashboard_key: 'budget', kind: 'line', ref: 'l-1' },
    project: { dashboard_key: 'projects', kind: 'project', ref: 'p-9' },
    reason: 'Se prorrogó',
  })
  expect(loads.length).toBeGreaterThan(1)
})

it('leaves the links of whoever may not see them as they are', async () => {
  renderTender()
  const requests = mockApi('patch', `${BASE}/tenders/t-1`, makeTender() as never)
  const user = userEvent.setup()

  const modal = await open(user, t('app.edit'), text('form.editTitle'))
  expect(modal.queryByRole('combobox', { name: text('form.project') })).not.toBeInTheDocument()
  // The hour goes with its day.
  await retype(user, modal.getByRole('textbox', { name: text('form.closesOn') }), '')
  await user.selectOptions(modal.getByLabelText(text('form.method')), 'direct')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await gone()
  expect(requests[0].body).toMatchObject({ closes_on: null, closes_at: null })
  expect(Object.keys(requests[0].body as object)).not.toContain('budget_line')
  expect(Object.keys(requests[0].body as object)).not.toContain('project')
})

it('deletes only what is still in planning, after asking', async () => {
  renderTender({ status: 'planning', moves: ['planned', 'active'] })
  mockApiError('delete', `${BASE}/tenders/t-1`, 409, 'process_state')
  const user = userEvent.setup()
  const remove = await screen.findByRole('button', { name: t('app.delete') })

  await user.click(remove)
  expect(await answerConfirm(user, false)).toContain(
    text('detail.deleteConfirm', { title: 'Pavimento' }),
  )
  await user.click(remove)
  await answerConfirm(user, true)
  expect(await screen.findByText(t('errors.process_state'))).toBeInTheDocument()
  mockApi('delete', `${BASE}/tenders/t-1`, null, 204)
  await user.click(remove)
  await answerConfirm(user, true)

  expect(await screen.findByText('lista')).toBeInTheDocument()
})

it('offers nothing for a withdrawn purchase', async () => {
  renderTender({ status: 'withdrawn', moves: [] })
  await screen.findByRole('heading', { name: 'Pavimento' })

  for (const name of [t('app.edit'), t('app.delete'), text('moves.title')]) {
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  }
})

// Its state


it('changes the state as of a day, and says why it cannot yet', async () => {
  renderTender({ awards: [makeAward()] })
  const requests = mockApi('post', `${BASE}/tenders/t-1/moves`, makeTender() as never)
  const user = userEvent.setup()

  const modal = await open(user, text('moves.title'))
  const what = modal.getByLabelText(text('moves.what'))
  expect(modal.getByText(text('moves.hints.complete'))).toBeInTheDocument()
  await user.selectOptions(what, 'cancelled')
  expect(modal.getByText(text('moves.blocked.hasAward'))).toBeInTheDocument()
  expect(modal.getByRole('button', { name: text('moves.to.cancelled') })).toBeDisabled()
  await user.selectOptions(what, 'complete')
  await retype(user, modal.getByRole('textbox', { name: text('moves.date') }), '13/11/2026')
  await user.type(modal.getByRole('textbox', { name: text('reason.label') }), 'Decreto 12')
  await user.click(modal.getByRole('button', { name: text('moves.to.complete') }))

  await gone()
  expect(requests[0].body).toEqual({
    status: 'complete',
    date: '2026-11-13',
    reason: 'Decreto 12',
  })
})

it('opens again what had ended, and a call with whatever date it began', async () => {
  renderTender({ status: 'complete', moves: ['active'], status_since: '2026-11-12' })
  const user = userEvent.setup()

  const modal = await open(user, text('moves.title'))
  expect(modal.getByRole('button', { name: text('moves.to.reopen') })).toBeEnabled()
  const date = modal.getByRole('textbox', { name: text('moves.date') })
  await retype(user, date, '11/11/2026')
  expect(date).toBeInvalid()
  await user.click(modal.getByRole('button', { name: t('app.cancel') }))
  await gone()
})

it('lets a purchase loaded today have begun long ago', async () => {
  renderTender({
    status: 'planning',
    moves: ['planned', 'active'],
    status_since: '2026-11-23',
  })
  const requests = mockApiError('post', `${BASE}/tenders/t-1/moves`, 409, 'process_state')
  const user = userEvent.setup()

  const modal = await open(user, text('moves.title'))
  await retype(user, modal.getByRole('textbox', { name: text('moves.date') }), '01/03/2026')
  await user.click(modal.getByRole('button', { name: text('moves.to.planned') }))

  expect(await modal.findByText(t('errors.process_state'))).toBeInTheDocument()
  expect(requests[0].body).toMatchObject({ date: '2026-03-01' })
})

// Its offers


it('loads, corrects and takes out offers while the purchase is under way', async () => {
  renderTender({
    offers: [
      makeOffer({ id: 'o-2', tenderer: CONCRETE, amount: '1.00', status: 'disqualified' }),
      makeOffer({ notes: 'Sin plan de trabajo.' }),
      makeOffer({ id: 'o-3', tenderer: HIDDEN, amount: null }),
    ],
  })
  const user = userEvent.setup()
  const offers = await region(text('offers.title'))
  expect(offers.getByText(text('offers.reservedHint'))).toBeInTheDocument()
  expect(offers.getByText('Sin plan de trabajo.')).toBeInTheDocument()
  expect(
    offers.getByRole('row', { name: /Constructora.*09\/11\/2026 Válida \$\s900\.000,00/ }),
  ).toBeInTheDocument()

  const created = mockApi('post', `${BASE}/tenders/t-1/offers`, makeTender() as never, 201)
  let modal = await open(user, text('offers.add'))
  await user.click(modal.getByRole('combobox', { name: new RegExp(text('offers.tenderer')) }))
  await user.click(await screen.findByRole('option', { name: /Hormigones/ }))
  await retype(user, modal.getByRole('textbox', { name: text('offers.receivedOn') }), '10/11/2026')
  await user.type(modal.getByRole('textbox', { name: text('offers.amount') }), '950000')
  await user.type(modal.getByRole('textbox', { name: text('offers.notes') }), 'Nota')
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  await gone()
  expect(created[0].body).toEqual({
    tenderer: { dashboard_key: 'economic', kind: 'actor', ref: 'p-2' },
    received_on: '2026-11-10',
    amount: '950000.00',
    status: 'valid',
    notes: 'Nota',
  })

  const changed = mockApi('patch', `${BASE}/offers/o-1`, makeTender() as never)
  modal = await open(
    user,
    text('offers.editNamed', { name: BUILDER.name }),
    text('offers.edit'),
  )
  await user.selectOptions(modal.getByLabelText(text('offers.status')), 'withdrawn')
  await retype(user, modal.getByRole('textbox', { name: text('offers.amount') }), '')
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  await gone()
  expect(changed[0].body).toEqual({
    received_on: '2026-11-09',
    amount: null,
    status: 'withdrawn',
    notes: 'Sin plan de trabajo.',
  })

  const deleted = mockApi('delete', `${BASE}/offers/o-1`, makeTender() as never)
  const remove = () =>
    screen.getByRole('button', { name: text('offers.deleteNamed', { name: BUILDER.name }) })
  await user.click(remove())
  expect(await answerConfirm(user, false)).toContain(
    text('offers.deleteConfirm', { name: BUILDER.name }),
  )
  expect(deleted).toHaveLength(0)
  await user.click(remove())
  await answerConfirm(user, true)
  await waitFor(() => expect(deleted).toHaveLength(1))
  mockApiError('delete', `${BASE}/offers/o-1`, 409, 'in_use')
  await user.click(remove())
  await answerConfirm(user, true)
  expect(await offers.findByText(t('errors.in_use'))).toBeInTheDocument()
})

it('leaves the offers as they were once the purchase ended', async () => {
  renderTender({ status: 'complete', offers: [makeOffer()], awards: [makeAward()] })

  const offers = await region(text('offers.title'))
  expect(offers.queryByText(text('offers.reservedHint'))).not.toBeInTheDocument()
  expect(offers.queryByRole('button', { name: text('offers.add') })).not.toBeInTheDocument()
  expect(
    offers.queryByRole('button', { name: text('offers.editNamed', { name: BUILDER.name }) }),
  ).not.toBeInTheDocument()
})

// Its awards


it('awards to one of the valid offers, with its price', async () => {
  renderTender({
    offers: [
      makeOffer(),
      makeOffer({ id: 'o-2', tenderer: CONCRETE, amount: null }),
      makeOffer({ id: 'o-3', status: 'disqualified', tenderer: { ...CONCRETE, name: 'Afuera' } }),
    ],
  })
  const requests = mockApi('post', `${BASE}/tenders/t-1/awards`, makeTender() as never, 201)
  const user = userEvent.setup()

  const modal = await open(user, text('awards.add'))
  const winner = modal.getByLabelText(text('awards.winner'))
  expect(within(winner).getAllByRole('option').map((option) => option.textContent)).toEqual([
    BUILDER.name,
    CONCRETE.name,
  ])
  const value = modal.getByRole('textbox', { name: text('awards.value') })
  expect(value).toHaveValue('900.000,00')
  await user.selectOptions(winner, 'o-2')
  expect(value).toHaveValue('')
  await user.type(value, '910000')
  await user.type(modal.getByRole('textbox', { name: text('awards.description') }), 'Todo')
  const date = modal.getByRole('textbox', { name: text('awards.date') })
  await retype(user, date, '09/11/2026')
  // Nobody wins before the offers are in.
  expect(date).toBeInvalid()
  await retype(user, date, '12/11/2026')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await gone()
  expect(requests[0].body).toEqual({
    supplier: { dashboard_key: 'economic', kind: 'actor', ref: 'p-2' },
    date: '2026-11-12',
    value: '910000.00',
    description: 'Todo',
    status: 'active',
    completes: true,
  })
})

it('awards to whoever it is when nobody offered, as a proposal if it is one', async () => {
  renderTender()
  const requests = mockApi('post', `${BASE}/tenders/t-1/awards`, makeTender() as never, 201)
  const user = userEvent.setup()

  const modal = await open(user, text('awards.add'))
  await user.click(modal.getByRole('combobox', { name: new RegExp(text('awards.supplier')) }))
  await user.click(await screen.findByRole('option', { name: /Tres Ríos/ }))
  await user.type(modal.getByRole('textbox', { name: text('awards.value') }), '5')
  const completes = modal.getByRole('checkbox', { name: text('awards.completes') })
  await user.click(completes)
  expect(completes).not.toBeChecked()
  await user.click(completes)
  await user.click(modal.getByRole('checkbox', { name: text('awards.proposal') }))
  // What is only proposed ends nothing.
  expect(completes).not.toBeChecked()
  expect(completes).toBeDisabled()
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await gone()
  expect(requests[0].body).toMatchObject({
    supplier: { ref: 'p-1' },
    date: '2026-11-23',
    status: 'pending',
    completes: false,
  })
})

it('awards to nobody while no offer is valid', async () => {
  renderTender({ offers: [makeOffer({ status: 'withdrawn' })] })

  const modal = await open(userEvent.setup(), text('awards.add'))

  expect(modal.getByText(text('awards.noValidOffers'))).toBeInTheDocument()
  expect(modal.getByRole('button', { name: t('app.save') })).toBeDisabled()
})

it('confirms a proposal or drops it', async () => {
  renderTender({ awards: [makeAward({ status: 'pending', description: 'Renglón 1' })] })
  const requests = mockApi('post', `${BASE}/awards/a-1/moves`, makeTender() as never)
  const user = userEvent.setup()
  expect(
    await screen.findByText(text('awards.proposedOn', { date: '12/11/2026' })),
  ).toBeInTheDocument()
  expect(screen.getByText('Renglón 1')).toBeInTheDocument()
  // There is nothing to sign yet.
  expect(screen.queryByRole('button', { name: text('contracts.add') })).not.toBeInTheDocument()

  for (const [to, day] of [
    ['active', '13/11/2026'],
    ['unsuccessful', '14/11/2026'],
  ]) {
    const modal = await open(user, text(`awards.moves.${to}`))
    expect(modal.getByText(text(`awards.moveHints.${to}`))).toBeInTheDocument()
    await retype(user, modal.getByRole('textbox', { name: text('awards.date') }), day)
    await user.type(modal.getByRole('textbox', { name: text('reason.label') }), 'x')
    await user.click(modal.getByRole('button', { name: text(`awards.moves.${to}`) }))
    await gone()
  }

  expect(requests.map(({ body }) => body)).toEqual([
    { status: 'active', date: '2026-11-13', reason: 'x' },
    { status: 'unsuccessful', date: '2026-11-14', reason: 'x' },
  ])
})

it('corrects an award, and cancels it while nothing was signed', async () => {
  renderTender({
    awards: [
      makeAward(),
      makeAward({ id: 'a-2', supplier: CONCRETE, contracts: [makeContract()] }),
      makeAward({ id: 'a-3', status: 'cancelled', ended_on: '2026-11-14' }),
    ],
  })
  const requests = mockApi('patch', `${BASE}/awards/a-1`, makeTender() as never)
  const user = userEvent.setup()
  await screen.findByText(text('awards.endedOn', { date: '14/11/2026' }))
  expect(screen.getAllByRole('button', { name: text('awards.moves.cancelled') })).toHaveLength(1)
  expect(screen.getAllByRole('button', { name: text('awards.edit') })).toHaveLength(2)

  await user.click(screen.getAllByRole('button', { name: text('awards.edit') })[0])
  const modal = await dialog(text('awards.edit'))
  expect(modal.getByText(BUILDER.name!)).toBeInTheDocument()
  await retype(user, modal.getByRole('textbox', { name: text('awards.value') }), '800000')
  await user.type(modal.getByRole('textbox', { name: text('reason.label') }), 'Error de carga')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await gone()
  expect(requests[0].body).toEqual({
    date: '2026-11-12',
    value: '800000.00',
    description: '',
    reason: 'Error de carga',
  })
})

// Its contracts


const CONTRACT = makeContract({
  description: 'Diez cuadras',
  paid: '300000.50',
  payments: [
    { id: 'y-1', date: '2026-11-17', amount: '300000.50', reference: 'OP 7' },
    { id: 'y-2', date: '2026-11-18', amount: '1.00', reference: '' },
  ],
  milestones: [
    { id: 'm-1', title: 'Suelos', due_on: '2026-11-20', met_on: null, overdue: true },
    { id: 'm-2', title: 'Hormigón', due_on: '2026-12-20', met_on: '2026-11-22', overdue: false },
  ],
})
const withContract = (contract = CONTRACT): Partial<Tender> => ({
  status: 'complete',
  moves: ['active'],
  awards: [makeAward({ contracts: [contract] })],
})

it('shows what was signed, delivered and paid', async () => {
  renderTender(withContract())

  const contract = await region('Contrato 8/2026')
  expect(
    contract.getByText('Firmado el 15/11/2026 · Del 16/11/2026 al 31/03/2027'),
  ).toBeInTheDocument()
  expect(contract.getByText(/^Pagado: \$\s300\.000,50 \(33,3 %\)$/)).toBeInTheDocument()
  expect(contract.getByRole('row', { name: /^Suelos 20\/11\/2026 Atrasada/ })).toBeInTheDocument()
  expect(
    contract.getByRole('row', { name: /^Hormigón 20\/12\/2026 22\/11\/2026/ }),
  ).toBeInTheDocument()
  expect(contract.getByRole('row', { name: /^17\/11\/2026 OP 7 \$\s300\.000,50/ })).toBeVisible()
  expect(contract.queryByText(text('contracts.overpaid'))).not.toBeInTheDocument()
  // With payments it was not loaded by mistake.
  expect(
    contract.queryByRole('button', { name: text('contracts.delete') }),
  ).not.toBeInTheDocument()
})

it('warns when more was paid than was agreed', async () => {
  renderTender(withContract(makeContract({ paid: '900000.01' })))

  expect(await screen.findByText(text('contracts.overpaid'))).toBeInTheDocument()
})

it('loads a contract, which is signed today unless it is said otherwise', async () => {
  renderTender({ status: 'complete', awards: [makeAward()] })
  const requests = mockApi('post', `${BASE}/awards/a-1/contracts`, makeTender() as never, 201)
  const user = userEvent.setup()

  const modal = await open(user, text('contracts.add'))
  expect(modal.getByRole('textbox', { name: text('contracts.value') })).toHaveValue('900.000,00')
  const signed = modal.getByRole('textbox', { name: text('contracts.signedOn') })
  expect(signed).toHaveValue('23/11/2026')
  await user.clear(signed)
  await user.type(modal.getByRole('textbox', { name: text('contracts.reference') }), 'OC 1')
  await user.type(modal.getByRole('textbox', { name: text('contracts.description') }), 'Arena')
  await user.type(modal.getByRole('textbox', { name: text('contracts.startsOn') }), '01/12/2026')
  const ends = modal.getByRole('textbox', { name: text('contracts.endsOn') })
  await user.type(ends, '30/11/2026')
  expect(ends).toBeInvalid()
  await retype(user, ends, '31/12/2026')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await gone()
  expect(requests[0].body).toEqual({
    reference: 'OC 1',
    description: 'Arena',
    value: '900000.00',
    signed_on: null,
    starts_on: '2026-12-01',
    ends_on: '2026-12-31',
  })
})

it('corrects a contract, and takes out one loaded by mistake', async () => {
  renderTender(withContract(makeContract({ signed_on: null, status: 'pending', reference: '' })))
  const requests = mockApi('patch', `${BASE}/contracts/c-1`, makeTender() as never)
  const user = userEvent.setup()
  const contract = await region(text('contracts.unnamed'))
  expect(contract.getByText(/^Sin firmar · /)).toBeInTheDocument()
  // Nothing is paid before it is signed.
  expect(contract.queryByRole('button', { name: text('payments.add') })).not.toBeInTheDocument()

  const modal = await open(user, text('contracts.edit'))
  await user.type(
    modal.getByRole('textbox', { name: text('contracts.signedOn') }),
    '20/11/2026',
  )
  await user.type(modal.getByRole('textbox', { name: text('reason.label') }), 'Se firmó')
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  await gone()
  expect(requests[0].body).toMatchObject({ signed_on: '2026-11-20', reason: 'Se firmó' })

  const deleted = mockApi('delete', `${BASE}/contracts/c-1`, makeTender() as never)
  const remove = contract.getByRole('button', { name: text('contracts.delete') })
  await user.click(remove)
  expect(await answerConfirm(user, true)).toContain(
    text('contracts.deleteConfirm', { name: text('contracts.unnamed') }),
  )
  await waitFor(() => expect(deleted).toHaveLength(1))
  mockApiError('delete', `${BASE}/contracts/c-1`, 409, 'in_use')
  await user.click(remove)
  await answerConfirm(user, true)
  expect(await contract.findByText(t('errors.in_use'))).toBeInTheDocument()
})

it.each([
  ['active', 'terminated'],
  ['terminated', 'active'],
  ['pending', 'cancelled'],
] as const)('moves a contract from %s to %s', async (status, to) => {
  const ended = status === 'terminated' ? '2026-11-20' : null
  const signed = status === 'pending' ? null : '2026-11-15'
  renderTender(withContract(makeContract({ status, ended_on: ended, signed_on: signed })))
  const requests = mockApi('post', `${BASE}/contracts/c-1/moves`, makeTender() as never)
  const user = userEvent.setup()

  const modal = await open(user, text(`contracts.moves.${to}`))
  expect(modal.getByText(text(`contracts.moveHints.${to}`))).toBeInTheDocument()
  await retype(user, modal.getByRole('textbox', { name: text('contracts.moveDate') }), '21/11/2026')
  await user.type(modal.getByRole('textbox', { name: text('reason.label') }), 'x')
  await user.click(modal.getByRole('button', { name: text(`contracts.moves.${to}`) }))

  await gone()
  expect(requests[0].body).toEqual({ status: to, date: '2026-11-21', reason: 'x' })
})

it('does nothing more with a contract that was cancelled', async () => {
  renderTender(
    withContract(
      makeContract({
        status: 'cancelled',
        signed_on: null,
        ended_on: '2026-11-20',
        starts_on: null,
        ends_on: null,
        value: '0.00',
      }),
    ),
  )

  const contract = await region('Contrato 8/2026')
  expect(contract.getByText('Sin firmar · Terminó el 20/11/2026')).toBeInTheDocument()
  expect(contract.getAllByRole('button').map((button) => button.textContent)).toEqual([
    text('contracts.delete'),
  ])
})

it('loads, corrects and takes out payments', async () => {
  renderTender(withContract())
  const user = userEvent.setup()

  const created = mockApi('post', `${BASE}/contracts/c-1/payments`, makeTender() as never, 201)
  let modal = await open(user, text('payments.add'))
  const date = modal.getByRole('textbox', { name: text('payments.date') })
  await retype(user, date, '14/11/2026')
  // Not before it was signed.
  expect(date).toBeInvalid()
  await retype(user, date, '20/11/2026')
  await user.type(modal.getByRole('textbox', { name: text('payments.amount') }), '10,5')
  await user.type(modal.getByRole('textbox', { name: text('payments.reference') }), 'OP 9')
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  await gone()
  expect(created[0].body).toEqual({ date: '2026-11-20', amount: '10.50', reference: 'OP 9' })

  const changed = mockApi('patch', `${BASE}/payments/y-1`, makeTender() as never)
  const named = { date: '17/11/2026' }
  modal = await open(user, text('payments.editNamed', named), text('payments.edit'))
  await retype(user, modal.getByRole('textbox', { name: text('payments.amount') }), '2')
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  await gone()
  expect(changed[0].body).toEqual({ date: '2026-11-17', amount: '2.00', reference: 'OP 7' })

  const deleted = mockApi('delete', `${BASE}/payments/y-1`, makeTender() as never)
  const remove = screen.getByRole('button', { name: text('payments.deleteNamed', named) })
  await user.click(remove)
  await answerConfirm(user, false)
  await user.click(remove)
  expect(await answerConfirm(user, true)).toContain(text('payments.deleteNamed', named))
  await waitFor(() => expect(deleted).toHaveLength(1))
})

it('loads, corrects and takes out deliveries', async () => {
  renderTender(withContract())
  const user = userEvent.setup()

  const created = mockApi('post', `${BASE}/contracts/c-1/milestones`, makeTender() as never, 201)
  let modal = await open(user, text('milestones.add'))
  await user.type(modal.getByRole('textbox', { name: text('milestones.name') }), 'Final')
  await user.type(modal.getByRole('textbox', { name: text('milestones.dueOn') }), '31/03/2027')
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  await gone()
  expect(created[0].body).toEqual({ title: 'Final', due_on: '2027-03-31', met_on: null })

  const changed = mockApi('patch', `${BASE}/milestones/m-1`, makeTender() as never)
  const named = { name: 'Suelos' }
  modal = await open(user, text('milestones.editNamed', named), text('milestones.edit'))
  await user.type(modal.getByRole('textbox', { name: text('milestones.metOn') }), '21/11/2026')
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  await gone()
  expect(changed[0].body).toEqual({
    title: 'Suelos',
    due_on: '2026-11-20',
    met_on: '2026-11-21',
  })

  const deleted = mockApi('delete', `${BASE}/milestones/m-1`, makeTender() as never)
  await user.click(screen.getByRole('button', { name: text('milestones.deleteNamed', named) }))
  await answerConfirm(user, true)
  await waitFor(() => expect(deleted).toHaveLength(1))
})

// Its history


const change = (field: string, before: string | null, after: string | null) => ({
  field,
  before,
  after,
})

it('tells who did what, when and why', async () => {
  renderTender(
    {},
    {
      events: [
        makeEvent({
          id: 'e-6',
          target: 'payment',
          action: 'deleted',
          label: 'OP 7',
          status: null,
          date: null,
          changes: [change('date', '2026-11-17', null), change('amount', '5.00', null)],
        }),
        makeEvent({
          id: 'e-5',
          action: 'updated',
          status: null,
          date: null,
          reason: 'Aclaración.',
          changes: [
            change('title', 'Pavimento', 'Otro'),
            change('value', null, '5.00'),
            change('closes_on', '2026-11-10', '2026-11-20'),
            change('method', 'open', 'direct'),
            change('category', 'works', 'goods'),
            change('project', null, null),
          ],
        }),
        makeEvent({
          id: 'e-4',
          target: 'offer',
          action: 'updated',
          status: null,
          date: null,
          party: BUILDER,
          changes: [change('status', 'valid', 'withdrawn')],
        }),
        makeEvent({
          id: 'e-3',
          target: 'award',
          status: 'pending',
          date: '2026-11-12',
          party: HIDDEN,
          label: 'Renglón 1',
          changes: [change('value', null, '900000.00')],
        }),
        makeEvent({ id: 'e-2', action: 'moved', status: 'active', date: '2026-11-01', author: '' }),
      ],
    },
  )

  const history = await region(text('history.title'))
  const [deleted, updated, offer, award, moved] = (await history.findAllByRole('row')).slice(1)
  expect(deleted).toHaveTextContent(/Se eliminó un pago: OP 7Fecha: 17\/11\/2026Importe: \$\s5,00$/)
  expect(updated).toHaveTextContent(/20\/11\/2026 12:30/)
  expect(updated).toHaveTextContent('Ana Pérez')
  expect(updated).toHaveTextContent(
    /Qué se compra: Pavimento → OtroImporte: sin dato → \$\s5,00Cierre: 10\/11\/2026 → 20\/11\/2026/,
  )
  expect(updated).toHaveTextContent(
    'Modalidad: Licitación pública → Contratación directaQué es: Obras → BienesCambió: Proyecto' +
      'Motivo: Aclaración.',
  )
  expect(offer).toHaveTextContent(`${BUILDER.name}Estado: Válida → Retirada`)
  expect(award).toHaveTextContent(
    `Se cargó una adjudicación: Renglón 1${text('party.restricted')}Propuesta desde el 12/11/2026`,
  )
  expect(moved).toHaveTextContent('—Cambió de estadoEn curso desde el 01/11/2026')
})

it('goes back as far as there are entries, or says why it cannot', async () => {
  renderTender()
  const requests = mockApi('get', `${BASE}/tenders/t-1/history`, {
    items: [makeEvent()],
    total: 25,
  } as never)
  const history = await region(text('history.title'))
  await userEvent.click(await history.findByRole('button', { name: t('app.pager.next') }))

  await waitFor(() => expect(requests.at(-1)!.url.searchParams.get('offset')).toBe('10'))
})

it('says why the history cannot be shown', async () => {
  mockApi('get', `${BASE}/tenders/t-1`, makeTender() as never)
  mockApiError('get', `${BASE}/tenders/t-1/history`, 403, 'forbidden')
  renderProcurement(
    <Routes>
      <Route path={`${PATH}/:id`} element={<TenderPage />} />
    </Routes>,
    { route: `${PATH}/t-1` },
  )

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})
