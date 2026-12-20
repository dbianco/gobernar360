import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { FIRST } from '../field/testData'
import { HeaderNotices } from './HeaderNotices'
import { ASSIGNED, makeRow, NOTIFICATIONS } from './testData'
import { renderCommitments } from './testRender'
import type { Notifications } from './types'

const label = (key: string, options = {}) => t(`notices.${key}`, options)

const pending = (commitments: number, visits: number, overdue = 0) =>
  overdue > 0
    ? label('pendingOverdueLabel', { count: commitments + visits, commitments, visits, overdue })
    : label('pendingLabel', { count: commitments + visits, commitments, visits })

function renderHeader(notifications: Notifications, visits: unknown[] = []) {
  mockApi('get', '/notifications', notifications)
  mockApi('get', '/field/visits', visits as never)
  renderCommitments(<HeaderNotices />)
  return userEvent.setup()
}

it('counts what one owes and the visits in one icon, and the news in the bell', async () => {
  renderHeader(NOTIFICATIONS, [
    { ...FIRST, id: 'v-1' },
    { ...FIRST, id: 'v-2', state: 'done' },
  ])

  const mine = await screen.findByRole('link', { name: pending(2, 1, 1) })
  expect(mine).toHaveAttribute('href', '/commitments')
  expect(screen.getByRole('link', { name: label('newsLabel', { count: 2 }) })).toHaveAttribute(
    'href',
    '/notifications',
  )
  expect(screen.getByText('3')).toBeInTheDocument()
  expect(screen.getByText('2')).toBeInTheDocument()
  // The map pin is gone: the visits are in the same icon.
  expect(screen.queryByRole('link', { name: /Visitas pendientes/ })).toBeNull()
})

it('counts only the commitments while the visits are not known', async () => {
  mockApi('get', '/notifications', { mine: [makeRow()], others: [], recent: [] })
  mockApiError('get', '/field/visits', 500, 'boom')
  renderCommitments(<HeaderNotices />)

  expect(await screen.findByRole('link', { name: pending(1, 0) })).toBeInTheDocument()
})

it('shows what one owes and the visits on hover, each in its own block', async () => {
  const user = renderHeader({ mine: [makeRow()], others: [], recent: [] }, [FIRST])

  await user.hover(await screen.findByRole('link', { name: pending(1, 1) }))

  const title = await screen.findByText(label('sections.pending'))
  const card = within(title.parentElement!)
  expect(card.getByText(label('sections.visits'))).toBeInTheDocument()
  expect(card.getByRole('link', { name: 'Plaza central' })).toBeInTheDocument()
  expect(card.getByText('Mirar el cordón')).toBeInTheDocument()
  expect(card.getByRole('link', { name: 'Certificar la obra' })).toHaveAttribute(
    'href',
    '/commitments/co-1',
  )
  expect(card.getByText('30/11/2026')).toBeInTheDocument()
  expect(card.getByText(t('commitments.states.open'))).toBeInTheDocument()
  expect(card.getByRole('link', { name: label('seeAll') })).toHaveAttribute(
    'href',
    '/commitments',
  )
})

it('shows the news on hover, of one\'s own and of others\'', async () => {
  const user = renderHeader(NOTIFICATIONS)

  await user.hover(await screen.findByRole('link', { name: label('newsLabel', { count: 2 }) }))

  const card = within((await screen.findByText(label('title'))).parentElement!)
  expect(card.getByText(label('kinds.assigned', { actor: 'Zoe Ruiz' }))).toBeInTheDocument()
  expect(card.getByText(label('kinds.done', { actor: 'Leo Paz' }))).toBeInTheDocument()
  // What has no news is not news.
  expect(card.queryByText('Pedir fotos')).toBeNull()
})

it('says when there is nothing', async () => {
  const user = renderHeader({ mine: [], others: [], recent: [] })

  await user.hover(await screen.findByRole('link', { name: pending(0, 0) }))
  expect(await screen.findByText(label('empty.pending'))).toBeInTheDocument()
  await user.hover(screen.getByRole('link', { name: label('newsLabel', { count: 0 }) }))
  expect(await screen.findByText(label('noNews'))).toBeInTheDocument()
  // No count of zero.
  expect(screen.queryByText('0')).toBeNull()
})

it('previews five and says how many more there are', async () => {
  const rows = Array.from({ length: 120 }, (_, index) =>
    makeRow({ id: `co-${index}`, description: `Tarea ${index}`, news: [ASSIGNED] }),
  )
  const user = renderHeader({ mine: rows, others: [], recent: [] })

  await user.hover(await screen.findByRole('link', { name: pending(120, 0) }))
  expect(await screen.findByText(label('more', { count: 115 }))).toBeInTheDocument()
  expect(screen.getAllByRole('link', { name: /^Tarea/ })).toHaveLength(5)
  expect(screen.getAllByText('99+')).toHaveLength(2)
})

it('looks again for news without reloading', async () => {
  const requests = mockApi('get', '/notifications', { mine: [], others: [], recent: [] })
  renderCommitments(<HeaderNotices />)
  await screen.findByRole('link', { name: label('newsLabel', { count: 0 }) })
  await waitFor(() => expect(requests).toHaveLength(1))

  // Coming back to the window.
  window.dispatchEvent(new Event('visibilitychange'))
  document.dispatchEvent(new Event('visibilitychange'))

  await waitFor(() => expect(requests.length).toBeGreaterThan(1))
})

it('previews five visits and says how many more there are, with or without a note', async () => {
  const visits = Array.from({ length: 7 }, (_, index) => ({
    ...FIRST,
    id: `v-${index}`,
    note: index === 0 ? null : FIRST.note,
  }))
  const user = renderHeader({ mine: [], others: [], recent: [] }, visits)

  await user.hover(await screen.findByRole('link', { name: pending(0, 7) }))

  expect(await screen.findByText(label('more', { count: 2 }))).toBeInTheDocument()
  expect(screen.getAllByRole('link', { name: 'Plaza central' })).toHaveLength(5)
})
