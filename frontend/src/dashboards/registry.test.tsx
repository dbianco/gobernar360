import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'

import App from '../App'
import { makeMe } from '../test/fixtures'
import { renderApp, t } from '../test/render'
import { mockApiError } from '../test/server'

it.each(['surveys', 'jobs', 'traffic'])(
  'opens the %s dashboard at its address',
  async (key) => {
    mockApiError('get', `/dashboards/${key}/summary`, 500, 'boom')
    renderApp(<App />, { me: makeMe({ dashboards: { [key]: 'viewer' } }), route: `/d/${key}` })
    expect(await screen.findByRole('heading', { name: t(`${key}.title`), level: 2 })).toBeVisible()
    expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
  },
)

it('opens the maps dashboard at its address', async () => {
  renderApp(<App />, { me: makeMe({ dashboards: { maps: 'viewer' } }), route: '/d/maps' })
  expect(await screen.findByRole('heading', { name: t('maps.title'), level: 2 })).toBeVisible()
})
