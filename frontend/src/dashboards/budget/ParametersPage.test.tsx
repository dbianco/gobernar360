import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { answerConfirm } from '../../test/confirm'
import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { ParametersPage } from './ParametersPage'
import { AREAS, FUNCTIONS, SOURCES, WORKS } from './testData'
import { BASE, renderBudget } from './testRender'
import type { Classification } from './types'

const label = (key: string, options = {}) => t(`budget.parameters.${key}`, options)
const button = (name: string) => screen.getByRole('button', { name })
const dialog = async (name: string) => within(await screen.findByRole('dialog', { name }))
const closed = () => waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

async function renderParameters(classifications?: Classification[]) {
  const view = renderBudget(<ParametersPage />, {
    level: 'admin',
    route: '/d/budget/parameters',
    classifications,
  })
  if (classifications === undefined) await screen.findByText(AREAS.name)
  return view.requests
}

/** Open the entries of a classification. */
async function entriesOf(user: ReturnType<typeof userEvent.setup>, classification: Classification) {
  const name = label('entriesOf', { name: classification.name })
  await user.click(button(name))
  return within(await screen.findByRole('region', { name }))
}

it('says what each classification stands for', async () => {
  await renderParameters()

  expect(
    screen.getByText(
      [t('budget.concepts.functional'), `${label('level')} 2`, t('budget.appliesTo.expense')].join(
        ' · ',
      ),
    ),
  ).toBeInTheDocument()
})

it('starts a municipality from the usual classifications', async () => {
  const requests = await renderParameters([])
  const model = mockApi('post', `${BASE}/classifications/model`, [AREAS] as never, 201)
  expect(await screen.findByText(label('empty'))).toBeInTheDocument()

  await userEvent.click(button(label('useModel')))

  await waitFor(() => expect(model).toHaveLength(1))
  await waitFor(() => expect(requests.classifications.length).toBeGreaterThan(1))
})

it('adds a classification of the municipality', async () => {
  await renderParameters()
  const requests = mockApi('post', `${BASE}/classifications`, AREAS as never, 201)
  const user = userEvent.setup()

  await user.click(button(label('add')))
  const modal = await dialog(label('add'))
  await user.type(modal.getByRole('textbox', { name: label('name') }), 'Barrio')
  await user.selectOptions(modal.getByLabelText(label('concept')), 'other')
  await user.clear(modal.getByRole('spinbutton', { name: label('level') }))
  await user.type(modal.getByRole('spinbutton', { name: label('level') }), '2')
  await user.selectOptions(modal.getByLabelText(label('appliesTo')), 'expense')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({
    name: 'Barrio',
    concept: 'other',
    level: 2,
    applies_to: 'expense',
  })
  await closed()
})

it('edits a classification, and says why it could not', async () => {
  await renderParameters()
  const requests = mockApiError('patch', `${BASE}/classifications/${SOURCES.id}`, 409, 'conflict')
  const user = userEvent.setup()
  const edit = () => button(label('editNamed', { name: SOURCES.name }))

  await user.click(edit())
  const modal = await dialog(label('edit'))
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  expect(await modal.findByText(t('errors.conflict'))).toBeInTheDocument()
  expect(requests[0].body).toEqual({
    name: 'Fuente',
    concept: 'funding',
    level: 1,
    applies_to: 'both',
  })
  await user.click(modal.getByRole('button', { name: t('app.cancel') }))
  await closed()
  await user.click(edit())
  await dialog(label('edit'))
  await user.keyboard('{Escape}')
  await closed()
})

it('deletes a classification after asking, unless it is in use', async () => {
  await renderParameters()
  const requests = mockApiError('delete', `${BASE}/classifications/${AREAS.id}`, 409, 'in_use')
  const user = userEvent.setup()
  const named = label('deleteNamed', { name: AREAS.name })

  await user.click(button(named))
  expect(await answerConfirm(user, false)).toContain(named)
  expect(requests).toHaveLength(0)
  await user.click(button(named))
  await answerConfirm(user, true)

  expect(await screen.findByText(t('errors.in_use'))).toBeInTheDocument()
})

it('shows the entries of a classification with what residents are told of each area', async () => {
  await renderParameters()
  const user = userEvent.setup()

  const entries = await entriesOf(user, AREAS)
  expect(await entries.findByRole('row', { name: /^01 Obras Calles y plazas\./ })).toBeVisible()
  expect(entries.getByRole('row', { name: /^— Salud —/ })).toBeInTheDocument()
  await user.type(entries.getByRole('searchbox'), 'zzz')
  expect(entries.getByText(t('app.noMatches'))).toBeInTheDocument()
  // Pressed again, it folds.
  await user.click(button(label('entriesOf', { name: AREAS.name })))
  expect(screen.queryByRole('searchbox')).not.toBeInTheDocument()
})

it('adds an area with its plain words', async () => {
  await renderParameters()
  const requests = mockApi('post', `${BASE}/categories`, WORKS as never, 201)
  const user = userEvent.setup()
  await entriesOf(user, AREAS)

  await user.click(button(label('addEntryTo', { name: AREAS.name })))
  const modal = await dialog(label('addEntry'))
  await user.type(modal.getByRole('textbox', { name: label('code') }), '03')
  await user.type(modal.getByRole('textbox', { name: label('name') }), 'Cultura')
  await user.type(modal.getByRole('textbox', { name: label('description') }), 'Fiestas.')
  expect(modal.queryByLabelText(label('cofog'))).not.toBeInTheDocument()
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({
    classification_id: AREAS.id,
    code: '03',
    name: 'Cultura',
    description: 'Fiestas.',
    cofog: null,
  })
  await closed()
})

it('says which international function each function is', async () => {
  await renderParameters()
  const requests = mockApi('patch', `${BASE}/categories/f-1`, WORKS as never)
  const user = userEvent.setup()
  const entries = await entriesOf(user, FUNCTIONS)

  expect(await entries.findByText(t('budget.cofog.06'))).toBeInTheDocument()
  await user.click(button(label('editNamed', { name: 'Servicios urbanos' })))
  const modal = await dialog(label('editEntry'))
  expect(modal.queryByRole('textbox', { name: label('description') })).not.toBeInTheDocument()
  await user.selectOptions(modal.getByLabelText(label('cofog')), '05')
  await user.click(modal.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({
    code: '3.9',
    name: 'Servicios urbanos',
    description: '',
    cofog: '05',
  })
})

it('says why an entry was not saved or deleted', async () => {
  await renderParameters()
  mockApiError('patch', `${BASE}/categories/a-1`, 422, 'published_personal_data')
  mockApiError('delete', `${BASE}/categories/a-1`, 409, 'in_use')
  const user = userEvent.setup()
  const entries = await entriesOf(user, AREAS)
  await entries.findByRole('row', { name: /Obras/ })

  await user.click(button(label('editNamed', { name: 'Obras' })))
  const modal = await dialog(label('editEntry'))
  await user.click(modal.getByRole('button', { name: t('app.save') }))
  expect(await modal.findByText(t('errors.published_personal_data'))).toBeInTheDocument()
  await user.keyboard('{Escape}')
  await closed()
  await user.click(button(label('deleteNamed', { name: 'Obras' })))

  expect(await entries.findByText(t('errors.in_use'))).toBeInTheDocument()
})

it('says when a classification has no entries yet, or why they cannot be shown', async () => {
  await renderParameters()
  mockApi('get', `${BASE}/categories`, [])
  const user = userEvent.setup()

  const areas = await entriesOf(user, AREAS)
  expect(await areas.findByText(label('noEntries'))).toBeInTheDocument()
  mockApiError('get', `${BASE}/categories`, 403, 'forbidden')
  const sources = await entriesOf(user, SOURCES)

  expect(await sources.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

it('says why the classifications cannot be shown', async () => {
  renderBudget(<ParametersPage />, { level: 'admin' })
  mockApiError('get', `${BASE}/classifications`, 403, 'forbidden')

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})
