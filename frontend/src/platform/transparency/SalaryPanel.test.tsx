import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { SalaryPanel } from './SalaryPanel'
import { SCALES } from './testData'
import type { Scale } from './types'

const label = (key: string, options = {}) => t(`transparency.salary.${key}`, options)
const BASE = '/transparency/salary-scales'

// Only the clock: what waits for answers keeps its own.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-11-15T15:00:00Z') })
})
afterEach(() => {
  vi.useRealTimers()
})

function renderPanel(scales: Scale[] = SCALES) {
  const loads = mockApi('get', BASE, scales)
  renderApp(<SalaryPanel />, { me: makeMe({ managesOpenData: true }) })
  return { loads, user: userEvent.setup() }
}

const button = (key: string) => screen.findByRole('button', { name: label(key) })
const field = (key: string, row: number) => screen.getByLabelText(label(key, { row }))
const cells = () =>
  screen
    .getAllByRole('row')
    .slice(1)
    .map((row) =>
      within(row)
        .getAllByRole('cell')
        .map((cell) => (cell.textContent ?? '').replace(/\s/g, ' ')),
    )

it('shows the scale in force, and the others to whoever asks for them', async () => {
  const { user } = renderPanel([{ ...SCALES[0], month: '2026-12', in_force: false }, ...SCALES])

  expect(await screen.findByRole('heading', { name: 'Escala de sept-26' })).toBeVisible()
  expect(cells()).toEqual([
    ['Intendente', 'A', '$ 3.000.000,00'],
    ['Secretario', 'B', '$ 2.520.977,50'],
  ])
  const select = screen.getByLabelText(label('scale'))
  expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual([
    'sept-26 (todavía no rige)',
    'sept-26 (vigente)',
    'jul-25 (anterior)',
  ])
  await user.selectOptions(select, '2025-07')

  expect(screen.getByRole('heading', { name: 'Escala de jul-25' })).toBeVisible()
  expect(cells()).toEqual([['Intendente', 'A', '$ 1.500.000,00']])
})

it('starts a new scale from the last one, and raises all of it', async () => {
  const { loads, user } = renderPanel()
  const saves = mockApi('put', `${BASE}/2026-12`, [])
  await user.click(await button('new'))

  expect(screen.getByText(label('copied', { label: 'sept-26' }))).toBeVisible()
  expect(screen.getByLabelText(label('month'))).toHaveValue('11')
  await user.selectOptions(screen.getByLabelText(label('month')), '12')
  await user.click(await button('addRow'))
  await user.type(field('postOf', 3), 'Director')
  expect(await button('applyRaise')).toBeDisabled()
  await user.type(screen.getByLabelText(label('raise')), '12,5')
  await user.click(await button('applyRaise'))
  expect(field('basicSalaryOf', 2)).toHaveValue('$ 2.836.099,69')
  // Nothing to raise yet.
  expect(field('basicSalaryOf', 3)).toHaveValue('')
  await user.type(field('basicSalaryOf', 3), '1900000,5')
  await user.type(screen.getByLabelText(t('openData.upload.note')), ' Paritaria. ')
  await user.click(await button('save'))

  await waitFor(() => expect(loads).toHaveLength(2))
  expect(saves.map((request) => request.body)).toEqual([
    {
      items: [
        { post: 'Intendente', category: 'A', basic_salary: 3375000 },
        { post: 'Secretario', category: 'B', basic_salary: 2836099.69 },
        { post: 'Director', category: '', basic_salary: 1900000.5 },
      ],
      base: null,
      note: 'Paritaria.',
    },
  ])
  expect(await button('new')).toBeVisible()
})

it('does not let a new scale take the month of another', async () => {
  const { user } = renderPanel()
  await user.click(await button('new'))

  await user.selectOptions(screen.getByLabelText(label('month')), '9')
  expect(screen.getByText(label('taken'))).toBeVisible()
  expect(await button('save')).toBeDisabled()
  await user.selectOptions(screen.getByLabelText(label('year')), '2027')

  expect(screen.queryByText(label('taken'))).not.toBeInTheDocument()
  expect(await button('save')).toBeEnabled()
  await user.click(screen.getByRole('button', { name: t('app.cancel') }))
  expect(await screen.findByRole('heading', { name: 'Escala de sept-26' })).toBeVisible()
})

it('corrects a scale, saying which one it was when it was opened', async () => {
  const { user } = renderPanel()
  const saves = mockApi('put', `${BASE}/2026-09`, [])
  await user.click(await button('edit'))

  expect(screen.getByRole('heading', { name: label('editing', { label: 'sept-26' }) })).toBeVisible()
  expect(screen.queryByLabelText(label('month'))).not.toBeInTheDocument()
  await user.clear(field('categoryOf', 1))
  await user.type(field('categoryOf', 1), 'Superior')
  await user.click(screen.getByRole('button', { name: label('removeRow', { row: 2 }) }))
  await user.click(await button('save'))

  await waitFor(() => expect(saves).toHaveLength(1))
  expect(saves[0].body).toEqual({
    items: [{ post: 'Intendente', category: 'Superior', basic_salary: 3000000 }],
    base: 'r2',
    note: '',
  })
})

it('says which texts name a person, and why else it was not saved', async () => {
  const { user } = renderPanel()
  const details = [
    { row: 2, field: 'post' },
    { row: 0, field: 'note' },
  ]
  mockApi('put', `${BASE}/2026-09`, { error: { code: 'table_names_someone', details } }, 422)
  await user.click(await button('edit'))
  await user.click(await button('save'))

  expect(await screen.findByText(t('errors.table_names_someone'))).toBeVisible()
  expect(screen.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
    'Fila 2: Cargo',
    'Qué cambió',
  ])

  mockApiError('put', `${BASE}/2026-09`, 409, 'table_changed')
  await user.click(await button('save'))
  expect(await screen.findByText(t('errors.table_changed'))).toBeVisible()
  expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
})

it('names nothing when the server does not say which', async () => {
  const { user } = renderPanel()
  mockApiError('put', `${BASE}/2026-09`, 422, 'table_names_someone')
  await user.click(await button('edit'))
  await user.click(await button('save'))

  expect(await screen.findByText(t('errors.table_names_someone'))).toBeVisible()
})

it('brings the scale of a file into the table, to be looked at before saving it', async () => {
  const { user } = renderPanel()
  // The server writes the amounts as it keeps them.
  mockApi('post', `${BASE}/read`, [{ post: 'Vocal', category: '', basic_salary: '1250300.50' }])
  await user.click(await button('new'))

  const input = document.querySelector('input[type=file]') as HTMLInputElement
  await user.upload(input, new File(['x'], 'escala.csv', { type: 'text/csv' }))

  await waitFor(() => expect(field('postOf', 1)).toHaveValue('Vocal'))
  expect(field('basicSalaryOf', 1)).toHaveValue('$ 1.250.300,50')
  expect(screen.queryByLabelText(label('postOf', { row: 2 }))).not.toBeInTheDocument()
})

it('deletes a scale, once confirmed', async () => {
  const { loads, user } = renderPanel()
  const deleted = mockApi('delete', `${BASE}/2026-09`, [])

  await user.click(await button('delete'))
  await answerConfirm(user, false, label('delete'))
  expect(deleted).toHaveLength(0)
  await user.click(await button('delete'))
  const asked = await answerConfirm(user, true, label('delete'))

  expect(asked).toContain(label('deleteConfirm', { label: 'sept-26' }))
  await waitFor(() => expect(loads).toHaveLength(2))
  expect(deleted).toHaveLength(1)
})

it('starts the first scale with an empty row', async () => {
  const { user } = renderPanel([])

  expect(await screen.findByText(label('none'))).toBeVisible()
  expect(screen.queryByLabelText(label('scale'))).not.toBeInTheDocument()
  await user.click(await button('new'))

  expect(field('postOf', 1)).toHaveValue('')
  expect(screen.queryByText(/^Empieza con/)).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: label('removeRow', { row: 1 }) }))
  expect(await button('save')).toBeDisabled()
})

it('says why the scales cannot be shown', async () => {
  mockApiError('get', BASE, 403, 'forbidden')
  renderApp(<SalaryPanel />, { me: makeMe({ managesOpenData: true }) })

  expect(await screen.findByText(t('errors.forbidden'))).toBeVisible()
})
