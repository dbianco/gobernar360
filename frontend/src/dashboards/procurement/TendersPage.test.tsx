import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { TendersPage } from './TendersPage'
import { BUILDER, CONCRETE, HIDDEN, makeRow, makeTender } from './testData'
import { BASE, renderProcurement } from './testRender'
import type { TenderRow } from './types'

const PATH = '/d/procurement/tenders'
const label = (key: string, options = {}) => t(`procurement.list.${key}`, options)
const form = (key: string) => t(`procurement.form.${key}`)
const dialog = async (name: string) => within(await screen.findByRole('dialog', { name }))

function renderList(
  options: { items?: TenderRow[]; total?: number; level?: AccessLevel; search?: string } = {},
) {
  const items = options.items ?? [makeRow()]
  const requests = mockApi('get', `${BASE}/tenders`, {
    items,
    total: options.total ?? items.length,
  } as never)
  mockApi('get', `${BASE}/parties`, [BUILDER, CONCRETE] as never)
  renderProcurement(
    <Routes>
      <Route path={PATH} element={<TendersPage />} />
      <Route path={`${PATH}/:id`} element={<p>ficha</p>} />
    </Routes>,
    { level: options.level, route: `${PATH}${options.search ?? ''}` },
  )
  return requests
}

it('lists the purchases with what is known of each', async () => {
  renderList({
    items: [
      makeRow({ receiving: true }),
      makeRow({
        id: 't-2',
        number: 6,
        title: 'Uniformes',
        reference: '',
        status: 'complete',
        method: 'limited',
        method_details: 'Cotejo de precios',
        closes_on: null,
        closes_at: null,
        value: null,
        awarded: '950.00',
        suppliers: [CONCRETE, HIDDEN],
      }),
    ],
  })

  const first = await screen.findByRole('row', { name: /Pavimento/ })
  expect(within(first).getByRole('link', { name: 'Pavimento' })).toHaveAttribute(
    'href',
    `${PATH}/t-1`,
  )
  expect(first).toHaveTextContent('Licitación 3/2026 · 2026')
  expect(first).toHaveTextContent(t('procurement.methods.open'))
  expect(first).toHaveTextContent(t('procurement.statuses.tender.active'))
  expect(first).toHaveTextContent(`10/11/2026, 10:00${label('receiving')}`)
  expect(first).toHaveTextContent(/\$\s1\.000\.000——$/)
  const second = screen.getByRole('row', { name: /Uniformes/ })
  // The municipality's own name for the method, when it has one.
  expect(second).toHaveTextContent('Cotejo de precios')
  expect(second).not.toHaveTextContent(t('procurement.methods.limited'))
  expect(second).toHaveTextContent(
    `Hormigones del Sudeste SA${t('procurement.party.restricted')}`,
  )
  expect(within(second).queryByRole('link', { name: /Hormigones/ })).not.toBeInTheDocument()
})

it('searches and filters on the server, and downloads the same', async () => {
  const requests = renderList()
  const user = userEvent.setup()
  await screen.findByRole('row', { name: /Pavimento/ })

  await user.type(screen.getByRole('searchbox', { name: t('app.search') }), 'pav')
  await user.selectOptions(screen.getByLabelText(label('year')), '2026')
  await user.selectOptions(screen.getByLabelText(label('status')), 'active')
  await user.selectOptions(screen.getByLabelText(label('method')), 'open')
  await user.selectOptions(screen.getByLabelText(label('category')), 'works')

  const filters = { q: 'pav', year: '2026', status: 'active', method: 'open', category: 'works' }
  await waitFor(() =>
    expect(Object.fromEntries(requests.at(-1)!.url.searchParams)).toEqual({
      ...filters,
      limit: '10',
      offset: '0',
    }),
  )
  const link = screen.getByRole('link', { name: label('download') }).getAttribute('href')!
  expect(Object.fromEntries(new URL(link, 'http://x').searchParams)).toEqual(filters)
  await user.selectOptions(screen.getByLabelText(label('status')), '')
  await waitFor(() => expect(requests.at(-1)!.url.searchParams.get('status')).toBeNull())
})

it('opens with the filters of its address, as the summary links them', async () => {
  const requests = renderList({ search: '?year=2025&status=complete' })

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].url.searchParams.get('year')).toBe('2025')
  expect(screen.getByLabelText(label('status'))).toHaveValue('complete')
})

it('tells a list without purchases from a search that finds none', async () => {
  renderList({ items: [] })

  expect(await screen.findByText(label('empty'))).toBeInTheDocument()
  await userEvent.type(screen.getByRole('searchbox', { name: t('app.search') }), 'x')

  expect(await screen.findByText(label('nothingFound'))).toBeInTheDocument()
})

it('says why the list cannot be shown', async () => {
  mockApiError('get', `${BASE}/tenders`, 403, 'forbidden')
  renderProcurement(<TendersPage />, { route: PATH })

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

it('offers whoever only reads nothing to load', async () => {
  renderList({ level: 'viewer' })
  await screen.findByRole('row', { name: /Pavimento/ })

  for (const key of ['create', 'createDirect']) {
    expect(screen.queryByRole('button', { name: label(key) })).not.toBeInTheDocument()
  }
})

it('begins a purchase and opens it', async () => {
  renderList()
  const requests = mockApi('post', `${BASE}/tenders`, makeTender() as never, 201)
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('create') }))
  const modal = await dialog(form('createTitle'))
  await user.type(modal.getByRole('textbox', { name: form('title') }), 'Luminarias')
  await user.type(modal.getByRole('textbox', { name: form('reference') }), 'Exp. 12')
  await user.selectOptions(modal.getByLabelText(t('app.year')), '2027')
  await user.selectOptions(modal.getByLabelText(form('category')), 'works')
  await user.type(modal.getByRole('textbox', { name: form('description') }), 'LED')
  await user.selectOptions(modal.getByLabelText(form('method')), 'limited')
  expect(modal.getByText(t('procurement.methodHints.limited'))).toBeInTheDocument()
  await user.type(modal.getByRole('textbox', { name: form('value') }), '1.234,5')
  await user.type(modal.getByRole('textbox', { name: form('methodDetails') }), 'Cotejo')
  await user.type(modal.getByRole('textbox', { name: form('methodRationale') }), 'Es chica')
  // Without a day there is no hour.
  expect(modal.getByLabelText(form('closesAt'))).toBeDisabled()
  await user.type(modal.getByRole('textbox', { name: form('opensOn') }), '01/12/2026')
  await user.type(modal.getByRole('textbox', { name: form('closesOn') }), '15/12/2026')
  await user.type(modal.getByLabelText(form('closesAt')), '10:30')
  await user.type(modal.getByRole('textbox', { name: form('rationale') }), 'Gastan menos')
  await user.type(modal.getByRole('textbox', { name: form('internalNotes') }), 'Ojo')
  await user.click(modal.getByRole('button', { name: form('create') }))

  expect(await screen.findByText('ficha')).toBeInTheDocument()
  expect(requests.map(({ body }) => body)).toEqual([
    {
      title: 'Luminarias',
      reference: 'Exp. 12',
      description: 'LED',
      year: 2027,
      category: 'works',
      currency: 'ARS',
      method: 'limited',
      method_details: 'Cotejo',
      method_rationale: 'Es chica',
      value: '1234.50',
      opens_on: '2026-12-01',
      closes_on: '2026-12-15',
      closes_at: '10:30',
      rationale: 'Gastan menos',
      internal_notes: 'Ojo',
    },
  ])
})

it('loads a direct purchase already made, in one go', async () => {
  renderList()
  const requests = mockApi('post', `${BASE}/direct-purchases`, makeTender() as never, 201)
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('createDirect') }))
  const modal = await dialog(form('directTitle'))
  await user.type(modal.getByRole('textbox', { name: form('title') }), 'Toner')
  const currency = modal.getByRole('textbox', { name: form('currency') })
  await user.clear(currency)
  await user.type(currency, 'usd')
  await user.click(modal.getByRole('combobox', { name: new RegExp(form('supplier')) }))
  await user.click(await screen.findByRole('option', { name: /Tres Ríos/ }))
  // It is today's unless it is said otherwise.
  const date = modal.getByRole('textbox', { name: form('date') })
  expect(date).toHaveValue('23/11/2026')
  await user.clear(date)
  await user.type(date, '20/11/2026')
  await user.type(modal.getByRole('textbox', { name: form('paidValue') }), '50')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  expect(await screen.findByText('ficha')).toBeInTheDocument()
  expect(requests[0].body).toMatchObject({
    title: 'Toner',
    currency: 'USD',
    category: 'goods',
    year: 2026,
    supplier: { dashboard_key: 'economic', kind: 'actor', ref: 'p-1' },
    date: '2026-11-20',
    value: '50.00',
  })
})

it('says why a purchase was not saved, and closes on cancel and with Escape', async () => {
  renderList()
  mockApiError('post', `${BASE}/tenders`, 422, 'published_personal_data')
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('create') }))
  let modal = await dialog(form('createTitle'))
  await user.type(modal.getByRole('textbox', { name: form('title') }), 'x')
  await user.click(modal.getByRole('button', { name: form('create') }))
  expect(await modal.findByText(t('errors.published_personal_data'))).toBeInTheDocument()
  await user.click(modal.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

  await user.click(screen.getByRole('button', { name: label('createDirect') }))
  modal = await dialog(form('directTitle'))
  expect(modal.getByText(form('directHint'))).toBeInTheDocument()
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})
