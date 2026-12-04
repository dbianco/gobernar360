import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { HttpResponse, http } from 'msw'
import { expect, it, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError, server } from '../../test/server'
import { makeDataset } from './testData'
import type { ColumnReading, DatasetDetail, Preview } from './types'
import { UploadForm } from './UploadForm'

const label = (key: string, options = {}) => t(`openData.upload.${key}`, options)
const BASE = '/publication/open-data/datasets/compras-por-area'

const column = (values: Partial<ColumnReading>): ColumnReading => ({
  name: 'area',
  type: 'string',
  description: 'Área',
  units: '',
  count: false,
  points_are_thousands: false,
  header: 'Área',
  ambiguous: false,
  personal: false,
  ...values,
})

const PREVIEW: Preview = {
  columns: [
    column({}),
    column({ name: 'compras', type: 'integer', description: 'Compras', count: true }),
    column({
      name: 'monto',
      type: 'integer',
      description: 'Monto',
      points_are_thousands: true,
      ambiguous: true,
    }),
  ],
  rows: 2,
  sample: [
    ['Obras', 12, 1250],
    [null, null, 95.5],
  ],
  withheld: [],
  withheld_total: 0,
  masked: 0,
  rows_before: null,
  columns_added: [],
  columns_removed: [],
}
const sent = (values: Partial<ColumnReading> = {}) => {
  const { header: _h, ambiguous: _a, personal: _p, ...rest } = column(values)
  return rest
}
const SENT = PREVIEW.columns.map((item) => sent(item))

function renderForm(preview: Partial<Preview> = {}, dataset: Partial<DatasetDetail> = {}) {
  const previews = mockApi('post', `${BASE}/preview`, { ...PREVIEW, ...preview })
  const onDone = vi.fn()
  const onCancel = vi.fn()
  renderApp(
    <UploadForm dataset={makeDataset(dataset)} onDone={onDone} onCancel={onCancel} />,
    { me: makeMe({ managesOpenData: true }) },
  )
  return { previews, onDone, onCancel, user: userEvent.setup() }
}

const file = (content: BlobPart, name = 'compras.csv') =>
  new File([content], name, { type: 'text/csv' })
const input = () => document.querySelector('input[type="file"]') as HTMLInputElement

async function choose(user: ReturnType<typeof userEvent.setup>, content: BlobPart = 'a;b\n1;2\n') {
  await screen.findByRole('heading', { name: label('title') })
  await user.upload(input(), file(content))
}

it('shows how the file was read and what the public would see, and publishes it', async () => {
  const { previews, onDone, user } = renderForm()
  const uploads = mockApi('post', `${BASE}/versions`, makeDataset())
  expect(await screen.findByRole('button', { name: label('publish') })).toBeDisabled()

  // As older Excel saves it.
  await choose(user, new Uint8Array([0xc1, 0x72, 0x65, 0x61, 0x0a, 0x31]))

  const table = within(await screen.findByRole('table', { name: label('sampleTable') }))
  expect(table.getAllByRole('row').map((row) => row.textContent)).toEqual([
    'areacomprasmonto',
    'Obras121.250',
    '——95,5',
  ])
  expect(previews[0].body).toEqual({ csv: 'Área\n1', columns: null })
  expect(screen.getByRole('heading', { name: label('sample', { count: 2 }) })).toBeVisible()
  expect(screen.getByText(label('signed', { name: 'Ana Gómez' }))).toBeVisible()
  await user.type(screen.getByLabelText(label('note')), ' Tercer trimestre. ')
  const day = screen.getByLabelText(label('updatedOn'))
  await user.clear(day)
  await user.type(day, '31/10/2026')
  await user.type(screen.getByLabelText(label('meaningNamed', { column: 'area' })), ' municipal')
  await user.click(screen.getByRole('button', { name: label('publish') }))

  await waitFor(() => expect(onDone).toHaveBeenCalledOnce())
  expect(uploads[0].body).toEqual({
    csv: 'Área\n1',
    columns: [sent({ description: 'Área municipal' }), SENT[1], SENT[2]],
    updated_on: '2026-10-31',
    note: 'Tercer trimestre.',
    reviewed: false,
  })
})

it('reads the file again when somebody says what a column is', async () => {
  const { previews, user } = renderForm()
  await choose(user)
  const of = (key: string, name: string) => label(key, { column: name })

  await user.click(await screen.findByLabelText(of('countNamed', 'compras')))
  await waitFor(() => expect(previews).toHaveLength(2))
  expect(previews[1].body).toMatchObject({ columns: [{}, { name: 'compras', count: false }, {}] })

  await user.click(screen.getByLabelText(of('thousandsNamed', 'monto')))
  await waitFor(() => expect(previews).toHaveLength(3))
  expect(previews[2].body).toMatchObject({
    columns: [{}, {}, { name: 'monto', type: 'number', points_are_thousands: false }],
  })
  await user.click(screen.getByLabelText(of('thousandsNamed', 'monto')))
  await waitFor(() => expect(previews).toHaveLength(4))

  await user.selectOptions(screen.getByLabelText(of('typeNamed', 'compras')), 'string')
  await waitFor(() => expect(previews).toHaveLength(5))
  expect(previews[4].body).toMatchObject({
    // A text neither counts nor has a unit.
    columns: [{}, { name: 'compras', type: 'string', count: false, units: '' }, {}],
  })

  const units = screen.getByLabelText(of('unitsNamed', 'monto'))
  await user.type(units, 'Pesos')
  await user.tab()
  await waitFor(() => expect(previews).toHaveLength(6))
  // What was written stays, whatever the answer says.
  await waitFor(() => expect(units).toHaveValue('Pesos'))
  expect(screen.getByLabelText(of('unitsNamed', 'area'))).toBeDisabled()
})

it('does not ask again when a unit was only looked at', async () => {
  const { previews, user } = renderForm()
  await choose(user)

  await user.click(await screen.findByLabelText(label('unitsNamed', { column: 'monto' })))
  await user.tab()

  expect(previews).toHaveLength(1)
})

it('tells what will be left empty and what changes', async () => {
  const { user } = renderForm({
    rows: 40,
    rows_before: 30,
    columns_removed: ['proveedor'],
    masked: 3,
    withheld: [{ line: 7, column: 'area' }],
    withheld_total: 1,
  })
  await choose(user)

  expect(
    await screen.findByRole('heading', { name: label('sampleFirst', { count: 40, shown: 2 }) }),
  ).toBeVisible()
  expect(screen.getByText(label('compared', { before: 30, after: 40 }))).toBeVisible()
  expect(screen.getByText(label('removes', { names: 'proveedor' }))).toBeVisible()
  expect(screen.getByText(label('masked', { count: 3 }))).toBeVisible()
  expect(screen.getByText(/^1 dato se publica vacío.* línea 7, area$/)).toBeVisible()
})

it('needs somebody to say that data of people may be published', async () => {
  const { user } = renderForm({
    columns: [column({ name: 'apellido', personal: true }), ...PREVIEW.columns.slice(1)],
  })
  const uploads = mockApi('post', `${BASE}/versions`, makeDataset())
  await choose(user)

  expect(await screen.findByText(label('personal', { names: 'apellido' }))).toBeVisible()
  const reviewed = screen.getByRole('checkbox', { name: label('reviewed') })
  expect(reviewed).toBeRequired()
  await user.click(reviewed)
  await user.click(screen.getByRole('button', { name: label('publish') }))

  await waitFor(() => expect(uploads[0].body).toMatchObject({ reviewed: true }))
})

it('says line by line what is wrong with a file', async () => {
  const { user } = renderForm()
  server.use(
    http.post(`*/api${BASE}/preview`, () =>
      HttpResponse.json(
        {
          error: {
            code: 'dataset_file_invalid',
            message: 'x',
            details: [
              { line: 3, code: 'not_integer', column: 'compras', value: 'doce' },
              { line: 4, code: 'extra_cells', column: '', value: '' },
            ],
          },
        },
        { status: 422 },
      ),
    ),
  )
  await choose(user)

  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent(label('hasErrors', { count: 2 }))
  expect(alert).toHaveTextContent('Línea 3: «doce», en compras, no es un número entero.')
  expect(alert).toHaveTextContent('Línea 4: tiene más celdas que la primera fila.')
  expect(screen.getByRole('button', { name: label('publish') })).toBeDisabled()
  // Another file, or none, starts again.
  await user.click(screen.getByRole('button', { name: '' }))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('keeps the columns when one cannot be read as it was said', async () => {
  const { user } = renderForm()
  await choose(user)
  const kind = await screen.findByLabelText(label('typeNamed', { column: 'area' }))
  mockApiError('post', `${BASE}/preview`, 422, 'dataset_file_invalid')

  await user.selectOptions(kind, 'date')

  await waitFor(() => expect(kind).toHaveValue('date'))
  expect(screen.getByRole('table', { name: label('sampleTable') })).toBeVisible()
})

it('says why the file could not be looked at', async () => {
  const { user } = renderForm()
  mockApiError('post', `${BASE}/preview`, 403, 'forbidden')
  await choose(user)

  expect(await screen.findByText(t('errors.forbidden'))).toBeVisible()
})

it('says so when the file cannot be opened', async () => {
  const { user } = renderForm()
  vi.spyOn(FileReader.prototype, 'readAsArrayBuffer').mockImplementation(function (
    this: FileReader,
  ) {
    this.onerror?.(new ProgressEvent('error') as ProgressEvent<FileReader>)
  })
  await choose(user)

  expect(await screen.findByText(label('unreadable'))).toBeVisible()
  vi.restoreAllMocks()
})

it('only minds the answer about the last file', async () => {
  const { user } = renderForm()
  let release = () => {}
  const waiting = new Promise<void>((resolve) => (release = resolve))
  server.use(
    http.post(`*/api${BASE}/preview`, async ({ request }) => {
      const { csv } = (await request.json()) as { csv: string }
      if (csv === 'first') await waiting
      if (csv === 'failed') {
        await waiting
        return HttpResponse.json({ error: { code: 'forbidden', message: '' } }, { status: 403 })
      }
      return HttpResponse.json({ ...PREVIEW, rows: csv === 'last' ? 7 : 99 })
    }),
  )
  await screen.findByRole('heading', { name: label('title') })
  await user.upload(input(), file('first'))
  await user.upload(input(), file('failed'))
  await user.upload(input(), file('last'))
  const heading = label('sampleFirst', { count: 7, shown: 2 })
  expect(await screen.findByRole('heading', { name: heading })).toBeVisible()

  release()
  await new Promise((resolve) => setTimeout(resolve, 50))

  expect(screen.getByRole('heading', { name: heading })).toBeVisible()
  expect(screen.queryByText(t('errors.forbidden'))).not.toBeInTheDocument()
})

it('says that a hidden dataset is kept until it is shown, and why it was not', async () => {
  const { onDone, onCancel, user } = renderForm({}, { published: false })
  mockApiError('post', `${BASE}/versions`, 409, 'dataset_unchanged')
  await choose(user)

  expect(await screen.findByText(label('signedLater', { name: 'Ana Gómez' }))).toBeVisible()
  await user.click(screen.getByRole('button', { name: label('keep') }))
  expect(await screen.findByText(t('errors.dataset_unchanged'))).toBeVisible()
  expect(onDone).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: t('app.cancel') }))

  expect(onCancel).toHaveBeenCalledOnce()
})
