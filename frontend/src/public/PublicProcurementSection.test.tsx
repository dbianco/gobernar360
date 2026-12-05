import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { renderApp, t } from '../test/render'
import { PublicProcurementSection } from './PublicProcurementSection'
import type { PublicTender } from './types'

const copy = (key: string, options = {}) => t(`public.contents.procurement.${key}`, options)

function makeTender(overrides: Partial<PublicTender> = {}): PublicTender {
  return {
    number: 1,
    year: 2026,
    reference: 'Licitación 3/2026',
    title: 'Pavimento',
    status: 'complete',
    method: 'open',
    method_details: '',
    category: 'works',
    currency: 'ARS',
    opens_on: '2026-09-01',
    closes_on: '2026-09-30',
    closes_at: '10:30',
    awards: [{ date: '2026-10-05', value: '900000.00', supplier: 'Constructora Tres Ríos SRL' }],
    ...overrides,
  }
}

const renderSection = (...tenders: PublicTender[]) =>
  renderApp(<PublicProcurementSection tenders={tenders} />, { me: null })
const article = (name: string) => screen.getByRole('article', { name })
const titles = () => screen.queryAllByRole('article').map((entry) => entry.getAttribute('aria-label'))

it('says what was bought, how, when, for how much and from whom', () => {
  renderSection(makeTender())

  const tender = article('Pavimento')
  expect(tender).toHaveTextContent('Licitación 3/2026 · Licitación pública · Obras')
  expect(tender).toHaveTextContent(
    'Adjudicada · Presentación de ofertas: del 01/09/2026 al 30/09/2026, 10:30',
  )
  expect(tender).toHaveTextContent(
    /Adjudicado a Constructora Tres Ríos SRL por \$\s900\.000, el 05\/10\/2026\.$/,
  )
})

it('names no person, and says so', () => {
  renderSection(
    makeTender({
      reference: '',
      method: 'direct',
      method_details: 'Compra directa por emergencia',
      opens_on: null,
      closes_on: null,
      closes_at: null,
      awards: [{ date: '2026-10-05', value: '50.00', supplier: null }],
    }),
  )

  const tender = article('Pavimento')
  expect(tender).toHaveTextContent(/^PavimentoCompra directa por emergencia · ObrasAdjudicadaAdj/)
  expect(tender).toHaveTextContent(/Adjudicado a una persona humana por \$\s50/)
  expect(tender).toHaveTextContent('El nombre no se publica.')
})

it('shows a call that is open without any award', () => {
  renderSection(makeTender({ status: 'active', opens_on: null, awards: [] }))

  expect(article('Pavimento')).toHaveTextContent(
    /En curso · Presentación de ofertas: hasta el 30\/09\/2026, 10:30$/,
  )
})

it('is searched by what was bought or from whom, and by year', async () => {
  renderSection(
    makeTender(),
    makeTender({ number: 2, title: 'Uniformes', awards: [] }),
    makeTender({ number: 3, title: 'Toner', year: 2025, awards: [] }),
  )
  const user = userEvent.setup()
  const search = screen.getByRole('searchbox', { name: t('app.search') })

  await user.type(search, 'tres rios')
  expect(titles()).toEqual(['Pavimento'])
  await user.clear(search)
  await user.type(search, 'nada')
  expect(titles()).toEqual([])
  expect(screen.getByText(t('app.noMatches'))).toBeInTheDocument()
  await user.clear(search)
  await user.selectOptions(screen.getByLabelText(t('app.year')), '2025')
  expect(titles()).toEqual(['Toner'])
})

it('shows many a page at a time, and asks no year when there is one', async () => {
  renderSection(
    ...Array.from({ length: 12 }, (_, index) =>
      makeTender({ number: index + 1, title: `Compra ${index + 1}` }),
    ),
  )

  expect(titles()).toHaveLength(10)
  expect(screen.queryByLabelText(t('app.year'))).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: t('app.pager.next') }))
  expect(titles()).toEqual(['Compra 11', 'Compra 12'])
  const section = within(screen.getByRole('region', { name: copy('title') }))
  expect(section.getByText(copy('intro'))).toBeInTheDocument()
})
