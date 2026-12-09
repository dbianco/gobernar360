import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import { mapFrame } from '../../platform/geo/testData'
import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { BASE } from './api'
import { MapsPage } from './MapsPage'
import { CENTRO, CYCLING, LAYERS, makeViewOut, MINE, NORTE, SHARED, STANDARD } from './testData'
import type { ViewSummary } from './types'

function renderMaps(views: ViewSummary[] = [MINE, SHARED], level: 'viewer' | 'admin' = 'viewer') {
  mockApi('get', '/zones', [CENTRO, NORTE])
  mockApi('get', `${BASE}/backgrounds`, [STANDARD, CYCLING])
  mockApi('get', `${BASE}/layers`, LAYERS)
  const listed = mockApi('get', `${BASE}/views`, views)
  renderApp(<MapsPage />, { me: makeMe({ dashboards: { maps: level } }) })
  return { user: userEvent.setup(), listed }
}

async function openMenu(user: ReturnType<typeof userEvent.setup>) {
  await mapFrame(t('maps.label'))
  await user.click(screen.getByRole('button', { name: t('maps.views.menu') }))
}

it('saving captures background, zones, layers, centre and zoom', async () => {
  const { user } = renderMaps([])
  const saved = mockApi('post', `${BASE}/views`, makeViewOut(), 201)
  await mapFrame(t('maps.label'))
  await user.click(screen.getByRole('textbox', { name: t('maps.picker.label') }))
  await user.click(screen.getByRole('option', { name: t('settings.map.backgrounds.cyclosm.name') }))
  mockApi('post', `${BASE}/layers/cursos_agua/load`, LAYERS[0])
  await user.click(screen.getByRole('textbox', { name: t('maps.picker.label') }))
  await user.click(screen.getByRole('option', { name: LAYERS[0].title }))
  await user.keyboard('{Escape}')

  await user.click(screen.getByRole('button', { name: t('maps.views.menu') }))
  expect(await screen.findByText(t('maps.views.empty'))).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: t('maps.views.save') }))
  const form = await screen.findByRole('dialog', { name: t('maps.views.save') })
  await user.type(within(form).getByRole('textbox', { name: t('maps.views.name') }), 'Mi mapa')
  await user.click(within(form).getByRole('switch', { name: t('maps.views.share') }))
  await user.click(within(form).getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(saved).toHaveLength(1))
  const body = saved[0].body as {
    name: string
    shared: boolean
    state: { center: number[]; zoom: number } & Record<string, unknown>
  }
  expect(body.name).toBe('Mi mapa')
  expect(body.shared).toBe(true)
  expect(body.state).toMatchObject({
    version: 1,
    background: 'cyclosm',
    zone_ids: [CENTRO.id, NORTE.id],
    layers: ['cursos_agua'],
  })
  expect(body.state.center).toHaveLength(2)
  expect(body.state.center.every(Number.isFinite)).toBe(true)
  expect(Number.isInteger(body.state.zoom)).toBe(true)
})

it('shows the limit error when saving is refused', async () => {
  const { user } = renderMaps([])
  mockApiError('post', `${BASE}/views`, 422, 'map_views_limit')
  await openMenu(user)
  await user.click(screen.getByRole('button', { name: t('maps.views.save') }))
  const form = await screen.findByRole('dialog', { name: t('maps.views.save') })
  await user.type(within(form).getByRole('textbox', { name: t('maps.views.name') }), 'Otra')
  await user.click(within(form).getByRole('button', { name: t('app.save') }))
  expect(await within(form).findByRole('alert')).toHaveTextContent(t('errors.map_views_limit'))
})

it('only the owner sees rename, share and delete', async () => {
  const { user } = renderMaps()
  await openMenu(user)

  expect(await screen.findByText(MINE.name)).toBeInTheDocument()
  // The owner's name goes with a view somebody else shared.
  expect(screen.getByText(t('maps.views.by', { owner: SHARED.owner_name }))).toBeInTheDocument()
  expect(screen.getByRole('button', { name: t('maps.views.rename', { name: MINE.name }) })).toBeInTheDocument()
  expect(screen.getByRole('switch', { name: t('maps.views.shareNamed', { name: MINE.name }) })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: t('maps.views.remove', { name: MINE.name }) })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: t('maps.views.rename', { name: SHARED.name }) })).toBeNull()
  expect(screen.queryByRole('switch', { name: t('maps.views.shareNamed', { name: SHARED.name }) })).toBeNull()
  expect(screen.queryByRole('button', { name: t('maps.views.remove', { name: SHARED.name }) })).toBeNull()
  // Anyone can copy the link of what they see.
  expect(screen.getByRole('button', { name: t('maps.views.copy', { name: SHARED.name }) })).toBeInTheDocument()
})

it('a maps administrator can delete a shared view', async () => {
  const { user } = renderMaps([SHARED], 'admin')
  const removed = mockApi('delete', `${BASE}/views/${SHARED.id}`, null, 204)
  await openMenu(user)

  expect(screen.queryByRole('button', { name: t('maps.views.rename', { name: SHARED.name }) })).toBeNull()
  await user.click(await screen.findByRole('button', { name: t('maps.views.remove', { name: SHARED.name }) }))
  await answerConfirm(user, true)
  await waitFor(() => expect(removed).toHaveLength(1))
})

it('renames, shares and deletes after asking', async () => {
  const { user, listed } = renderMaps()
  const patched = mockApi('patch', `${BASE}/views/${MINE.id}`, MINE)
  const removed = mockApi('delete', `${BASE}/views/${MINE.id}`, null, 204)
  await openMenu(user)

  await user.click(await screen.findByRole('switch', { name: t('maps.views.shareNamed', { name: MINE.name }) }))
  await waitFor(() => expect(patched).toHaveLength(1))
  expect(patched[0].body).toEqual({ shared: true })

  await user.click(screen.getByRole('button', { name: t('maps.views.rename', { name: MINE.name }) }))
  const form = await screen.findByRole('dialog', { name: t('maps.views.renameTitle') })
  const name = within(form).getByRole('textbox', { name: t('maps.views.name') })
  await user.clear(name)
  await user.type(name, 'Nuevo nombre')
  await user.click(within(form).getByRole('button', { name: t('app.save') }))
  await waitFor(() => expect(patched).toHaveLength(2))
  expect(patched[1].body).toEqual({ name: 'Nuevo nombre' })
  // The lists are asked for again after a change.
  await waitFor(() => expect(listed.length).toBeGreaterThan(1))

  await waitFor(() => expect(screen.queryByRole('dialog', { name: t('maps.views.renameTitle') })).toBeNull())
  await user.click(await screen.findByRole('button', { name: t('maps.views.remove', { name: MINE.name }) }))
  await answerConfirm(user, false)
  expect(removed).toHaveLength(0)
  // Answering the question is a click away from the list, which closes.
  await user.click(screen.getByRole('button', { name: t('maps.views.menu') }))
  await user.click(await screen.findByRole('button', { name: t('maps.views.remove', { name: MINE.name }) }))
  await answerConfirm(user, true)
  await waitFor(() => expect(removed).toHaveLength(1))
})

it('copy link copies the address', async () => {
  const { user } = renderMaps()
  await openMenu(user)

  await user.click(await screen.findByRole('button', { name: t('maps.views.copy', { name: SHARED.name }) }))

  expect(await navigator.clipboard.readText()).toBe(`${location.origin}/d/maps/v/${SHARED.id}`)
  expect(await screen.findByText(t('maps.views.copied'))).toBeInTheDocument()
})

it('without a clipboard the address is shown to be copied by hand', async () => {
  const { user } = renderMaps()
  vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('denied'))
  await openMenu(user)

  await user.click(await screen.findByRole('button', { name: t('maps.views.copy', { name: SHARED.name }) }))

  const link = `${location.origin}/d/maps/v/${SHARED.id}`
  expect(await screen.findByText(t('maps.views.copyFailed', { link }))).toBeInTheDocument()
})

it('a view opens from the list, which closes', async () => {
  const { user } = renderMaps()
  await openMenu(user)

  await user.click(await screen.findByRole('button', { name: t('maps.views.open', { name: MINE.name }) }))

  await waitFor(() => expect(screen.queryByText(MINE.name)).toBeNull())
})
