import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { answerConfirm } from '../../test/confirm'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { FIRST, MADE, SECOND } from './testData'
import { VisitsPage } from './VisitsPage'

const show = () => renderApp(<VisitsPage />, { me: makeMe(), route: '/visits' })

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
