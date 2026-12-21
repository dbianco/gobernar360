import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { NotificationsPage } from './NotificationsPage'
import { makeNotice, NOTIFICATIONS } from './testData'
import { renderCommitments } from './testRender'
import type { Notifications } from './types'

const label = (key: string, options = {}) => t(`notices.${key}`, options)
const feed = async () => within(await screen.findByRole('region', { name: label('sections.news') }))

function renderPage(notifications: Notifications = NOTIFICATIONS) {
  mockApi('get', '/notifications', notifications)
  renderCommitments(<NotificationsPage />, '/notifications')
  return userEvent.setup()
}

const only = (recent: Notifications['recent']): Notifications => ({ mine: [], others: [], recent })

it('lists what one was told, newest first, and keeps what was read, dimmed', async () => {
  renderPage()

  const list = await feed()
  const rows = list
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))
  expect(rows).toEqual([
    [label('kinds.assigned', { actor: 'Zoe Ruiz' }), 'Certificar la obra', '23/11/2026', label('read')],
    [label('kinds.done', { actor: 'Leo Paz' }), 'Enviar la nota', '23/11/2026', label('read')],
    [label('kinds.assigned', { actor: 'Zoe Ruiz' }), 'Señalizar', '20/11/2026', label('wasRead')],
  ])
  expect(list.getByRole('link', { name: 'Señalizar' })).toHaveAttribute(
    'href',
    '/commitments/co-3',
  )
})

it('says when whoever owes one they gave is no longer a member', async () => {
  renderPage(only([makeNotice({ kind: 'owner_left', actor: null })]))

  expect((await feed()).getByText(label('kinds.owner_left'))).toBeInTheDocument()
})

it('marks one as read: it stays on the list, as read', async () => {
  const user = renderPage()
  const posts = mockApi('post', '/notifications/read', null, 204)
  await feed()
  mockApi('get', '/notifications', {
    ...NOTIFICATIONS,
    recent: NOTIFICATIONS.recent.map((row) => ({ ...row, read: row.id === 'no-1' || row.read })),
  })

  await user.click(
    screen.getByRole('button', { name: label('readNamed', { name: 'Certificar la obra' }) }),
  )

  await waitFor(() => expect(posts[0]?.body).toEqual({ commitment_id: 'co-1' }))
  await waitFor(() => expect(screen.getAllByText(label('wasRead'))).toHaveLength(2))
  expect(screen.getByText('Certificar la obra')).toBeInTheDocument()
})

it('marks everything as read', async () => {
  const user = renderPage()
  const posts = mockApi('post', '/notifications/read', null, 204)

  await user.click(await screen.findByRole('button', { name: label('readAll') }))

  await waitFor(() => expect(posts[0]?.body).toEqual({}))
})

it('has nothing to mark when everything was read', async () => {
  renderPage(only([makeNotice({ read: true })]))

  await feed()
  expect(screen.queryByRole('button', { name: label('readAll') })).toBeNull()
})

it('says why it could not be marked', async () => {
  const user = renderPage()
  mockApiError('post', '/notifications/read', 500, 'boom')

  await user.click(await screen.findByRole('button', { name: label('readAll') }))

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('searches what one was told by the commitment and by who did it', async () => {
  const user = renderPage(
    only([
      makeNotice({ id: 'a', description: 'Enviar la nota', actor: 'Leo Paz' }),
      makeNotice({ id: 'b', description: 'Pedir fotos', actor: 'Leo Paz' }),
      ...Array.from({ length: 10 }, (_, index) =>
        makeNotice({ id: `x-${index}`, description: `Otra ${index}`, actor: 'Zoe Ruiz' }),
      ),
    ]),
  )
  const list = await feed()

  await user.type(list.getByRole('searchbox'), 'fotos paz')
  expect(list.queryByText('Enviar la nota')).toBeNull()
  expect(list.getByText('Pedir fotos')).toBeInTheDocument()
  await user.type(list.getByRole('searchbox'), 'x')

  expect(list.getByText(t('app.noMatches'))).toBeInTheDocument()
})

it('says somebody did it when their account is gone', async () => {
  renderPage(only([makeNotice({ kind: 'done', actor: null })]))

  expect(
    await screen.findByText(label('kinds.done', { actor: label('someone') })),
  ).toBeInTheDocument()
})

it('says there is nothing new when nothing was ever told', async () => {
  renderPage(only([]))

  expect(await screen.findByText(label('empty.news'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('readAll') })).toBeNull()
})

it('reports a list that cannot be loaded', async () => {
  mockApiError('get', '/notifications', 500, 'boom')
  renderCommitments(<NotificationsPage />, '/notifications')

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})
