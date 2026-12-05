import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../../App'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { OpenDataPage } from './OpenDataPage'
import { makeDataset, makeOpenData } from './testData'
import type { OpenData } from './types'

const label = (key: string, options = {}) => t(`openData.${key}`, options)

function renderPage(data: OpenData = makeOpenData()) {
  const loads = mockApi('get', '/publication/open-data', data)
  renderApp(<OpenDataPage />, { me: makeMe({ managesOpenData: true }) })
  return loads
}

async function dataset(title: string) {
  const heading = await screen.findByRole('heading', { name: title })
  return within(heading.closest('[data-dataset]') as HTMLElement)
}

const SCHOOLS = 'Establecimientos educativos'
const PURCHASES = 'Compras por área'

it('shows of each dataset its version, who made it and what it has', async () => {
  renderPage()

  const schools = await dataset(SCHOOLS)
  expect(schools.getByRole('switch')).toBeChecked()
  expect(schools.getByText(label('origin.platform'))).toBeVisible()
  expect(
    schools.getByText(
      'Versión 3, publicada el 03/11/2026 por Actualización automática · 11 filas · ' +
        'Última actualización: 02/11/2026',
    ),
  ).toBeVisible()
  // What the people registry kept from going out.
  expect(schools.getByText(label('withheld', { count: 1 }))).toBeVisible()
  expect(schools.getByRole('link', { name: label('manageNamed', { title: SCHOOLS }) })).toHaveAttribute(
    'href',
    '/open-data/establecimientos-educativos',
  )

  const purchases = await dataset(PURCHASES)
  expect(purchases.getByText(label('origin.file'))).toBeVisible()
  expect(purchases.getByText(/^Versión 1, publicada el 01\/11\/2026 por Carla Carga/)).toBeVisible()
  expect(purchases.getByRole('switch')).not.toBeChecked()
})

it('leads to the screen of transparencia activa', async () => {
  renderPage()

  const section = within(await screen.findByRole('region', { name: t('transparency.title') }))
  expect(section.getByRole('link')).toHaveAttribute('href', '/open-data/transparency')
})

it('says what an empty dataset is waiting for', async () => {
  const [history, , purchases] = makeOpenData().datasets
  renderPage(
    makeOpenData({
      datasets: [
        history,
        { ...purchases, rows: 0 },
        { ...purchases, key: 'x', title: 'Del tablero', own: false, dashboard: 'Obras', rows: 0 },
        { ...purchases, key: 'y', title: 'Sin versión', version: null, modified_at: null },
      ],
    }),
  )

  expect(
    (await dataset(history.title)).getByText(label('empty.indicadores-mensuales')),
  ).toBeVisible()
  expect((await dataset(PURCHASES)).getByText(label('empty.own'))).toBeVisible()
  const board = await dataset('Del tablero')
  expect(board.getByText(label('empty.other'))).toBeVisible()
  expect(board.getByText('Tablero Obras')).toBeVisible()
  expect((await dataset('Sin versión')).getByText('Todavía no se publicó · 1 fila')).toBeVisible()
})

it('shows a dataset to the public and hides it', async () => {
  const loads = renderPage()
  const shown = mockApi('put', '/publication/open-data/datasets/compras-por-area', {})
  const hidden = mockApi('put', '/publication/open-data/datasets/establecimientos-educativos', {})
  const user = userEvent.setup()

  await user.click((await dataset(PURCHASES)).getByRole('switch'))
  await waitFor(() => expect(shown.map((call) => call.body)).toEqual([{ published: true }]))
  await waitFor(() => expect(loads).toHaveLength(2))
  await user.click((await dataset(SCHOOLS)).getByRole('switch'))
  await waitFor(() => expect(hidden.map((call) => call.body)).toEqual([{ published: false }]))
})

it('saves how the catalogue is presented', async () => {
  renderPage()
  const saves = mockApi('put', '/publication/open-data/catalog', makeOpenData())
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: label('editCatalog') }))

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
  await user.click(screen.getByRole('button', { name: label('closeCatalog') }))
  expect(screen.queryByRole('button', { name: label('save') })).not.toBeInTheDocument()
})

it('says why the catalogue could not be saved, until it is dismissed', async () => {
  renderPage()
  mockApiError('put', '/publication/open-data/catalog', 422, 'catalog_personal_data')
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: label('editCatalog') }))

  await user.click(screen.getByRole('button', { name: label('save') }))

  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent(t('errors.catalog_personal_data'))
  expect(screen.queryByText(label('saved'))).not.toBeInTheDocument()
  await user.click(within(alert).getByRole('button'))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('asks to present the catalogue before anything else', async () => {
  renderPage(makeOpenData({ ready: false }))

  expect((await dataset(PURCHASES)).getByRole('switch')).toBeDisabled()
  expect(screen.getByText(label('needsCatalog'))).toBeInTheDocument()
  expect(screen.getByRole('button', { name: label('save') })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: label('new') })).toBeDisabled()
  expect(screen.queryByText(label('needsPage'))).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('open') })).not.toBeInTheDocument()
})

it('says the page has to be on for anybody to see the catalogue', async () => {
  renderPage(makeOpenData({ page_enabled: false }))

  expect((await dataset(PURCHASES)).getByRole('switch')).toBeEnabled()
  expect(screen.getByText(label('needsPage'))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('open') })).not.toBeInTheDocument()
})

it('leads to the public catalogue and to the file for portals', async () => {
  renderPage()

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
  renderApp(<OpenDataPage />, { me: makeMe({ managesOpenData: true }) })

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('new') })).not.toBeInTheDocument()
})

async function fillNew(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: label('new') }))
  const dialog = within(await screen.findByRole('dialog'))
  const type = async (key: string, value: string) =>
    user.type(dialog.getByLabelText(label(`details.${key}`), { exact: false }), value)
  await type('title', 'Compras por área')
  await type('description', 'Lo que compró cada área.')
  await type('source', 'Hacienda')
  await user.click(dialog.getByRole('combobox', { name: label('details.themes') }))
  await user.click(await screen.findByRole('option', { name: 'Economía y finanzas' }))
  await user.click(dialog.getByRole('combobox', { name: label('details.periodicity') }))
  await user.click(await screen.findByRole('option', { name: 'Trimestralmente' }))
  await user.type(
    dialog.getByRole('combobox', { name: label('details.keywords') }),
    'compras{Enter}',
  )
  return dialog
}

it('creates a dataset and goes on to its file', async () => {
  mockApi('get', '/publication/open-data', makeOpenData())
  const created = mockApi('post', '/publication/open-data/datasets', makeDataset())
  mockApi('get', '/publication/open-data/datasets/compras-por-area', makeDataset({ rows: 0 }))
  renderApp(<App />, { me: makeMe({ managesOpenData: true }), route: '/open-data' })
  const user = userEvent.setup()

  const dialog = await fillNew(user)
  await user.click(dialog.getByRole('button', { name: label('create') }))

  expect(await screen.findByRole('button', { name: label('data.uploadFirst') })).toBeVisible()
  expect(created[0].body).toEqual({
    title: 'Compras por área',
    description: 'Lo que compró cada área.',
    source: 'Hacienda',
    themes: ['ECON'],
    keywords: ['compras'],
    periodicity: 'R/P3M',
  })
})

it('says why a dataset was not created, and lets go of it', async () => {
  renderPage()
  mockApiError('post', '/publication/open-data/datasets', 422, 'catalog_personal_data')
  const user = userEvent.setup()

  const dialog = await fillNew(user)
  await user.click(dialog.getByRole('button', { name: label('create') }))
  expect(await dialog.findByText(t('errors.catalog_personal_data'))).toBeVisible()
  await user.click(dialog.getByRole('button', { name: t('app.cancel') }))

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('closes the new dataset with Escape', async () => {
  renderPage()
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: label('new') }))
  await screen.findByRole('dialog')

  await user.keyboard('{Escape}')

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})
