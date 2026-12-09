import { IconLeaf } from '@tabler/icons-react'
import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { StatusCard } from './StatusCard'

const render = (status: Parameters<typeof StatusCard>[0]['status']) => {
  renderApp(<StatusCard name="Ambiental" icon={IconLeaf} status={status} />, { me: makeMe() })
  return within(screen.getByRole('group', { name: 'Ambiental' }))
}

it('shows the latest light with its month, and the earlier ones from the oldest', () => {
  const card = render([
    { year: 2025, month: 2, color: 'red' },
    { year: 2025, month: 1, color: 'yellow' },
    { year: 2024, month: 12, color: 'green' },
  ])

  expect(card.getByText(t('status.states.red'))).toBeInTheDocument()
  expect(card.getByText('Febrero 2025')).toBeInTheDocument()
  expect(card.getAllByRole('img').map((light) => light.getAttribute('aria-label'))).toEqual([
    'Diciembre: En orden',
    'Enero: Con atención',
  ])
})

it('says so when there is no light yet', () => {
  const card = render([])

  expect(card.getByText(t('status.states.none'))).toBeInTheDocument()
  expect(card.queryByRole('img')).toBeNull()
})
