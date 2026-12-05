import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { expect, it } from 'vitest'

import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError, server } from '../../test/server'
import { ImportsPage } from './ImportsPage'
import { CREATED, EXECUTION, LINES, makeDraft, makeRecord, REJECTED } from './testData'
import type { ImportDraft, ImportRecord } from './types'

const API = '/imports'
const label = (key: string, options = {}) => t(`imports.${key}`, options)
const button = (name: string) => screen.getByRole('button', { name })

/** The screen of a dashboard with these files loaded before, and where each request goes. */
function renderImports(history: ImportRecord[] = []) {
  const requests = {
    kinds: mockApi('get', `${API}/dashboards/demo/kinds`, [LINES, EXECUTION] as never),
    history: mockApi('get', `${API}/dashboards/demo`, {
      items: history,
      total: history.length,
    } as never),
    rows: mockApi('get', `${API}/i-1/rows`, ({ url }) => {
      const action = url.searchParams.get('action')
      const items = [REJECTED, CREATED].filter((row) => !action || row.action === action)
      return { items, total: items.length } as never
    }),
  }
  renderApp(<ImportsPage dashboardKey="demo" refresh={['demo']} />, { me: makeMe() })
  return requests
}

/** Answer an upload with a draft; returns what was sent, which is not JSON. */
function mockUpload(draft: ImportDraft) {
  const uploads: { name: string | null; type: string | null; body: string }[] = []
  server.use(
    http.post(`*/api${API}/dashboards/demo/kinds/lines`, async ({ request }) => {
      uploads.push({
        name: new URL(request.url).searchParams.get('file_name'),
        type: request.headers.get('Content-Type'),
        body: await request.text(),
      })
      return HttpResponse.json(draft as never, { status: 201 })
    }),
  )
  return uploads
}

async function chooseFile(user: ReturnType<typeof userEvent.setup>, name = 'partidas.csv') {
  const card = await screen.findByRole('region', { name: 'Partidas' })
  const input = card.querySelector<HTMLInputElement>('input[type=file]')!
  await user.upload(input, new File(['Cta.;Detalle\n1;a\n'], name, { type: 'text/csv' }))
  return within(card)
}

async function openDraft(draft: ImportDraft = makeDraft()) {
  const requests = renderImports()
  mockUpload(draft)
  const user = userEvent.setup()
  await chooseFile(user)
  await user.click(button(label('uploadNamed', { name: 'Partidas' })))
  await screen.findByRole('heading', { name: draft.file_name })
  return { requests, user }
}

it('offers each kind of file with its template', async () => {
  renderImports()

  expect(await screen.findByText(LINES.description, { selector: '[aria-label="Partidas"] *' })).toBeVisible()
  expect(
    screen.getByRole('link', { name: label('templateOf', { name: 'Ejecución' }) }),
  ).toHaveAttribute('href', '/api/imports/dashboards/demo/kinds/execution/template.xlsx')
  expect(await screen.findByText(label('noHistory'))).toBeInTheDocument()
  expect(button(label('uploadNamed', { name: 'Partidas' }))).toBeDisabled()
})

it('sends the file as it is and shows what loading it would do', async () => {
  const { rows } = renderImports()
  const uploads = mockUpload(makeDraft())
  const user = userEvent.setup()
  await chooseFile(user)

  await user.click(button(label('uploadNamed', { name: 'Partidas' })))

  expect(await screen.findByRole('heading', { name: 'partidas.csv' })).toBeInTheDocument()
  expect(uploads).toEqual([
    {
      name: 'partidas.csv',
      type: 'application/octet-stream',
      body: 'Cta.;Detalle\n1;a\n',
    },
  ])
  const result = within(screen.getByRole('region', { name: label('result') }))
  expect(result.getByText('Se crea el presupuesto 2026.')).toBeInTheDocument()
  expect(result.getByText(/^Gastos aprobados: \$\s1\.234,50$/)).toBeInTheDocument()
  // What has to be corrected comes first, with its reasons.
  const row = await result.findByRole('row', { name: /^7 1\.02 · Luces/ })
  expect(row).toHaveTextContent('Aprobado: «x» no es un importe.Falta el dato.')
  expect(rows[0].url.searchParams.get('action')).toBe('rejected')
  expect(result.getByText(label('applyPartial', { count: 3 }))).toBeInTheDocument()
  expect(result.getByRole('link', { name: label('downloadRejected') })).toHaveAttribute(
    'href',
    '/api/imports/i-1/rejected.csv',
  )
  await user.selectOptions(result.getByLabelText(label('filter')), '')
  expect(await result.findByRole('row', { name: /^8 1\.03/ })).toBeInTheDocument()
  await user.selectOptions(result.getByLabelText(label('filter')), 'updated')
  expect(await result.findByText(label('noRows'))).toBeInTheDocument()
})

it('says why a file cannot be read, until another is chosen', async () => {
  renderImports()
  mockApiErrorOfUpload('import_file_old_excel')
  const user = userEvent.setup()
  const card = await chooseFile(user, 'viejo.xls')

  await user.click(button(label('uploadNamed', { name: 'Partidas' })))
  expect(await card.findByText(t('errors.import_file_old_excel'))).toBeInTheDocument()
  await chooseFile(user)

  expect(card.queryByText(t('errors.import_file_old_excel'))).not.toBeInTheDocument()
})

function mockApiErrorOfUpload(code: string) {
  server.use(
    http.post(`*/api${API}/dashboards/demo/kinds/lines`, () =>
      HttpResponse.json({ error: { code, message: 'x' } }, { status: 422 }),
    ),
  )
}

it('checks the file again with every choice', async () => {
  const { requests, user } = await openDraft()
  const puts = mockApi('put', `${API}/i-1`, makeDraft() as never)
  const reading = within(screen.getByRole('region', { name: label('reading') }))
  const settings = makeDraft().settings
  const last = async (count: number) => {
    await waitFor(() => expect(puts).toHaveLength(count))
    return puts.at(-1)!.body
  }

  // The sample tells which column is which.
  expect(reading.getByRole('row', { name: /^Código/ })).toHaveTextContent('1.01 · 1.02')
  await user.selectOptions(reading.getByLabelText(label('columnOf', { field: 'Nombre' })), '1')
  expect(await last(1)).toEqual({ ...settings, columns: { code: 0, name: 1 } })
  // A column is one field: it leaves the one it had.
  await user.selectOptions(reading.getByLabelText(label('columnOf', { field: 'Nombre' })), '0')
  expect(await last(2)).toEqual({ ...settings, columns: { name: 0 } })
  await user.selectOptions(reading.getByLabelText(label('columnOf', { field: 'Código' })), '')
  expect(await last(3)).toEqual({ ...settings, columns: {} })
  await user.selectOptions(reading.getByLabelText('Las filas son'), 'resource')
  expect(await last(4)).toEqual({
    ...settings,
    options: { ...settings.options, kind: 'resource' },
  })
  await user.click(reading.getByRole('switch'))
  expect(await last(5)).toEqual({ ...settings, options: { ...settings.options, create: false } })
  // What is typed is sent when the field is left, and only if it changed.
  const year = reading.getByRole('textbox', { name: 'Año' })
  await user.clear(year)
  await user.type(year, '2027')
  expect(puts).toHaveLength(5)
  await user.tab()
  expect(await last(6)).toEqual({ ...settings, options: { ...settings.options, year: 2027 } })
  // Another sheet or header finds its own columns.
  const header = reading.getByRole('textbox', { name: label('headerRow') })
  await user.clear(header)
  await user.type(header, '5')
  await user.tab()
  expect(await last(7)).toEqual({ ...settings, header_row: 5, columns: null })
  await user.click(header)
  await user.selectOptions(reading.getByLabelText(label('sheet')), '1')
  const sent = await last(puts.length)
  expect(sent).toEqual({ ...settings, sheet: 1, header_row: null, columns: null })
  // The rows shown are those of the last check.
  await waitFor(() => expect(requests.rows.length).toBeGreaterThan(1))
})

it('keeps what was on screen when a choice cannot be', async () => {
  const { user } = await openDraft(makeDraft({ sheets: [''] }))
  mockApiError('put', `${API}/i-1`, 422, 'validation_error')
  const reading = within(screen.getByRole('region', { name: label('reading') }))
  // One sheet is no choice.
  expect(reading.queryByLabelText(label('sheet'))).not.toBeInTheDocument()

  await user.selectOptions(reading.getByLabelText('Las filas son'), 'resource')

  expect(await reading.findByText(t('errors.validation_error'))).toBeInTheDocument()
  expect(reading.getByLabelText('Las filas son')).toHaveValue('expense')
})

it('recognises a file given in the wrong place, and reads it as what it is', async () => {
  const { user } = await openDraft(makeDraft({ better_kind: { kind: 'execution', name: 'Ejecución' } }))
  const title = label('otherKind', { kind: 'Ejecución' })
  const read = () => button(label('readAs', { kind: 'Ejecución' }))
  mockApiError('put', `${API}/i-1/kind`, 409, 'import_finished')

  expect(screen.getByText(title)).toBeInTheDocument()
  expect(screen.getByText(label('otherKindHint', { kind: 'Partidas' }))).toBeInTheDocument()
  await user.click(read())
  expect(await screen.findByText(t('errors.import_finished'))).toBeInTheDocument()
  expect(screen.getByText(title)).toBeInTheDocument()
  const changes = mockApi(
    'put',
    `${API}/i-1/kind`,
    makeDraft({ kind: 'execution', kind_name: 'Ejecución' }) as never,
  )
  await user.click(read())

  expect(await screen.findByText('Ejecución')).toBeInTheDocument()
  expect(changes[0].body).toEqual({ kind: 'execution' })
  expect(screen.queryByText(title)).not.toBeInTheDocument()
})

it('says which columns are missing, and then loads nothing', async () => {
  await openDraft(makeDraft({ missing: ['Código', 'Aprobado'], preview: null }))

  expect(screen.getByText(label('missing', { fields: 'Código, Aprobado' }))).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: label('result') })).not.toBeInTheDocument()
})

it('loads the accepted rows and says so', async () => {
  const { requests, user } = await openDraft()
  const applied = mockApi('post', `${API}/i-1/apply`, makeRecord() as never)

  await user.click(button(label('apply', { count: 7 })))

  expect(await screen.findByText(label('applied', { file: 'partidas.csv' }))).toBeInTheDocument()
  expect(applied).toHaveLength(1)
  expect(requests.kinds.length).toBeGreaterThan(1)
  expect(await screen.findByRole('region', { name: 'Partidas' })).toBeInTheDocument()
  await user.click(within(screen.getByRole('alert')).getByRole('button'))
  expect(screen.queryByText(label('applied', { file: 'partidas.csv' }))).not.toBeInTheDocument()
})

it('shows the file again when the data changed since it was checked', async () => {
  const { user } = await openDraft()
  mockApiError('post', `${API}/i-1/apply`, 409, 'import_outdated')
  const counts = { created: 1, updated: 0, skipped: 7, rejected: 0 }
  const checks = mockApi(
    'put',
    `${API}/i-1`,
    makeDraft({ preview: { counts, totals: [], notes: [] } }) as never,
  )

  await user.click(button(label('apply', { count: 7 })))

  expect(await screen.findByText(t('errors.import_outdated'))).toBeInTheDocument()
  expect(checks[0].body).toEqual(makeDraft().settings)
  // Nothing is rejected any more: every row is shown.
  expect(await screen.findByRole('button', { name: label('apply', { count: 1 }) })).toBeEnabled()
  expect(screen.queryByRole('link', { name: label('downloadRejected') })).not.toBeInTheDocument()
})

it('says why a file was not loaded', async () => {
  const { user } = await openDraft()
  mockApiError('post', `${API}/i-1/apply`, 422, 'published_personal_data')

  await user.click(button(label('apply', { count: 7 })))

  expect(await screen.findByText(t('errors.published_personal_data'))).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'partidas.csv' })).toBeInTheDocument()
})

it('has nothing to load of a file that was already loaded', async () => {
  const counts = { created: 0, updated: 0, skipped: 8, rejected: 0 }
  await openDraft(makeDraft({ preview: { counts, totals: [], notes: [] } }))

  expect(screen.getByText(label('nothing'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Cargar/ })).not.toBeInTheDocument()
})

it('discards a file after asking, and looks no more for its rows', async () => {
  const { requests, user } = await openDraft()
  const discarded = mockApi('delete', `${API}/i-1`, null, 204)
  const asked = requests.rows.length

  await user.click(button(label('discard')))
  const question = label('discardConfirm', { file: 'partidas.csv' })
  expect(await answerConfirm(user, false)).toContain(question)
  expect(discarded).toHaveLength(0)
  await user.click(button(label('discard')))
  await answerConfirm(user, true)

  expect(await screen.findByRole('region', { name: 'Partidas' })).toBeInTheDocument()
  expect(discarded).toHaveLength(1)
  expect(requests.rows).toHaveLength(asked)
})

it('says why a file was not discarded', async () => {
  const { user } = await openDraft()
  mockApiError('delete', `${API}/i-1`, 409, 'import_finished')

  await user.click(button(label('discard')))
  await answerConfirm(user, true)

  expect(await screen.findByText(t('errors.import_finished'))).toBeInTheDocument()
})

it('remembers the columns under a name, and forgets them', async () => {
  const { user } = await openDraft()
  const saved = mockApi('post', `${API}/i-1/template`, { id: 't-2', name: 'x' }, 201)
  const name = screen.getByRole('textbox', { name: label('rememberName') })

  await user.click(button(label('remember')))
  await user.type(name, '  Sistema nuevo ')
  await user.click(button(label('remember')))
  expect(await screen.findByText(label('remembered'))).toBeInTheDocument()
  // Without a name nothing was sent.
  expect(saved.map(({ body }) => body)).toEqual([{ name: 'Sistema nuevo' }])
  mockApiError('post', `${API}/i-1/template`, 422, 'validation_error')
  await user.click(button(label('remember')))
  expect(await screen.findByText(t('errors.validation_error'))).toBeInTheDocument()
  expect(screen.queryByText(label('remembered'))).not.toBeInTheDocument()
})

it('forgets the columns of a kind of file', async () => {
  const { kinds } = renderImports()
  const forgotten = mockApi('delete', `${API}/templates/t-1`, null, 204)

  await userEvent.click(
    await screen.findByRole('button', { name: label('forgetNamed', { name: 'De contaduría' }) }),
  )

  await waitFor(() => expect(kinds.length).toBeGreaterThan(1))
  expect(forgotten).toHaveLength(1)
})

// What was loaded before.

const HISTORY = [
  makeRecord({ id: 'i-3', file_name: 'a medias.csv', status: 'draft', applied_at: null, preview: null, author: null }),
  makeRecord(),
  makeRecord({ id: 'i-2', file_name: 'vieja.csv', status: 'undone', undone_at: '2026-11-21T10:00:00Z' }),
]

it('shows who loaded what and when, the moment it was loaded', async () => {
  renderImports(HISTORY)

  const applied = await screen.findByRole('row', { name: /partidas\.csv/ })
  expect(applied).toHaveTextContent('Carla Carga')
  expect(applied).toHaveTextContent('20/11/2026 10:05')
  expect(applied).toHaveTextContent(label('summary', { created: 5, updated: 2, rejected: 0 }))
  expect(applied).toHaveTextContent(label('statuses.applied'))
  const draft = screen.getByRole('row', { name: /a medias/ })
  expect(draft).toHaveTextContent('20/11/2026 10:00')
  const undone = screen.getByRole('row', { name: /vieja/ })
  expect(undone).toHaveTextContent(label('statuses.undone'))
  expect(within(undone).queryByRole('button')).not.toBeInTheDocument()
})

it('undoes a file after asking, and says why it could not', async () => {
  const { history } = renderImports(HISTORY)
  mockApiError('post', `${API}/i-1/undo`, 409, 'import_changed')
  const user = userEvent.setup()
  const undo = async () => {
    await user.click(
      await screen.findByRole('button', { name: label('undoNamed', { file: 'partidas.csv' }) }),
    )
  }

  await undo()
  expect(await answerConfirm(user, false)).toContain(label('undoConfirm', { file: 'partidas.csv' }))
  await undo()
  await answerConfirm(user, true)
  const refused = await screen.findByText(t('errors.import_changed'))
  await user.click(within(refused.closest<HTMLElement>('[role=alert]')!).getByRole('button'))
  expect(screen.queryByText(t('errors.import_changed'))).not.toBeInTheDocument()
  const undone = mockApi('post', `${API}/i-1/undo`, makeRecord({ status: 'undone' }) as never)
  await undo()
  await answerConfirm(user, true)

  await waitFor(() => expect(undone).toHaveLength(1))
  await waitFor(() => expect(history.length).toBeGreaterThan(1))
})

it('goes on with a file that was left unfinished', async () => {
  renderImports(HISTORY)
  mockApiError('get', `${API}/i-3`, 409, 'import_finished')
  const user = userEvent.setup()
  const resume = await screen.findByRole('button', {
    name: label('resumeNamed', { file: 'a medias.csv' }),
  })

  await user.click(resume)
  expect(await screen.findByText(t('errors.import_finished'))).toBeInTheDocument()
  mockApi('get', `${API}/i-3`, makeDraft({ file_name: 'a medias.csv' }) as never)
  await user.click(resume)

  expect(await screen.findByRole('heading', { name: 'a medias.csv' })).toBeInTheDocument()
})

it('says why nothing can be loaded', async () => {
  renderImports()
  mockApi('get', `${API}/dashboards/demo/kinds`, [])
  mockApiError('get', `${API}/dashboards/demo`, 403, 'forbidden')

  expect(await screen.findByText(label('none'))).toBeInTheDocument()
  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

it('says why the kinds of file or the rows cannot be shown', async () => {
  renderImports(HISTORY)
  mockApiError('get', `${API}/dashboards/demo/kinds`, 403, 'forbidden')
  mockApiError('get', `${API}/i-1/rows`, 404, 'not_found')
  mockApi('get', `${API}/i-3`, makeDraft() as never)

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  await userEvent.click(
    await screen.findByRole('button', { name: label('resumeNamed', { file: 'a medias.csv' }) }),
  )

  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
})
