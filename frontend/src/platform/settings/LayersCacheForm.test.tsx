import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { http, HttpResponse } from 'msw'

import { mockApi, mockApiError, server } from '../../test/server'
import { LayersCacheForm } from './LayersCacheForm'

const label = (key: string, options = {}) => t(`settings.layers.${key}`, options)

interface Layer {
  key: string
  title: string
  feature_count: number
  bytes: number
  fetched_at: string | null
  expires_at: string | null
  last_used_at: string | null
  status: string
}

const layer = (key: string, overrides: Partial<Layer> = {}): Layer => ({
  key,
  title: `Layer ${key}`,
  feature_count: 120,
  bytes: 1_048_576,
  fetched_at: '2026-11-01T12:00:00Z',
  expires_at: '2026-12-01T12:00:00Z',
  last_used_at: '2026-11-20T12:00:00Z',
  status: 'ready',
  ...overrides,
})

const SCHOOLS = layer('schools', { title: 'Schools', bytes: 5_242_880 })
const HEALTH = layer('health', { title: 'Health centres', bytes: 7_654_321, feature_count: 1500 })

async function renderForm(layers: Layer[] = [SCHOOLS, HEALTH], limit: number | null = 50) {
  let current = layers
  let currentLimit = limit
  const total = () => current.reduce((sum, item) => sum + item.bytes, 0)
  mockApi('get', '/dashboards/maps/cache', () => ({
    total_bytes: total(),
    limit_mb: currentLimit,
    layers: current,
  }))
  const deleted: string[] = []
  let clearedCount = 0
  server.use(
    http.delete('*/api/dashboards/maps/cache/:key', ({ params }) => {
      deleted.push(String(params.key))
      current = current.filter((item) => item.key !== params.key)
      return new HttpResponse(null, { status: 204 })
    }),
    http.delete('*/api/dashboards/maps/cache', () => {
      clearedCount += 1
      current = []
      return new HttpResponse(null, { status: 204 })
    }),
  )
  const saved = mockApi('put', '/admin/settings/map-layers', (request) => {
    currentLimit = (request.body as { map_cache_limit_mb: number | null }).map_cache_limit_mb
    return {} as never
  })
  renderApp(<LayersCacheForm />, { me: makeMe({ isAdmin: true, dashboards: { maps: 'admin' } }) })
  await screen.findByRole('heading', { name: label('title') })
  return { user: userEvent.setup(), deleted, cleared: () => clearedCount, saved }
}

const limitField = () => screen.getByRole('textbox', { name: label('limit') })

it('shows total and per-layer size', async () => {
  await renderForm()

  expect(await screen.findByText(label('total', { size: '12,3' }))).toBeInTheDocument()
  const row = screen.getByRole('row', { name: new RegExp('Schools') })
  expect(within(row).getByText(label('size', { size: '5' }))).toBeInTheDocument()
  expect(within(row).getByText('01/11/2026')).toBeInTheDocument()
  expect(within(row).getByText('01/12/2026')).toBeInTheDocument()
  expect(within(row).getByText('20/11/2026')).toBeInTheDocument()
  expect(within(row).getByText(label('statuses.ready'))).toBeInTheDocument()
  expect(limitField()).toHaveValue('50')
})

it('says so when no layer is stored', async () => {
  await renderForm([], null)

  expect(await screen.findByText(label('empty'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('deleteAll') })).toBeNull()
})

it('deleting one layer asks to confirm and refreshes', async () => {
  const { user, deleted } = await renderForm()
  await screen.findByText('Schools')

  await user.click(screen.getByRole('button', { name: label('deleteNamed', { name: 'Schools' }) }))
  const question = await answerConfirm(user, true)

  expect(question).toContain('Schools')
  await waitFor(() => expect(screen.queryByText('Schools')).toBeNull())
  expect(deleted).toEqual(['schools'])
  expect(screen.getByText('Health centres')).toBeInTheDocument()
})

it('keeps the layer when the confirmation is cancelled', async () => {
  const { user, deleted } = await renderForm()
  await screen.findByText('Schools')

  await user.click(screen.getByRole('button', { name: label('deleteNamed', { name: 'Schools' }) }))
  await answerConfirm(user, false)

  expect(deleted).toEqual([])
  expect(screen.getByText('Schools')).toBeInTheDocument()
})

it('shows the error when a deletion fails', async () => {
  const { user } = await renderForm()
  await screen.findByText('Schools')
  mockApiError('delete', '/dashboards/maps/cache/schools', 404, 'not_found')

  await user.click(screen.getByRole('button', { name: label('deleteNamed', { name: 'Schools' }) }))
  await answerConfirm(user, true)

  expect(await screen.findByRole('alert')).toBeInTheDocument()
})

it('delete all', async () => {
  const { user, cleared } = await renderForm()
  await screen.findByText('Schools')

  await user.click(screen.getByRole('button', { name: label('deleteAll') }))
  await answerConfirm(user, true)

  expect(await screen.findByText(label('empty'))).toBeInTheDocument()
  expect(cleared()).toBe(1)
})

it('saving and clearing the limit', async () => {
  const { user, saved } = await renderForm()
  await screen.findByText('Schools')

  await user.clear(limitField())
  await user.type(limitField(), '200')
  await user.click(screen.getByRole('button', { name: label('save') }))
  expect(await screen.findByText(t('settings.saved'))).toBeInTheDocument()
  expect(saved[0].body).toEqual({ map_cache_limit_mb: 200 })

  await user.clear(limitField())
  await user.click(screen.getByRole('button', { name: label('save') }))
  await waitFor(() => expect(saved).toHaveLength(2))
  expect(saved[1].body).toEqual({ map_cache_limit_mb: null })
})

it('refuses a limit out of range', async () => {
  const { user, saved } = await renderForm()
  await screen.findByText('Schools')

  await user.clear(limitField())
  await user.type(limitField(), '100001')

  expect(screen.getByText(label('limitInvalid', { max: 100000 }))).toBeInTheDocument()
  expect(screen.getByRole('button', { name: label('save') })).toBeDisabled()
  expect(saved).toHaveLength(0)
})

it('shows the error when the limit cannot be saved', async () => {
  const { user } = await renderForm()
  await screen.findByText('Schools')
  mockApiError('put', '/admin/settings/map-layers', 422, 'validation_error')

  await user.clear(limitField())
  await user.type(limitField(), '10')
  await user.click(screen.getByRole('button', { name: label('save') }))

  expect(await screen.findByRole('alert')).toBeInTheDocument()
})

it('searches and pages once there are more than ten layers', async () => {
  const many = Array.from({ length: 12 }, (_, index) => layer(`k${index}`, { title: `Capa ${index}` }))
  const { user } = await renderForm(many)
  await screen.findByText('Capa 0')

  expect(screen.queryByText('Capa 11')).toBeNull()
  await user.type(screen.getByRole('searchbox'), 'capa 11')
  expect(await screen.findByText('Capa 11')).toBeInTheDocument()
  expect(screen.queryByText('Capa 0')).toBeNull()
})
