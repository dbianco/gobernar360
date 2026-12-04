import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError, server } from '../../test/server'
import { OrdinancesPanel } from './OrdinancesPanel'
import { ORDINANCES } from './testData'
import type { Ordinance, OrdinanceKind } from './types'

const label = (key: string, options = {}) => t(`transparency.ordinances.${key}`, options)
const BASE = '/transparency/ordinances'
const PDF = new File(['%PDF-1.4'], 'ordenanza.pdf', { type: 'application/pdf' })
const BUDGET = 'Ordenanza presupuestaria'
const TARIFF = 'Ordenanza tarifaria'

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-11-15T15:00:00Z') })
})
afterEach(() => {
  vi.useRealTimers()
})

function renderPanel(ordinances: Ordinance[] = ORDINANCES) {
  const loads = mockApi('get', BASE, ordinances)
  renderApp(<OrdinancesPanel />, { me: makeMe({ managesOpenData: true }) })
  return { loads, user: userEvent.setup() }
}

const section = async (kind: OrdinanceKind) =>
  within(await screen.findByRole('region', { name: label(`many.${kind}`) }))
const inDialog = async () => within(await screen.findByRole('dialog'))
const save = { name: t('app.save') }

it('lists the ordinances of each kind by year, with their document or their link', async () => {
  renderPanel()

  const budget = await section('budget')
  const row = budget.getAllByRole('row')[1]
  expect(row).toHaveTextContent('20251175/202412/12/2024PDF (1,1 kB)')
  expect(budget.getByRole('link')).toHaveAttribute('href', `/api${BASE}/budget/2025/file`)
  const tariff = await section('tariff')
  expect(tariff.getByRole('link', { name: label('openLink') })).toHaveAttribute(
    'href',
    ORDINANCES[1].link,
  )
})

it('attaches the document of a year that has none', async () => {
  const { loads, user } = renderPanel()
  const sent: { url: URL; type: string | null; body: string }[] = []
  server.use(
    http.put(`*/api${BASE}/tariff/2026/file`, async ({ request }) => {
      const type = request.headers.get('content-type')
      sent.push({ url: new URL(request.url), type, body: await request.text() })
      return HttpResponse.json([])
    }),
  )
  await user.click((await section('tariff')).getByRole('button', { name: /^Agregar/ }))
  const dialog = await inDialog()

  const year = dialog.getByLabelText(label('year'))
  expect(year).toHaveValue('2026')
  const years = within(year).getAllByRole('option').map((option) => option.textContent)
  expect(years.slice(0, 3)).toEqual(['2027', '2026', '2024'])
  expect(dialog.getByRole('button', save)).toBeDisabled()
  await user.type(dialog.getByLabelText(label('number')), ' 1182/2025 ')
  await user.type(dialog.getByLabelText(label('approvedOn')), '12/12/2025')
  await user.upload(document.querySelector('input[type=file]') as HTMLInputElement, PDF)
  await user.type(dialog.getByLabelText(t('openData.upload.note')), 'Tarifas nuevas.')
  await user.click(dialog.getByRole('button', save))

  await waitFor(() => expect(loads).toHaveLength(2))
  expect(sent).toHaveLength(1)
  expect(Object.fromEntries(sent[0].url.searchParams)).toEqual({
    number: '1182/2025',
    approved_on: '2025-12-12',
    note: 'Tarifas nuevas.',
  })
  expect(sent[0].type).toBe('application/pdf')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('links to the one that is published somewhere else, of the year that is chosen', async () => {
  const { user } = renderPanel([{ ...ORDINANCES[0], year: 2026 }])
  const saves = mockApi('put', `${BASE}/budget/2024`, [])
  await user.click((await section('budget')).getByRole('button', { name: /^Agregar/ }))
  const dialog = await inDialog()

  // This year has its own.
  expect(dialog.getByLabelText(label('year'))).toHaveValue('2027')
  await user.selectOptions(dialog.getByLabelText(label('year')), '2024')
  await user.click(dialog.getByRole('radio', { name: label('useLink') }))
  await user.type(dialog.getByRole('textbox', { name: /^Dirección/ }), ' https://x.gob.ar/a.pdf ')
  await user.click(dialog.getByRole('button', save))

  await waitFor(() => expect(saves).toHaveLength(1))
  expect(saves[0].body).toEqual({
    number: '',
    approved_on: null,
    note: '',
    link: 'https://x.gob.ar/a.pdf',
  })
})

it('corrects what it says of an ordinance and leaves its document alone', async () => {
  const { user } = renderPanel()
  const saves = mockApi('put', `${BASE}/budget/2025`, [])
  const name = label('editNamed', { title: BUDGET, year: 2025 })
  await user.click((await section('budget')).getByRole('button', { name }))
  const dialog = await inDialog()

  expect(dialog.getByRole('radio', { name: label('keepDocument') })).toBeChecked()
  expect(dialog.getByRole('radio', { name: label('replaceDocument') })).toBeVisible()
  expect(dialog.queryByLabelText(label('year'))).not.toBeInTheDocument()
  await user.clear(dialog.getByLabelText(label('number')))
  await user.type(dialog.getByLabelText(label('number')), '1176/2024')
  await user.click(dialog.getByRole('button', save))

  await waitFor(() => expect(saves).toHaveLength(1))
  expect(saves[0].body).toEqual({
    number: '1176/2024',
    approved_on: '2024-12-12',
    note: '',
    link: '',
  })
})

it('says why it was not saved, and leaves the form open', async () => {
  const { user } = renderPanel()
  const details = [{ row: 0, field: 'number' }]
  mockApi(
    'put',
    `${BASE}/tariff/2025`,
    { error: { code: 'table_names_someone', details } },
    422,
  )
  const name = label('editNamed', { title: TARIFF, year: 2025 })
  await user.click((await section('tariff')).getByRole('button', { name }))
  const dialog = await inDialog()
  expect(dialog.getByRole('radio', { name: label('useLink') })).toBeChecked()
  await user.click(dialog.getByRole('button', save))

  expect(await dialog.findByText(t('transparency.fields.number'))).toBeVisible()
  await user.click(dialog.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click((await section('tariff')).getByRole('button', { name }))
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('deletes an ordinance, once confirmed', async () => {
  const { loads, user } = renderPanel()
  const deleted = mockApi('delete', `${BASE}/budget/2025`, [])
  const name = label('deleteNamed', { title: BUDGET, year: 2025 })
  const remove = (await section('budget')).getByRole('button', { name })

  await user.click(remove)
  await answerConfirm(user, false, name)
  expect(deleted).toHaveLength(0)
  await user.click(remove)
  await answerConfirm(user, true, name)

  await waitFor(() => expect(loads).toHaveLength(2))
  expect(deleted).toHaveLength(1)
})

it('says so while there are none', async () => {
  renderPanel([])
  expect(await screen.findAllByText(label('none'))).toHaveLength(2)
})

it('says why they cannot be shown', async () => {
  mockApiError('get', BASE, 403, 'forbidden')
  renderApp(<OrdinancesPanel />, { me: makeMe({ managesOpenData: true }) })

  expect(await screen.findByText(t('errors.forbidden'))).toBeVisible()
})
