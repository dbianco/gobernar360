import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, expect, test, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { choosePerson } from '../../test/person'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError, server } from '../../test/server'
import { ANA, LEO } from '../commitments/testData'
import { InspectionPanel } from './InspectionPanel'
import { SEEN } from './testData'

const SUBJECT = { dashboard_key: 'projects', kind: 'project', ref: 'pr-1' }

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:photo')
  URL.revokeObjectURL = vi.fn()
})

const show = (level: 'viewer' | 'editor' = 'editor') =>
  renderApp(<InspectionPanel subject={SUBJECT} />, {
    me: makeMe({ dashboards: { projects: level } }),
  })

test('the history shows who saw it and when, with its photos', async () => {
  mockApi('get', '/field/inspections', [SEEN])
  show()

  const seen = await screen.findByRole('article')
  expect(within(seen).getByText('Cordón roto')).toBeInTheDocument()
  expect(within(seen).getByText(/Ana Gómez, 10\/03\/2026 11:00/)).toBeInTheDocument()
  const photos = within(seen).getAllByRole('img')
  expect(photos).toHaveLength(2)
  expect(photos[0]).toHaveAttribute('src', '/api/field/inspections/i-1/photos/p-1')
  expect(within(seen).getByText(t('field.panel.accuracy', { meters: 12 }))).toBeInTheDocument()
})

test('a clock that is wrong shows, and so does a correction', async () => {
  mockApi('get', '/field/inspections', [
    { ...SEEN, clock_off: true, corrects_id: 'i-0', accuracy_m: null, photo_ids: [], note: '' },
  ])
  show()

  expect(await screen.findByText(/El reloj del teléfono no coincide/)).toBeInTheDocument()
  expect(screen.getByText(t('field.panel.corrects'))).toBeInTheDocument()
  expect(screen.getByText(t('field.panel.position'))).toBeInTheDocument()
})

test('with nothing seen yet it says so', async () => {
  mockApi('get', '/field/inspections', [])
  show()

  expect(await screen.findByText(t('field.panel.empty'))).toBeInTheDocument()
})

test('whoever may not know the record sees nothing', async () => {
  mockApiError('get', '/field/inspections', 404, 'not_found')
  const { container } = show()

  await waitFor(() => expect(container.querySelector('section')).toBeNull())
})

test('another failure is shown', async () => {
  mockApiError('get', '/field/inspections', 500, 'generic')
  show()

  expect(await screen.findByRole('alert')).toBeInTheDocument()
})

test('only whoever edits the dashboard gives visits', async () => {
  mockApi('get', '/field/inspections', [])
  show('viewer')

  await screen.findByText(t('field.panel.empty'))
  expect(screen.queryByRole('button', { name: t('field.panel.giveVisit') })).toBeNull()
  expect(screen.getByRole('button', { name: t('field.panel.inspect') })).toBeInTheDocument()
})

test('a visit is given to somebody with a note', async () => {
  mockApi('get', '/field/inspections', [])
  mockApi('get', '/members', [ANA, LEO])
  const given = mockApi('post', '/field/visits', { id: 'v-1' }, 201)
  const user = userEvent.setup()
  show()

  await user.click(await screen.findByRole('button', { name: t('field.panel.giveVisit') }))
  const dialog = await screen.findByRole('dialog', { name: t('field.give.title') })
  await choosePerson(
    user,
    within(dialog).getByRole('combobox', { name: t('field.give.assignee') }),
    'Leo',
    LEO.full_name,
  )
  await user.type(within(dialog).getByLabelText(t('field.give.note')), 'Mirar el cordón')
  await user.click(within(dialog).getByRole('button', { name: t('field.give.save') }))

  await waitFor(() => expect(given).toHaveLength(1))
  expect(given[0].body).toEqual({
    subject: SUBJECT,
    assignee_id: LEO.id,
    note: 'Mirar el cordón',
  })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('a visit that is refused shows why and keeps the form', async () => {
  mockApi('get', '/field/inspections', [])
  mockApi('get', '/members', [ANA, LEO])
  mockApiError('post', '/field/visits', 422, 'invalid_reference')
  const user = userEvent.setup()
  show()

  await user.click(await screen.findByRole('button', { name: t('field.panel.giveVisit') }))
  const dialog = await screen.findByRole('dialog', { name: t('field.give.title') })
  await choosePerson(
    user,
    within(dialog).getByRole('combobox', { name: t('field.give.assignee') }),
    'Leo',
    LEO.full_name,
  )
  await user.click(within(dialog).getByRole('button', { name: t('field.give.save') }))

  expect(await within(dialog).findByRole('alert')).toBeInTheDocument()
})

test('inspecting opens the form, and a correction starts from the one corrected', async () => {
  mockApi('get', '/field/inspections', [SEEN])
  const requests: unknown[] = []
  server.use(
    http.put('*/api/field/inspections/:id', async ({ request, params }) => {
      requests.push(await request.json())
      return HttpResponse.json({ id: params.id }, { status: 201 })
    }),
  )
  const user = userEvent.setup()
  show()

  await user.click(await screen.findByRole('button', { name: t('field.panel.correct') }))
  const dialog = await screen.findByRole('dialog', { name: t('field.form.title') })
  await user.type(within(dialog).getByLabelText(t('field.form.note')), 'Era otro cordón')
  await user.click(within(dialog).getByRole('button', { name: t('field.form.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0]).toMatchObject({ corrects_id: 'i-1', subject: SUBJECT })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('a new inspection opens the form without a correction', async () => {
  mockApi('get', '/field/inspections', [])
  const user = userEvent.setup()
  show()

  await user.click(await screen.findByRole('button', { name: t('field.panel.inspect') }))

  expect(await screen.findByRole('dialog', { name: t('field.form.title') })).toBeInTheDocument()
})
