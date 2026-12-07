import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { StaffPanel } from './StaffPanel'
import { makeStaff, MAYOR, SCALES } from './testData'
import type { Scale, Staff } from './types'

const label = (key: string, options = {}) => t(`transparency.staff.${key}`, options)
const names = (key: string, options = {}) => t(`transparency.names.${key}`, options)
const BASE = '/transparency/staff'

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-11-15T15:00:00Z') })
})
afterEach(() => {
  vi.useRealTimers()
})

function renderPanel(staff: Partial<Staff> = {}, scales: Scale[] = SCALES) {
  const loads = mockApi('get', BASE, makeStaff(staff))
  mockApi('get', '/transparency/salary-scales', scales)
  renderApp(<StaffPanel />, { me: makeMe({ managesOpenData: true }) })
  return { loads, user: userEvent.setup() }
}

const cells = () =>
  screen
    .getAllByRole('row')
    .slice(1)
    .map((row) =>
      within(row)
        .getAllByRole('cell')
        .slice(0, 5)
        .map((cell) => (cell.textContent ?? '').replace(/\s/g, ' ')),
    )
const inDialog = async () => within(await screen.findByRole('dialog'))
const field = (key: string) => ({
  name: t(`transparency.fields.${key}`),
  exact: false,
})

it('shows who is in the list, what they are paid and since or until when', async () => {
  const [mayor, director] = makeStaff().rows
  renderPanel({
    rows: [
      mayor,
      { ...director, end_date: '2027-12-09' },
      { ...director, last_name: 'Luna', end_date: '2026-10-31' },
      { ...director, last_name: 'Oviedo', start_date: '2026-12-01' },
    ],
  })

  expect(await screen.findByText('Quiroga, Mirta')).toBeVisible()
  expect(cells()).toEqual([
    ['Quiroga, Mirta', 'Intendente', 'A', '$ 3.000.000,00', 'En funciones'],
    ['Villalba, Noelia', 'Director', '—', label('noSalary'), 'En funciones, hasta el 09/12/2027'],
    ['Luna, Noelia', 'Director', '—', label('noSalary'), 'Hasta el 31/10/2026'],
    ['Oviedo, Noelia', 'Director', '—', label('noSalary'), 'Desde el 01/12/2026'],
  ])
  // Nothing to save yet.
  expect(screen.queryByText(label('unsaved'))).not.toBeInTheDocument()
})

it('finds somebody by name or post', async () => {
  const { user } = renderPanel()
  const search = await screen.findByPlaceholderText(label('searchHint'))

  await user.type(search, 'director')
  await waitFor(() => expect(cells()).toHaveLength(1))
  expect(cells()[0][0]).toBe('Villalba, Noelia')
  await user.type(search, 'zzz')

  expect(await screen.findByText(t('app.noMatches'))).toBeVisible()
})

it('adds somebody with a post of the scale, and saves the list whole', async () => {
  const { loads, user } = renderPanel()
  const saves = mockApi('put', BASE, {})
  await user.click(await screen.findByRole('button', { name: label('add') }))
  const dialog = await inDialog()

  await user.type(dialog.getByRole('textbox', field('last_name')), 'Ferrari')
  await user.type(dialog.getByRole('textbox', field('first_name')), 'Lucrecia')
  await user.type(dialog.getByRole('combobox', field('post')), 'Secretario')
  // The scale has that post in only one category.
  expect(dialog.getByRole('combobox', field('category'))).toHaveValue('B')
  await user.type(dialog.getByRole('textbox', field('level')), '2')
  await user.type(dialog.getByRole('textbox', field('reports_to')), 'Intendencia')
  await user.type(dialog.getByLabelText(t('transparency.fields.start_date')), '01/03/2024')
  await user.type(dialog.getByLabelText(t('transparency.fields.end_date')), '01/03/2028')
  await user.type(dialog.getByRole('textbox', field('duties')), 'Hacienda.')
  await user.click(dialog.getByRole('button', { name: label('keepRow') }))

  expect(cells()).toHaveLength(3)
  expect(saves).toHaveLength(0)
  await user.type(screen.getByLabelText(t('openData.upload.note')), ' Nueva secretaria. ')
  await user.click(screen.getByRole('button', { name: label('save') }))

  await waitFor(() => expect(loads).toHaveLength(2))
  expect(saves.map((request) => request.body)).toEqual([
    {
      rows: [
        MAYOR,
        { ...MAYOR, last_name: 'Villalba', first_name: 'Noelia', post: 'Director', category: '' },
        {
          last_name: 'Ferrari',
          first_name: 'Lucrecia',
          level: '2',
          post: 'Secretario',
          category: 'B',
          duties: 'Hacienda.',
          reports_to: 'Intendencia',
          start_date: '2024-03-01',
          end_date: '2028-03-01',
        },
      ],
      base: 's1',
      note: 'Nueva secretaria.',
    },
  ])
})

it('corrects and removes somebody, and goes back to what was saved', async () => {
  const { user } = renderPanel()
  await user.click(await screen.findByRole('button', { name: label('edit', { name: 'Mirta Quiroga' }) }))
  const dialog = await inDialog()
  const category = dialog.getByRole('combobox', field('category'))
  await user.clear(category)
  await user.type(category, 'Z')
  const start = dialog.getByLabelText(t('transparency.fields.start_date'))
  await user.clear(start)
  const end = dialog.getByLabelText(t('transparency.fields.end_date'))
  await user.type(end, '01/03/2028')
  await user.clear(end)
  await user.click(dialog.getByRole('button', { name: label('keepRow') }))
  await user.click(screen.getByRole('button', { name: label('remove', { name: 'Noelia Villalba' }) }))

  expect(cells()).toEqual([['Quiroga, Mirta', 'Intendente', 'Z', label('noSalary'), 'En funciones']])
  await user.click(screen.getByRole('button', { name: label('discard') }))

  expect(cells()).toHaveLength(2)
  expect(screen.queryByText(label('unsaved'))).not.toBeInTheDocument()
})

it('leaves the list as it was when the form is cancelled', async () => {
  const { user } = renderPanel({ rows: [] }, [])
  expect(await screen.findByText(label('none'))).toBeVisible()

  await user.click(screen.getByRole('button', { name: label('add') }))
  await user.click((await inDialog()).getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(screen.getByRole('button', { name: label('add') }))
  await user.keyboard('{Escape}')

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(screen.getByText(label('none'))).toBeVisible()
})

it('brings the list of a file into the table, to be looked at before saving it', async () => {
  const { user } = renderPanel()
  mockApi('post', `${BASE}/read`, [{ ...MAYOR, last_name: 'Bustamante' }])
  mockApi(
    'put',
    BASE,
    { error: { code: 'table_names_someone', details: [{ row: 1, field: 'duties' }] } },
    422,
  )
  await screen.findByText('Quiroga, Mirta')

  const input = document.querySelector('input[type=file]') as HTMLInputElement
  await user.upload(input, new File(['x'], 'nomina.csv', { type: 'text/csv' }))
  expect(await screen.findByText('Bustamante, Mirta')).toBeVisible()
  expect(cells()).toHaveLength(1)
  await user.click(screen.getByRole('button', { name: label('save') }))

  expect(await screen.findByText('Fila 1: Funciones')).toBeVisible()
})

it('publishes the names only when an administrator says the municipality decided it', async () => {
  const { loads, user } = renderPanel()
  const decided = mockApi('put', `${BASE}/names`, {})
  expect(await screen.findByText(names('hidden'))).toBeVisible()
  const open = screen.getByRole('button', { name: names('publish') })
  await user.click(open)
  const dialog = await inDialog()

  expect(dialog.getByText(names('publishWarning'))).toBeVisible()
  expect(dialog.getByRole('checkbox', { name: names('sure') })).toBeRequired()
  await user.type(dialog.getByLabelText(names('reason')), ' Decreto 45/2026 ')
  await user.click(dialog.getByRole('checkbox'))
  await user.click(dialog.getByRole('button', { name: names('publish') }))

  await waitFor(() => expect(loads).toHaveLength(2))
  expect(decided.map((request) => request.body)).toEqual([
    { publish: true, reason: 'Decreto 45/2026' },
  ])
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('says who decided it and when, and takes the names out', async () => {
  const { user } = renderPanel({
    publishes_names: true,
    decisions: [
      {
        publish: true,
        reason: 'Decreto 45/2026',
        decided_at: '2026-11-10T15:00:00Z',
        decided_by: 'Ana Gómez',
      },
      { publish: false, reason: '', decided_at: '2026-10-10T15:00:00Z', decided_by: 'Ana Gómez' },
    ],
  })
  mockApiError('put', `${BASE}/names`, 403, 'forbidden')

  expect(await screen.findByText(names('published'))).toBeVisible()
  expect(screen.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
    '10/11/2026 12:00: Ana Gómez decidió publicarlos. Decreto 45/2026',
    '10/10/2026 12:00: Ana Gómez decidió dejar de publicarlos.',
  ])
  await user.click(screen.getByRole('button', { name: names('stop') }))
  const dialog = await inDialog()
  expect(dialog.getByText(names('stopWarning'))).toBeVisible()
  expect(dialog.queryByRole('checkbox')).not.toBeInTheDocument()
  await user.click(dialog.getByRole('button', { name: names('stop') }))

  expect(await dialog.findByText(t('errors.forbidden'))).toBeVisible()
  await user.click(dialog.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('does not offer the decision to whoever only keeps the data', async () => {
  renderPanel({ can_decide: false })

  expect(await screen.findByText(names('onlyAdmins'))).toBeVisible()
  expect(screen.queryByRole('button', { name: names('publish') })).not.toBeInTheDocument()
})

it('says why the list cannot be shown', async () => {
  mockApiError('get', BASE, 403, 'forbidden')
  mockApi('get', '/transparency/salary-scales', SCALES)
  renderApp(<StaffPanel />, { me: makeMe({ managesOpenData: true }) })

  expect(await screen.findByText(t('errors.forbidden'))).toBeVisible()
})
