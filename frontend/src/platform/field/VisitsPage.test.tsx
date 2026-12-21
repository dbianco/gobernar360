import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { answerConfirm } from '../../test/confirm'
import { renderApp, t } from '../../test/render'
import { http, HttpResponse } from 'msw'
import { mockApi, mockApiError, server } from '../../test/server'
import { FIRST, HIDDEN, MADE, SECOND } from './testData'
import { VisitsList } from './VisitsPage'

const show = () => renderApp(<VisitsList />, { me: makeMe(), route: '/visits' })

test('the day is a list in the order the member chose, with the way only where there is a place', async () => {
  mockApi('get', '/field/visits', [FIRST, SECOND])
  show()

  const cards = await screen.findAllByRole('article')
  expect(cards).toHaveLength(2)
  expect(within(cards[0]).getByRole('link', { name: 'Plaza central' })).toBeInTheDocument()
  expect(within(cards[0]).getByText(t('field.visitNote', { note: 'Mirar el cordón' }))).toBeInTheDocument()
  expect(within(cards[0]).getByText(t('field.givenBy', { name: 'Leo Paz' }))).toBeInTheDocument()
  const way = within(cards[0]).getByRole('link', { name: t('field.directions') })
  expect(way).toHaveAttribute(
    'href',
    'https://www.google.com/maps/dir/?api=1&destination=-31.5,-62.3',
  )
  expect(within(cards[1]).queryByRole('link', { name: t('field.directions') })).toBeNull()
})

test('the first cannot go up and the last cannot go down', async () => {
  mockApi('get', '/field/visits', [FIRST, SECOND])
  show()

  const cards = await screen.findAllByRole('article')
  expect(within(cards[0]).getByRole('button', { name: t('field.up') })).toBeDisabled()
  expect(within(cards[1]).getByRole('button', { name: t('field.down') })).toBeDisabled()
})

test('moving one sends the new order', async () => {
  mockApi('get', '/field/visits', [FIRST, SECOND])
  const sent = mockApi('put', '/field/visits/order', null, 204)
  const user = userEvent.setup()
  show()

  const cards = await screen.findAllByRole('article')
  await user.click(within(cards[1]).getByRole('button', { name: t('field.up') }))

  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0].body).toEqual({ ids: ['v-2', 'v-1'] })
})

test('moving one down sends the new order too', async () => {
  mockApi('get', '/field/visits', [FIRST, SECOND])
  const sent = mockApi('put', '/field/visits/order', null, 204)
  const user = userEvent.setup()
  show()

  const cards = await screen.findAllByRole('article')
  await user.click(within(cards[0]).getByRole('button', { name: t('field.down') }))

  await waitFor(() => expect(sent[0].body).toEqual({ ids: ['v-2', 'v-1'] }))
})

test('dropping one asks first, and does nothing when the answer is no', async () => {
  mockApi('get', '/field/visits', [FIRST])
  const dropped = mockApi('delete', '/field/visits/v-1', null, 204)
  const user = userEvent.setup()
  show()

  await user.click(await screen.findByRole('button', { name: t('field.drop') }))
  await answerConfirm(user, false, t('field.dropTitle'))

  expect(dropped).toHaveLength(0)
})

test('dropping one takes it off the list', async () => {
  mockApi('get', '/field/visits', [FIRST])
  const dropped = mockApi('delete', '/field/visits/v-1', null, 204)
  const user = userEvent.setup()
  show()

  await user.click(await screen.findByRole('button', { name: t('field.drop') }))
  mockApi('get', '/field/visits', [])
  await answerConfirm(user, true, t('field.dropTitle'))

  await waitFor(() => expect(dropped).toHaveLength(1))
  expect(await screen.findByText(t('field.empty'))).toBeInTheDocument()
})

test('a change that fails says so', async () => {
  mockApi('get', '/field/visits', [FIRST, SECOND])
  mockApiError('put', '/field/visits/order', 422, 'invalid_reference')
  const user = userEvent.setup()
  show()

  const cards = await screen.findAllByRole('article')
  await user.click(within(cards[1]).getByRole('button', { name: t('field.up') }))

  expect(await screen.findByRole('alert')).toBeInTheDocument()
})

test('what was made is listed apart, without buttons', async () => {
  mockApi('get', '/field/visits', [FIRST, MADE])
  show()

  const cards = await screen.findAllByRole('article')
  expect(cards).toHaveLength(2)
  expect(screen.getByRole('heading', { name: t('field.doneTitle') })).toBeInTheDocument()
  expect(within(cards[1]).getByText(/10\/03\/2026/)).toBeInTheDocument()
  expect(within(cards[1]).queryByRole('button')).toBeNull()
})

test('with nothing to visit it says so', async () => {
  mockApi('get', '/field/visits', [])
  show()

  expect(await screen.findByText(t('field.empty'))).toBeInTheDocument()
})

test('a list that cannot be read shows the error', async () => {
  mockApiError('get', '/field/visits', 500, 'generic')
  show()

  expect(await screen.findByRole('alert')).toBeInTheDocument()
})

test('inspecting a visit opens the form for its record and answers that visit', async () => {
  mockApi('get', '/field/visits', [FIRST])
  const requests: unknown[] = []
  server.use(
    http.put('*/api/field/inspections/:id', async ({ request, params }) => {
      requests.push(await request.json())
      return HttpResponse.json({ id: params.id }, { status: 201 })
    }),
  )
  const user = userEvent.setup()
  show()

  await user.click(await screen.findByRole('button', { name: t('field.inspect') }))
  const dialog = await screen.findByRole('dialog', { name: t('field.form.title') })
  await user.type(within(dialog).getByLabelText(t('field.form.note')), 'Visto')
  mockApi('get', '/field/visits', [])
  await user.click(within(dialog).getByRole('button', { name: t('field.form.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0]).toMatchObject({
    visit_id: 'v-1',
    subject: { dashboard_key: 'projects', kind: 'project', ref: 'pr-1' },
  })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

test('a record the member may no longer know cannot be inspected from the list', async () => {
  mockApi('get', '/field/visits', [{ ...FIRST, subject: HIDDEN, place: null }])
  show()

  await screen.findByRole('article')
  expect(screen.queryByRole('button', { name: t('field.inspect') })).toBeNull()
})

test('the form can be closed without sending anything', async () => {
  mockApi('get', '/field/visits', [FIRST])
  const user = userEvent.setup()
  show()

  await user.click(await screen.findByRole('button', { name: t('field.inspect') }))
  await screen.findByRole('dialog', { name: t('field.form.title') })
  await user.keyboard('{Escape}')

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

const many = (count: number, state: 'open' | 'done') =>
  Array.from({ length: count }, (_, index) => ({
    ...FIRST,
    id: `${state}-${index}`,
    state,
    position: index,
    done_on: state === 'done' ? '2026-03-10' : null,
    note: `${state} ${index + 1}`,
  }))

test('more than ten to visit go in pages, and the order is the whole list\'s', async () => {
  mockApi('get', '/field/visits', many(12, 'open'))
  const sent = mockApi('put', '/field/visits/order', null, 204)
  const user = userEvent.setup()
  show()

  expect(await screen.findAllByRole('article')).toHaveLength(10)
  await user.click(screen.getByRole('button', { name: t('app.pager.next') }))
  const cards = await screen.findAllByRole('article')
  expect(cards).toHaveLength(2)
  expect(within(cards[0]).getByText(t('field.visitNote', { note: 'open 11' }))).toBeInTheDocument()

  // The first of the second page goes up past the end of the first.
  await user.click(within(cards[0]).getByRole('button', { name: t('field.up') }))

  await waitFor(() => expect(sent).toHaveLength(1))
  expect((sent[0].body as { ids: string[] }).ids.slice(9, 11)).toEqual(['open-10', 'open-9'])
})

test('the ones made have their own pages', async () => {
  mockApi('get', '/field/visits', [...many(1, 'open'), ...many(11, 'done')])
  const user = userEvent.setup()
  show()

  expect(await screen.findAllByRole('article')).toHaveLength(11)
  await user.click(screen.getByRole('button', { name: t('app.pager.next') }))

  expect(await screen.findAllByRole('article')).toHaveLength(2)
})
