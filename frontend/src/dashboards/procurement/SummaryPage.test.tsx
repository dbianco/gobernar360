import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { SummaryPage } from './SummaryPage'
import { makeSummary } from './testData'
import { BASE, renderProcurement } from './testRender'
import type { Summary } from './types'

const label = (key: string, options = {}) => t(`procurement.summary.${key}`, options)
const region = async (key: string) => within(await screen.findByRole('region', { name: label(key) }))

function renderSummary(summary: Partial<Summary> = {}, level: AccessLevel = 'editor') {
  const requests = mockApi('get', `${BASE}/summary`, makeSummary(summary) as never)
  renderProcurement(<SummaryPage />, { level })
  return requests
}

it('says how much was bought, how, what and from whom', async () => {
  renderSummary()

  expect(await screen.findByText(/^\$\s1\.000\.000$/, { selector: 'p' })).toBeInTheDocument()
  expect(screen.getByText(label('awardsCount', { count: 3 }))).toBeInTheDocument()
  const methods = await region('byMethod')
  expect(
    methods.getByRole('row', { name: /^Licitación pública 1 \$\s900\.000 90 %$/ }),
  ).toBeInTheDocument()
  expect(methods.getByRole('row', { name: /^Contratación directa 2/ })).toBeInTheDocument()
  expect((await region('byCategory')).getByRole('row', { name: /^Obras 3/ })).toBeInTheDocument()
  const suppliers = await region('bySupplier')
  expect(suppliers.getByRole('link', { name: 'Constructora Tres Ríos SRL' })).toHaveAttribute(
    'href',
    '/d/economic/actors/p-1',
  )
  expect(suppliers.getByText('CUIT 30-70000001-6')).toBeInTheDocument()
  expect(suppliers.getByText(t('procurement.party.restricted'))).toBeInTheDocument()
})

it('shows the calls that are open and leads to the purchases of each state', async () => {
  renderSummary()

  const closing = await region('closing')
  expect(closing.getByRole('link', { name: 'Luminarias' })).toHaveAttribute(
    'href',
    '/d/procurement/tenders/t-2',
  )
  expect(closing.getByText('25/11/2026, 10:00')).toBeInTheDocument()
  expect(closing.getByText('11/12/2026')).toBeInTheDocument()
  const statuses = await region('statuses')
  expect(
    statuses.getAllByRole('link').map((link) => [link.textContent, link.getAttribute('href')]),
  ).toEqual([
    ['En curso', '/d/procurement/tenders?year=2026&status=active'],
    ['Adjudicada', '/d/procurement/tenders?year=2026&status=complete'],
  ])
})

it('goes to another year and another currency, and downloads the year in OCDS', async () => {
  const requests = renderSummary({ currencies: ['ARS', 'USD'] })
  const user = userEvent.setup()
  const download = await screen.findByRole('link', {
    name: label('downloadReleases', { year: 2026 }),
  })
  expect(download).toHaveAttribute('href', `/api${BASE}/export/releases.json?year=2026`)

  await user.selectOptions(screen.getByLabelText(label('currency')), 'USD')
  await waitFor(() =>
    expect(Object.fromEntries(requests.at(-1)!.url.searchParams)).toEqual({
      year: '2026',
      currency: 'USD',
    }),
  )
  await user.selectOptions(screen.getByLabelText(t('app.year')), '2025')

  // Another year begins in its own currency.
  await waitFor(() =>
    expect(Object.fromEntries(requests.at(-1)!.url.searchParams)).toEqual({ year: '2025' }),
  )
})

const NOTHING: Partial<Summary> = {
  statuses: {},
  closing: [],
  awarded: '0.00',
  awards: 0,
  by_method: [],
  by_category: [],
  by_supplier: [],
  currencies: [],
}

it('says when a year has nothing, without hiding the others', async () => {
  renderSummary(NOTHING)

  expect(await screen.findByText(label('noneClosing'))).toBeInTheDocument()
  expect(screen.getAllByText(t('app.chart.noData'))).toHaveLength(4)
  expect(screen.getByLabelText(t('app.year'))).toBeInTheDocument()
  expect(screen.queryByLabelText(label('currency'))).not.toBeInTheDocument()
  expect(
    screen.queryByRole('link', { name: label('downloadReleases', { year: 2026 }) }),
  ).not.toBeInTheDocument()
})

it.each([
  ['editor', 'goToTenders'],
  ['viewer', 'emptyViewerBody'],
] as const)('tells a %s what to do while there are no purchases', async (level, key) => {
  renderSummary({ ...NOTHING, years: [2026] }, level)

  expect(await screen.findByText(label('emptyTitle'))).toBeInTheDocument()
  expect(screen.getByText(label(key))).toBeInTheDocument()
  expect(screen.queryByText(label('noneClosing'))).not.toBeInTheDocument()
})

it('says why the summary cannot be shown', async () => {
  mockApiError('get', `${BASE}/summary`, 403, 'forbidden')
  renderProcurement(<SummaryPage />)

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})
