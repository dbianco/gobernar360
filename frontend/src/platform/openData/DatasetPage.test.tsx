import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../../App'
import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { makeDataset, makeOpenData } from './testData'
import type { DatasetDetail, OpenData } from './types'

const label = (key: string, options = {}) => t(`openData.${key}`, options)
const BASE = '/publication/open-data/datasets/compras-por-area'

function renderDataset(dataset: Partial<DatasetDetail> = {}, openData: Partial<OpenData> = {}) {
  const loads = mockApi('get', BASE, makeDataset(dataset))
  mockApi('get', '/publication/open-data', makeOpenData(openData))
  renderApp(<App />, {
    me: makeMe({ managesOpenData: true }),
    route: '/open-data/compras-por-area',
  })
  return loads
}

const section = async (key: string) =>
  within(await screen.findByRole('region', { name: label(key) }))

it('shows what the dataset is, what it has and the version the public sees', async () => {
  renderDataset()

  expect(await screen.findByRole('heading', { name: 'Compras por área', level: 2 })).toBeVisible()
  expect(screen.getByText(/^Versión 3, publicada el 20\/11\/2026 por Carla Carga/)).toBeVisible()
  expect(screen.getByRole('link', { name: label('seePublic') })).toHaveAttribute(
    'href',
    '/p/noetinger/datos#compras-por-area',
  )
  const data = await section('data.section')
  expect(data.getByText(label('data.fromFile'))).toBeVisible()
  expect(data.getByText('Qué tiene: 1 fila y 2 columnas')).toBeInTheDocument()
  expect(data.getAllByRole('listitem')[1]).toHaveTextContent(
    'compras (número entero, cantidad) Compras. Sus cantidades chicas se ocultan.',
  )
  expect(data.getByRole('link', { name: label('data.download') })).toHaveAttribute(
    'href',
    `/api${BASE}/file.csv`,
  )
})

it('leads to the screen where the data of transparencia activa is kept', async () => {
  renderDataset({ kept_in: 'transparency', own: false, external: false, origin: 'platform' })

  const data = await section('data.section')
  expect(data.getByText(label('data.keptIn.transparency'))).toBeVisible()
  expect(data.getByRole('link', { name: label('data.goToTransparency') })).toHaveAttribute(
    'href',
    '/open-data/transparency',
  )
})

it('shows the log of changes as the public reads it', async () => {
  renderDataset()

  const rows = within((await section('versions.section')).getByRole('table')).getAllByRole('row')
  const cells = rows
    .slice(1)
    .map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))

  expect(cells).toEqual([
    [
      '3',
      '20/11/2026 12:00',
      'Carla Carga',
      'Nombre más claro.Se corrigió: el nombre, la fecha de los datos.',
      '31/10/2026',
      '',
    ],
    [
      '2',
      '10/11/2026 12:00',
      'Actualización automática',
      'Datos nuevos: de 4 a 1 filas.Columnas nuevas: compras.Columnas que ya no están: monto.',
      '31/10/2026',
      label('versions.withdraw'),
    ],
    [
      '1',
      '01/11/2026 12:00',
      'Ana Gómez',
      'Primera versión, con 4 filas.',
      '01/10/2026',
      label('versions.withdrawn'),
    ],
  ])
})

it('takes out the files of an old version, once confirmed', async () => {
  const loads = renderDataset()
  const withdrawn = mockApi('delete', `${BASE}/versions/2/files`, {})
  const user = userEvent.setup()
  const name = label('versions.withdrawNamed', { number: 2 })

  await user.click(await screen.findByRole('button', { name }))
  await answerConfirm(user, false, name)
  expect(withdrawn).toHaveLength(0)
  await user.click(screen.getByRole('button', { name }))
  await answerConfirm(user, true, name)

  await waitFor(() => expect(withdrawn).toHaveLength(1))
  await waitFor(() => expect(loads).toHaveLength(2))
})

it('corrects what the dataset says of itself', async () => {
  renderDataset()
  const saves = mockApi('put', `${BASE}/details`, makeDataset())
  const user = userEvent.setup()
  const form = await section('details.section')

  const write = async (key: string, value: string) => {
    const field = form.getByLabelText(label(key), { exact: false })
    await user.clear(field)
    await user.type(field, value)
  }
  await write('details.title', 'Compras')
  await write('details.source', 'Secretaría de Hacienda')
  await write('details.updatedOn', '15/10/2026')
  await write('upload.note', ' Nombre más corto. ')
  expect(form.getByText(label('upload.signed', { name: 'Ana Gómez' }))).toBeVisible()
  await user.click(form.getByRole('button', { name: label('details.save') }))

  await waitFor(() => expect(saves).toHaveLength(1))
  expect(saves[0].body).toEqual({
    title: 'Compras',
    description: 'Lo que compró cada área.',
    source: 'Secretaría de Hacienda',
    themes: ['ECON'],
    keywords: ['compras'],
    periodicity: 'R/P3M',
    updated_on: '2026-10-15',
    note: 'Nombre más corto.',
  })
})

it('leaves the day of the data alone when nobody changed it, and says why it did not save', async () => {
  renderDataset()
  const saves = mockApiError('put', `${BASE}/details`, 409, 'dataset_unchanged')
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('details.save') }))

  const alert = await screen.findByText(t('errors.dataset_unchanged'))
  expect(alert).toBeVisible()
  expect(saves[0].body).toMatchObject({ title: 'Compras por área', updated_on: null, note: '' })
  await user.click(within(screen.getByRole('alert')).getByRole('button'))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('has nothing to upload of what comes out of the dashboards', async () => {
  renderDataset({
    own: false,
    origin: 'platform',
    external: false,
    periodicity_fixed: true,
    dashboard: 'Obras',
    version: null,
    versions: [],
    withheld: 2,
  })

  const data = await section('data.section')
  expect(data.getByText(label('data.fromDashboards'))).toBeVisible()
  expect(data.getByText(label('withheld', { count: 2 }))).toBeVisible()
  expect(data.queryByRole('button')).not.toBeInTheDocument()
  expect(data.queryByRole('link')).not.toBeInTheDocument()
  const form = await section('details.section')
  expect(form.getByRole('combobox', { name: label('details.periodicity') })).toBeDisabled()
  expect(form.queryByLabelText(label('details.updatedOn'))).not.toBeInTheDocument()
  expect(form.getByText(/La sabe la plataforma/)).toBeVisible()
  expect(form.getByText(label('upload.signedLater', { name: 'Ana Gómez' }))).toBeVisible()
  expect(screen.getByText(label('versions.none'))).toBeVisible()
  expect(screen.getByText('Tablero Obras')).toBeVisible()
  expect(screen.queryByRole('button', { name: label('delete') })).not.toBeInTheDocument()
})

it('goes back to what the platform brings, once confirmed', async () => {
  renderDataset({ own: false, replaced: true })
  const removed = mockApi('delete', `${BASE}/file`, {})
  const user = userEvent.setup()
  const name = label('data.goBack')

  await user.click(await screen.findByRole('button', { name }))
  await answerConfirm(user, false, name)
  expect(removed).toHaveLength(0)
  await user.click(screen.getByRole('button', { name }))
  await answerConfirm(user, true, name)

  await waitFor(() => expect(removed).toHaveLength(1))
})

it('says where the data of the platform comes from', async () => {
  renderDataset({
    own: false,
    origin: 'platform',
    version: { number: 1, published_at: '2026-11-20T15:00:00Z', author: null },
  })

  expect((await section('data.section')).getByText(label('data.fromPlatform'))).toBeVisible()
  expect(screen.getByText(/por Actualización automática/)).toBeVisible()
})

it('shows the dataset and hides it', async () => {
  renderDataset({ published: false })
  const shown = mockApi('put', BASE, {})
  const user = userEvent.setup()

  expect(await screen.findByText(label('hiddenHint'))).toBeVisible()
  expect(screen.queryByRole('link', { name: label('seePublic') })).not.toBeInTheDocument()
  await user.click(screen.getByRole('switch', { name: label('show') }))

  await waitFor(() => expect(shown.map((call) => call.body)).toEqual([{ published: true }]))
})

it('says that nobody sees it while the page is off', async () => {
  renderDataset({ page_enabled: false })

  expect(await screen.findByText(label('needsPage'))).toBeVisible()
  expect(screen.queryByText(label('hiddenHint'))).not.toBeInTheDocument()
})

it('deletes a dataset of the municipality, once confirmed, and goes back to the others', async () => {
  const loads = renderDataset()
  const removed = mockApi('delete', BASE, {})
  const user = userEvent.setup()
  const name = label('delete')

  await user.click(await screen.findByRole('button', { name }))
  await answerConfirm(user, false, name)
  expect(removed).toHaveLength(0)
  await user.click(screen.getByRole('button', { name }))
  await answerConfirm(user, true, name)

  expect(await screen.findByRole('heading', { name: label('section'), level: 2 })).toBeVisible()
  expect(removed).toHaveLength(1)
  // It is not asked for again once it is gone.
  expect(loads).toHaveLength(1)
})

it('says when the dataset does not exist', async () => {
  mockApiError('get', BASE, 404, 'not_found')
  mockApi('get', '/publication/open-data', makeOpenData())
  renderApp(<App />, {
    me: makeMe({ managesOpenData: true }),
    route: '/open-data/compras-por-area',
  })

  expect(await screen.findByText(t('errors.not_found'))).toBeVisible()
  expect(screen.getByRole('link', { name: label('back') })).toHaveAttribute('href', '/open-data')
})

it('stays on the dataset when it could not be deleted', async () => {
  renderDataset()
  mockApiError('delete', BASE, 403, 'forbidden')
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('delete') }))
  await answerConfirm(user, true, label('delete'))

  expect(await screen.findByText(t('errors.forbidden'))).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Compras por área', level: 2 })).toBeVisible()
})

it('opens the upload of a new version, which can be left or published', async () => {
  const loads = renderDataset()
  mockApi('post', `${BASE}/preview`, {
    columns: [
      {
        name: 'area',
        header: 'Área',
        type: 'string',
        description: 'Área',
        units: '',
        count: false,
        points_are_thousands: false,
        ambiguous: false,
        personal: false,
      },
    ],
    rows: 1,
    sample: [['Obras']],
    withheld: [],
    withheld_total: 0,
    masked: 0,
    rows_before: 1,
    columns_added: [],
    columns_removed: [],
  })
  const uploads = mockApi('post', `${BASE}/versions`, makeDataset())
  const user = userEvent.setup()
  const open = () => screen.findByRole('button', { name: label('data.upload') })

  await user.click(await open())
  // One or the other: what is kept is not downloaded while it is being replaced.
  expect(screen.queryByRole('link', { name: label('data.download') })).not.toBeInTheDocument()
  const form = within(screen.getByRole('region', { name: label('upload.title') }))
  await user.click(form.getByRole('button', { name: t('app.cancel') }))
  await user.click(await open())
  await user.upload(
    document.querySelector('input[type="file"]') as HTMLInputElement,
    new File(['Área\nObras\n'], 'compras.csv', { type: 'text/csv' }),
  )
  await screen.findByRole('table', { name: label('upload.sampleTable') })
  await user.click(screen.getByRole('button', { name: label('upload.publish') }))

  expect(await open()).toBeVisible()
  expect(uploads).toHaveLength(1)
  expect(loads).toHaveLength(2)
})

it('corrects the definition, the themes and how often it is updated', async () => {
  renderDataset()
  const saves = mockApi('put', `${BASE}/details`, makeDataset())
  const user = userEvent.setup()
  const form = await section('details.section')

  await user.type(form.getByLabelText(label('details.description'), { exact: false }), ' Más.')
  await user.click(form.getByRole('combobox', { name: label('details.periodicity') }))
  await user.click(await screen.findByRole('option', { name: 'Eventual' }))
  await user.click(form.getByRole('combobox', { name: label('details.themes') }))
  await user.click(await screen.findByRole('option', { name: 'Educación, cultura y deportes' }))
  await user.click(form.getByRole('button', { name: label('details.save') }))

  await waitFor(() => expect(saves).toHaveLength(1))
  expect(saves[0].body).toMatchObject({
    description: 'Lo que compró cada área. Más.',
    themes: ['ECON', 'EDUC'],
    periodicity: 'eventual',
  })
})
