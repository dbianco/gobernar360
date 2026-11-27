import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import { mapFrame } from '../../platform/geo/testData'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { BASE } from './api'
import { CENTRO, CYCLING, LAYERS, makeViewOut, NORTE, STANDARD, WATER } from './testData'
import { FETCHED } from './testData'
import ViewPage from './ViewPage'
import type { ViewOut } from './types'

function renderView(open: ViewOut | null) {
  mockApi('get', '/zones', [CENTRO, NORTE])
  mockApi('get', `${BASE}/backgrounds`, [STANDARD, CYCLING])
  mockApi('get', `${BASE}/layers`, [{ ...WATER, status: 'ready', fetched_at: FETCHED }, ...LAYERS.slice(1)])
  mockApi('get', `${BASE}/layers/cursos_agua/features`, { features: [], truncated: false })
  mockApi('get', `${BASE}/views`, [])
  if (open) mockApi('get', `${BASE}/views/${open.id}`, open)
  else mockApiError('get', `${BASE}/views/v-9`, 404, 'not_found')
  renderApp(
    <Routes>
      <Route path="/d/maps/v/:id" element={<ViewPage />} />
    </Routes>,
    { me: makeMe({ dashboards: { maps: 'viewer' } }), route: `/d/maps/v/${open?.id ?? 'v-9'}` },
  )
}

it('opening a link applies the state and notes what was skipped', async () => {
  const view = makeViewOut({
    skipped: { zones: 2, layers: 1, background: true },
  })
  renderView(view)
  const map = await mapFrame(t('maps.label'))

  // Only the view's zone is chosen, not the municipality's default of all of them.
  await waitFor(() => expect(within(map).getByText(CENTRO.name)).toBeInTheDocument())
  expect(within(map).queryByText(NORTE.name)).toBeNull()
  expect(
    screen.getByRole('button', { name: t('maps.picker.remove', { name: CENTRO.name }) }),
  ).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: t('maps.picker.remove', { name: NORTE.name }) })).toBeNull()
  expect(
    screen.getByRole('button', { name: t('maps.picker.remove', { name: WATER.title }) }),
  ).toBeInTheDocument()
  // The background of the view.
  await waitFor(() =>
    expect(document.querySelector('.leaflet-tile-pane img')?.getAttribute('src')).toMatch(
      /tile-cyclosm/,
    ),
  )
  expect(screen.getByText(view.name)).toBeInTheDocument()
  const notice = screen.getByRole('status', { name: t('maps.views.skippedLabel') })
  expect(notice).toHaveTextContent(t('maps.views.skippedZones', { count: 2 }))
  expect(notice).toHaveTextContent(t('maps.views.skippedLayers', { count: 1 }))
  expect(notice).toHaveTextContent(t('maps.views.skippedBackground'))
})

it('puts the map where the view left it', async () => {
  renderView(makeViewOut())
  const saved = mockApi('post', `${BASE}/views`, makeViewOut(), 201)
  await mapFrame(t('maps.label'))
  const user = userEvent.setup()

  await user.click(screen.getByRole('button', { name: t('maps.views.menu') }))
  await user.click(await screen.findByRole('button', { name: t('maps.views.save') }))
  const form = await screen.findByRole('dialog', { name: t('maps.views.save') })
  await user.type(within(form).getByRole('textbox', { name: t('maps.views.name') }), 'Copia')
  await user.click(within(form).getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(saved).toHaveLength(1))
  const state = (saved[0].body as { state: { center: number[]; zoom: number } }).state
  expect(state.zoom).toBe(11)
  expect(state.center[0]).toBeCloseTo(-31.5, 1)
  expect(state.center[1]).toBeCloseTo(-61.5, 1)
})

it('has no notice when nothing was skipped', async () => {
  renderView(makeViewOut())
  await mapFrame(t('maps.label'))
  expect(screen.queryByRole('status', { name: t('maps.views.skippedLabel') })).toBeNull()
})

it('a view that is not found says so without a name', async () => {
  renderView(null)

  expect(await screen.findByText(t('maps.views.notFound'))).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: t('maps.label') })).toBeNull()
})
