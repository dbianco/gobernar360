import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import { mapFrame, mark, square } from '../../platform/geo/testData'
import { formatDateTime } from '../../platform/format'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { BASE, POLL_MS } from './api'
import { LAYER_COLOURS } from './colours'
import { capture } from './capture'
import { MapsPage } from './MapsPage'
import {
  BURNT,
  CENTRO,
  CYCLING,
  FETCHED,
  FIRE_STATIONS,
  LAYERS,
  NORTE,
  STANDARD,
  WATER,
} from './testData'
import type { LayerFeatures, LayerState } from './types'

vi.mock('./capture', async (original) => ({
  ...(await original<typeof import('./capture')>()),
  capture: vi.fn(async () => new Blob(['png'], { type: 'image/png' })),
}))

const NOTHING: LayerFeatures = { features: [], truncated: false }

function renderMaps(
  layers: LayerState[] | (() => LayerState[]) = LAYERS,
  backgrounds = [STANDARD, CYCLING],
) {
  mockApi('get', '/zones', [CENTRO, NORTE])
  mockApi('get', `${BASE}/backgrounds`, backgrounds)
  const states = mockApi('get', `${BASE}/layers`, layers)
  renderApp(<MapsPage />, { me: makeMe({ dashboards: { maps: 'viewer' } }) })
  return { user: userEvent.setup(), states }
}

const frame = () => mapFrame(t('maps.label'))
const input = () => screen.getByRole('textbox', { name: t('maps.picker.label') })
const chip = (name: string) =>
  screen.queryByRole('button', { name: t('maps.picker.remove', { name }) })

async function choose(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(input())
  await user.click(screen.getByRole('option', { name }))
  await user.keyboard('{Escape}')
}

it('shows the municipality background and zones', async () => {
  renderMaps()
  const map = await frame()

  // The municipality's background, with its credit, and every zone, written on the map.
  await waitFor(() => expect(within(map).getByText(/OpenStreetMap/)).toBeInTheDocument())
  expect(document.querySelector('.leaflet-tile-pane img')?.getAttribute('src')).toMatch(
    /^https:\/\/tile\.openstreetmap\.org\//,
  )
  await waitFor(() => expect(within(map).getByText(CENTRO.name)).toBeInTheDocument())
  expect(within(map).getByText(NORTE.name)).toBeInTheDocument()
  expect(chip(CENTRO.name)).toBeInTheDocument()
  expect(chip(NORTE.name)).toBeInTheDocument()
  // The facilities switch of other maps is a layer here.
  expect(screen.queryByRole('switch')).toBeNull()

  const user = userEvent.setup()
  await user.click(chip(NORTE.name)!)
  await waitFor(() => expect(within(map).queryByText(NORTE.name)).toBeNull())
  await choose(user, t('settings.map.backgrounds.cyclosm.name'))
  await waitFor(() =>
    expect(document.querySelector('.leaflet-tile-pane img')?.getAttribute('src')).toMatch(
      /tile-cyclosm/,
    ),
  )
  expect(within(map).getByText(/CyclOSM/)).toBeInTheDocument()
})

it('choosing a layer asks the server to load it and shows its loading, failed and empty states', async () => {
  let water: LayerState = { ...WATER, status: 'loading' }
  const { user, states } = renderMaps(() => [
    water,
    { ...BURNT, status: 'ready', fetched_at: FETCHED },
    FIRE_STATIONS,
  ])
  const loads = mockApi('post', `${BASE}/layers/cursos_agua/load`, water, 202)
  const burntLoads = mockApi('post', `${BASE}/layers/area_quemada_2025/load`, {
    ...BURNT,
    status: 'ready',
    fetched_at: FETCHED,
  })
  const burntFeatures = mockApi('get', `${BASE}/layers/area_quemada_2025/features`, NOTHING)
  await frame()
  await waitFor(() => expect(states).toHaveLength(1))

  await choose(user, WATER.title)

  expect(
    await screen.findByText(t('maps.layer.loading', { name: WATER.title })),
  ).toBeInTheDocument()
  expect(loads).toHaveLength(1)
  expect(chip(WATER.title)).toBeInTheDocument()

  // The states are asked for again until the layer is no longer loading.
  water = { ...WATER, status: 'failed', error_code: 'source_unavailable' }
  expect(
    await screen.findByText(
      t('maps.layer.failed', { name: WATER.title, reason: t('maps.errors.source_unavailable') }),
      {},
      { timeout: POLL_MS * 2 },
    ),
  ).toBeInTheDocument()
  const asked = states.length
  expect(asked).toBeGreaterThan(1)
  expect(screen.queryByText(t('maps.layer.loading', { name: WATER.title }))).toBeNull()

  await choose(user, BURNT.title)
  expect(
    await screen.findByText(t('maps.layer.empty', { name: BURNT.title })),
  ).toBeInTheDocument()
  expect(burntLoads).toHaveLength(1)
  expect(burntFeatures[0].url.searchParams.get('bbox')).toMatch(/^-?[\d.]+(,-?[\d.]+){3}$/)
  await new Promise((resolve) => setTimeout(resolve, POLL_MS + 200))
  expect(states).toHaveLength(asked)
}, 15000)

it('the stale notice appears when the copy is old', async () => {
  const kept: LayerState = {
    ...FIRE_STATIONS,
    status: 'failed',
    stale: true,
    fetched_at: FETCHED,
    error_code: 'too_large',
    feature_count: 1,
  }
  const { user } = renderMaps([WATER, BURNT, kept])
  mockApi('post', `${BASE}/layers/cuartel_bomberos/load`, kept)
  mockApi('get', `${BASE}/layers/cuartel_bomberos/features`, {
    features: [
      {
        id: 'f-1',
        properties: { name: 'Cuartel <b>Noetinger</b>', phone: '03472 470000' },
        geometry: { type: 'Point', coordinates: [-61.5, -31.5] },
      },
    ],
    truncated: true,
  })
  await frame()

  await choose(user, FIRE_STATIONS.title)

  expect(
    await screen.findByText(
      t('maps.layer.stale', { name: FIRE_STATIONS.title, date: formatDateTime(FETCHED) }),
    ),
  ).toBeInTheDocument()
  expect(
    screen.getByText(
      t('maps.layer.failed', { name: FIRE_STATIONS.title, reason: t('maps.errors.too_large') }),
    ),
  ).toBeInTheDocument()
  expect(
    screen.getByText(t('maps.layer.truncated', { name: FIRE_STATIONS.title })),
  ).toBeInTheDocument()

  // What is kept is still drawn, and a feature tells its properties as the source wrote them.
  const station = 'Cuartel <b>Noetinger</b>'
  await user.click(await mark(t('maps.popup.mark', { layer: FIRE_STATIONS.title, name: station })))
  const lines = [...document.querySelectorAll('.leaflet-popup-content > div > *')]
  expect(lines.map((line) => line.textContent)).toEqual([
    FIRE_STATIONS.title,
    t('maps.popup.property', { label: t('maps.properties.name'), value: station }),
    t('maps.popup.property', { label: t('maps.properties.phone'), value: '03472 470000' }),
    t('maps.popup.source'),
  ])
  expect(within(await frame()).getByText(new RegExp(t('maps.attribution')))).toBeInTheDocument()
})

it('says why a layer could not be asked for, and names a property it has no label for', async () => {
  const ready: LayerState = { ...FIRE_STATIONS, status: 'ready', fetched_at: FETCHED }
  const { user } = renderMaps([WATER, BURNT, ready])
  mockApiError('post', `${BASE}/layers/cursos_agua/load`, 404, 'not_found')
  mockApi('post', `${BASE}/layers/cuartel_bomberos/load`, ready)
  mockApi('get', `${BASE}/layers/cuartel_bomberos/features`, {
    features: [
      {
        id: 'f-1',
        properties: { opening_hours: '24 h' },
        geometry: { type: 'Point', coordinates: [-61.5, -31.5] },
      },
    ],
    truncated: false,
  })
  await frame()

  await choose(user, WATER.title)
  expect(await screen.findByRole('alert')).toHaveTextContent(t('errors.not_found'))

  await choose(user, FIRE_STATIONS.title)
  await user.click(
    await mark(t('maps.popup.mark', { layer: FIRE_STATIONS.title, name: FIRE_STATIONS.title })),
  )
  const lines = [...document.querySelectorAll('.leaflet-popup-content > div > *')]
  expect(lines.map((line) => line.textContent)).toEqual([
    FIRE_STATIONS.title,
    t('maps.popup.property', { label: 'Opening hours', value: '24 h' }),
    t('maps.popup.source'),
  ])
})

it('draws lines and areas in the colour of their chip, and a failure without a reason', async () => {
  const water: LayerState = { ...WATER, status: 'ready', fetched_at: FETCHED }
  const burnt: LayerState = { ...BURNT, status: 'failed', error_code: null }
  const { user } = renderMaps([water, burnt, FIRE_STATIONS])
  mockApi('post', `${BASE}/layers/cursos_agua/load`, water)
  mockApi('post', `${BASE}/layers/area_quemada_2025/load`, burnt)
  mockApi('post', `${BASE}/layers/cuartel_bomberos/load`, FIRE_STATIONS)
  mockApi('get', `${BASE}/layers/cursos_agua/features`, {
    features: [
      {
        id: 'w-1',
        properties: { name: 'Arroyo' },
        geometry: { type: 'LineString', coordinates: [[-61.9, -31.9], [-61.1, -31.1]] },
      },
      {
        id: 'w-2',
        properties: {},
        geometry: { type: 'Polygon', coordinates: [square(-61.8, -31.8, 0.2)] },
      },
    ],
    truncated: false,
  })
  const map = await frame()

  await choose(user, BURNT.title)
  await choose(user, WATER.title)
  await choose(user, FIRE_STATIONS.title)

  expect(
    await screen.findByText(
      t('maps.layer.failed', { name: BURNT.title, reason: t('maps.errors.unknown') }),
    ),
  ).toBeInTheDocument()
  // Burnt areas came first: water takes the second colour, and keeps it when they go.
  await waitFor(() => expect(map.querySelectorAll('path.leaflet-interactive')).toHaveLength(2))
  const strokes = () =>
    [...map.querySelectorAll('path.leaflet-interactive')].map((path) => path.getAttribute('stroke'))
  expect(strokes()).toEqual([LAYER_COLOURS[1], LAYER_COLOURS[1]])
  await user.click(chip(BURNT.title)!)
  expect(strokes()).toEqual([LAYER_COLOURS[1], LAYER_COLOURS[1]])
  // A layer the server has nothing of (facilities never imported) is empty.
  expect(screen.getByText(t('maps.layer.empty', { name: FIRE_STATIONS.title }))).toBeInTheDocument()
})

it('opens a mark from the keyboard', async () => {
  const ready: LayerState = { ...FIRE_STATIONS, status: 'ready', fetched_at: FETCHED }
  const { user } = renderMaps([WATER, BURNT, ready])
  mockApi('post', `${BASE}/layers/cuartel_bomberos/load`, ready)
  mockApi('get', `${BASE}/layers/cuartel_bomberos/features`, {
    features: [
      { id: 'f-1', properties: {}, geometry: { type: 'Point', coordinates: [-61.5, -31.5] } },
    ],
    truncated: false,
  })
  await frame()
  await choose(user, FIRE_STATIONS.title)
  const station = await mark(
    t('maps.popup.mark', { layer: FIRE_STATIONS.title, name: FIRE_STATIONS.title }),
  )

  station.focus()
  await user.keyboard('a')
  expect(document.querySelector('.leaflet-popup-content')).toBeNull()
  await user.keyboard('{Enter}')
  expect(document.querySelector('.leaflet-popup-content')).toHaveTextContent(t('maps.popup.source'))
})

it('uses the municipality background when it is not among those offered', async () => {
  renderMaps(LAYERS, [])
  await frame()
  await waitFor(() =>
    expect(document.querySelector('.leaflet-tile-pane img')?.getAttribute('src')).toMatch(
      /^https:\/\/tile\.openstreetmap\.org\//,
    ),
  )
})

it('says when what the map needs cannot be read', async () => {
  mockApiError('get', `${BASE}/layers`, 404, 'not_found')
  mockApi('get', `${BASE}/backgrounds`, [STANDARD])
  renderApp(<MapsPage />, { me: makeMe({ dashboards: { maps: 'viewer' } }) })
  expect(await screen.findByRole('alert')).toHaveTextContent(t('errors.not_found'))
  expect(screen.queryByRole('region', { name: t('maps.label') })).toBeNull()
})

it('the picture is taken of the map of this municipality', async () => {
  URL.createObjectURL = vi.fn(() => 'blob:capture')
  URL.revokeObjectURL = vi.fn()
  const { user } = renderMaps()
  await frame()

  await user.click(screen.getByRole('button', { name: t('maps.capture.button') }))

  await waitFor(() => expect(capture).toHaveBeenCalledTimes(1))
  const [map, options] = vi.mocked(capture).mock.calls[0]
  expect(map.getContainer()).toBe(document.querySelector('.leaflet-container'))
  expect(options).toMatchObject({ title: '', municipality: 'Noetinger', withBackground: true })
})
