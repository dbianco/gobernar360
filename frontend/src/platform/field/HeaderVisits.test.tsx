import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi } from '../../test/server'
import { HeaderVisits } from './HeaderVisits'
import { FIRST } from './testData'

function renderHeader(visits: unknown[]) {
  mockApi('get', '/field/visits', visits as never)
  renderApp(<HeaderVisits />, { me: makeMe() })
  return userEvent.setup()
}

it('counts the visits still to make and leads to the list', async () => {
  renderHeader([
    { ...FIRST, id: 'v-1' },
    { ...FIRST, id: 'v-2' },
    { ...FIRST, id: 'v-3', state: 'done' },
  ])

  const icon = await screen.findByRole('link', { name: t('field.headerLabel', { count: 2 }) })

  expect(icon).toHaveAttribute('href', '/visits')
  expect(screen.getByText('2')).toBeInTheDocument()
})

it('shows what to look at on hover, and how many more there are', async () => {
  const user = renderHeader(
    Array.from({ length: 7 }, (_, index) => ({ ...FIRST, id: `v-${index}`, note: `Nota ${index}` })),
  )

  await user.hover(await screen.findByRole('link', { name: t('field.headerLabel', { count: 7 }) }))

  const card = within((await screen.findByText(t('field.title'))).parentElement!)
  expect(card.getByText('Nota 0')).toBeInTheDocument()
  expect(card.queryByText('Nota 5')).toBeNull()
  expect(card.getByText(t('notices.more', { count: 2 }))).toBeInTheDocument()
})

it('says when there is nothing to visit, without a count', async () => {
  const user = renderHeader([])

  await user.hover(await screen.findByRole('link', { name: t('field.headerLabel', { count: 0 }) }))

  expect(await screen.findByText(t('field.empty'))).toBeInTheDocument()
  expect(screen.queryByText('0')).toBeNull()
})
