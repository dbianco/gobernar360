import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { type OpenData, OpenDataSection } from './OpenDataSection'
import { makeOpenData } from './testData'

const label = (key: string, options = {}) => t(`openData.${key}`, options)

function renderSection(data: OpenData = makeOpenData()) {
  const loads = mockApi('get', '/publication/open-data', data)
  renderApp(<OpenDataSection />, { me: makeMe({ isAdmin: true }) })
  return loads
}

async function findDataset(key: string) {
  await screen.findByRole('heading', { name: label('catalog') })
  return document.querySelector<HTMLElement>(`[data-dataset="${key}"]`) as HTMLElement
}

const dataset = async (key: string) => within(await findDataset(key))

it('shows what would go out of each dataset', async () => {
  renderSection()

  const schools = await dataset('establecimientos-educativos')
  expect(schools.getByRole('switch')).toBeChecked()
  expect(schools.getByText('11 filas · Eventual · Última actualización: 02/11/2026')).toBeVisible()
  expect(schools.getByText(label('columns', { names: 'nombre, domicilio' }))).toBeVisible()
  // What the people registry kept from going out.
  expect(schools.getByText(label('withheld', { count: 1 }))).toBeVisible()

  const budget = await dataset('presupuesto-por-area')
  expect(budget.getByRole('switch')).not.toBeChecked()
  expect(budget.getByText('Tablero Presupuesto · 1 fila · Trimestralmente')).toBeVisible()
})

it('says what an empty dataset is waiting for', async () => {
  const [history, , budget] = makeOpenData().datasets
  renderSection(makeOpenData({ datasets: [history, { ...budget, rows: 0 }] }))

  expect(
    (await dataset('indicadores-mensuales')).getByText(label('empty.indicadores-mensuales')),
  ).toBeVisible()
  expect((await dataset('presupuesto-por-area')).getByText(label('empty.other'))).toBeVisible()
})

it('publishes and withdraws a dataset', async () => {
  const loads = renderSection()
  const published = mockApi('put', '/publication/open-data/datasets/presupuesto-por-area', {})
  const withdrawn = mockApi(
    'put',
    '/publication/open-data/datasets/establecimientos-educativos',
    {},
  )
  const user = userEvent.setup()

  await user.click((await dataset('presupuesto-por-area')).getByRole('switch'))
  await waitFor(() => expect(published.map((call) => call.body)).toEqual([{ published: true }]))
  await waitFor(() => expect(loads).toHaveLength(2))
  await user.click((await dataset('establecimientos-educativos')).getByRole('switch'))
  await waitFor(() => expect(withdrawn.map((call) => call.body)).toEqual([{ published: false }]))
})

it('saves how the catalogue is presented', async () => {
  renderSection()
  const saves = mockApi('put', '/publication/open-data/catalog', makeOpenData())
  const user = userEvent.setup()

  const fields = {
    title: 'Datos de la ciudad',
    description: 'Todo lo que se publica.',
    publisherName: 'Secretaría de Hacienda',
    publisherEmail: 'hacienda@noetinger.gob.ar',
  }
  for (const [key, value] of Object.entries(fields)) {
    const field = await screen.findByLabelText(label(key), { exact: false })
    await user.clear(field)
    await user.type(field, value)
  }
  await user.click(screen.getByRole('combobox', { name: label('license') }))
  await user.click(
    await screen.findByRole('option', {
      name: 'Open Data Commons Public Domain Dedication and Licence 1.0',
    }),
  )
  // The text of the licence chosen, not of the one saved.
  expect(screen.getByRole('link', { name: label('readLicense') })).toHaveAttribute(
    'href',
    'https://opendatacommons.org/licenses/pddl/1-0/',
  )
  await user.click(screen.getByRole('button', { name: label('save') }))

  expect(await screen.findByText(label('saved'))).toBeInTheDocument()
  expect(saves[0].body).toEqual({
    title: 'Datos de la ciudad',
    description: 'Todo lo que se publica.',
    publisher_name: 'Secretaría de Hacienda',
    publisher_email: 'hacienda@noetinger.gob.ar',
    license: 'ODC-PDDL-1.0',
  })
})

it('says why the catalogue could not be saved, until it is dismissed', async () => {
  renderSection()
  mockApiError('put', '/publication/open-data/catalog', 422, 'catalog_personal_data')
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('save') }))

  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent(t('errors.catalog_personal_data'))
  expect(screen.queryByText(label('saved'))).not.toBeInTheDocument()
  await user.click(within(alert).getByRole('button'))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('lets nothing be chosen until the catalogue is presented', async () => {
  renderSection(makeOpenData({ ready: false }))

  expect((await dataset('presupuesto-por-area')).getByRole('switch')).toBeDisabled()
  expect(screen.getByText(label('needsCatalog'))).toBeInTheDocument()
  expect(screen.queryByText(label('needsPage'))).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('open') })).not.toBeInTheDocument()
})

it('says the page has to be on for anybody to see the catalogue', async () => {
  renderSection(makeOpenData({ page_enabled: false }))

  expect((await dataset('presupuesto-por-area')).getByRole('switch')).toBeEnabled()
  expect(screen.getByText(label('needsPage'))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('open') })).not.toBeInTheDocument()
})

it('leads to the public catalogue and to the file for portals', async () => {
  renderSection()

  expect(await screen.findByRole('link', { name: label('open') })).toHaveAttribute(
    'href',
    '/p/noetinger/datos',
  )
  expect(screen.getByRole('link', { name: label('openFile') })).toHaveAttribute(
    'href',
    '/api/public/noetinger/data.json',
  )
  expect(screen.queryByText(label('needsCatalog'))).not.toBeInTheDocument()
})

it('says why it cannot be shown when it fails', async () => {
  mockApiError('get', '/publication/open-data', 403, 'forbidden')
  renderApp(<OpenDataSection />, { me: makeMe({ isAdmin: true }) })

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('save') })).not.toBeInTheDocument()
})
