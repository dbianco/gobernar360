import { screen, waitFor } from '@testing-library/react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { expect, it } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import MapsRoutes from './routes'

function Where() {
  return <output>{useLocation().pathname}</output>
}

it('shows the map at its address and sends any other back to it', async () => {
  renderApp(
    <Routes>
      <Route
        path="/d/maps/*"
        element={
          <>
            <MapsRoutes />
            <Where />
          </>
        }
      />
    </Routes>,
    { me: makeMe({ dashboards: { maps: 'viewer' } }), route: '/d/maps/nowhere' },
  )

  expect(screen.getByRole('heading', { name: t('maps.title') })).toBeInTheDocument()
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(/^\/d\/maps$/))
  expect(await screen.findByRole('region', { name: t('maps.label') })).toBeInTheDocument()
})
