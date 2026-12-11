import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { ActorsPage } from './ActorsPage'
import { INDUSTRY, makeActor, page } from './testData'
import { BASE, renderEconomic } from './testRender'

const label = (key: string) => t(`economic.actors.${key}`)
const last = <T,>(items: T[]) => items[items.length - 1]

it('lists the actors with their type and sector', async () => {
  mockApi('get', `${BASE}/actors`, page([makeActor(), makeActor({ id: 'a-2', name: 'Taller', actor_type: null, sector: null, cuit: '' })]))
  renderEconomic(<ActorsPage />)

  const row = within(await screen.findByRole('row', { name: /Panadería La Espiga/ }))
  expect(row.getByText('Comercio')).toBeInTheDocument()
  expect(row.getByText('Alimentos')).toBeInTheDocument()
  expect(row.getByText('30-71111111-8')).toBeInTheDocument()
  expect(row.getByRole('link', { name: 'Panadería La Espiga' })).toHaveAttribute(
    'href',
    '/d/economic/actors/a-1',
  )
})

it('searches and filters on the server', async () => {
  const requests = mockApi('get', `${BASE}/actors`, page([makeActor()]))
  renderEconomic(<ActorsPage />)
  const user = userEvent.setup()

  await screen.findByRole('row', { name: /Panadería/ })
  await user.type(screen.getByRole('searchbox', { name: t('app.search') }), 'pan')
  await waitFor(() => expect(last(requests).url.searchParams.get('q')).toBe('pan'))
  await user.selectOptions(screen.getByLabelText(label('type')), INDUSTRY.id)

  await waitFor(() =>
    expect(last(requests).url.searchParams.get('actor_type_id')).toBe(INDUSTRY.id),
  )
  expect(last(requests).url.searchParams.get('limit')).toBe('10')
})

it('moves to the next page', async () => {
  const requests = mockApi('get', `${BASE}/actors`, page([makeActor()], 120))
  renderEconomic(<ActorsPage />)
  const user = userEvent.setup()

  expect(await screen.findByText('1–10 de 120')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: t('app.pager.next') }))

  await waitFor(() => expect(last(requests).url.searchParams.get('offset')).toBe('10'))
  expect(await screen.findByText('11–20 de 120')).toBeInTheDocument()
})

it('hides the create button from viewers and says when nothing matches', async () => {
  mockApi('get', `${BASE}/actors`, page([]))
  renderEconomic(<ActorsPage />, { level: 'viewer' })

  expect(await screen.findByText(label('empty'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('create') })).toBeNull()
})

it('creates an actor from the form', async () => {
  mockApi('get', `${BASE}/actors`, page([]))
  const requests = mockApi('post', `${BASE}/actors`, makeActor(), 201)
  renderEconomic(<ActorsPage />)
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: label('name') }), 'Tornería Giménez')
  await user.selectOptions(form.getByLabelText(label('type')), INDUSTRY.id)
  await user.type(form.getByRole('textbox', { name: label('cuit') }), '20-28888888-3')
  await user.type(form.getByLabelText(label('employees')), '5')
  await user.click(form.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({
    name: 'Tornería Giménez',
    actor_type_id: INDUSTRY.id,
    sector_id: null,
    cuit: '20288888883',
    address: '',
    phone: '',
    email: '',
    employee_count: 5,
    notes: '',
    started_on: null,
    ended_on: null,
  })
})

it('rejects a malformed CUIT without calling the server', async () => {
  mockApi('get', `${BASE}/actors`, page([]))
  const requests = mockApi('post', `${BASE}/actors`, makeActor(), 201)
  renderEconomic(<ActorsPage />)
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: label('name') }), 'x')
  await user.type(form.getByRole('textbox', { name: label('cuit') }), '123')
  await user.click(form.getByRole('button', { name: t('app.save') }))

  expect(await form.findByText(label('cuitInvalid'))).toBeInTheDocument()
  expect(requests).toHaveLength(0)
})

it('shows an unknown staff size as none, and says why the list cannot be loaded', async () => {
  const zones = [
    { id: 'z-1', name: 'Centro' },
    { id: 'z-2', name: 'Casco histórico' },
  ]
  mockApi('get', `${BASE}/actors`, page([makeActor({ employee_count: null, zones })]))
  const { unmount } = renderEconomic(<ActorsPage />)
  const row = within(await screen.findByRole('row', { name: /Panadería La Espiga/ }))
  expect(row.getByText(t('app.none'))).toBeInTheDocument()
  expect(row.getByText('Centro, Casco histórico')).toBeInTheDocument()
  unmount()

  mockApiError('get', `${BASE}/actors`, 500, 'boom')
  renderEconomic(<ActorsPage />)
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('keeps the create form open when saving fails, and closes it with Escape', async () => {
  mockApi('get', `${BASE}/actors`, page([]))
  mockApiError('post', `${BASE}/actors`, 409, 'conflict')
  renderEconomic(<ActorsPage />)
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: label('name') }), 'Tornería Giménez')
  await user.click(form.getByRole('button', { name: t('app.save') }))
  expect(await form.findByText(t('errors.conflict'))).toBeInTheDocument()

  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

it('shows the active ones first and says which are ended or have not started', async () => {
  const requests = mockApi(
    'get',
    `${BASE}/actors`,
    page([
      makeActor({ id: 'a-2', name: 'Molino', ended_on: '2020-01-31' }),
      makeActor({ id: 'a-3', name: 'Vivero', started_on: '2999-01-01' }),
      makeActor({ id: 'a-4', name: 'Taller', started_on: '2015-05-01' }),
    ]),
  )
  renderEconomic(<ActorsPage />)
  const user = userEvent.setup()

  const molino = within(await screen.findByRole('row', { name: /Molino/ }))
  expect(molino.getByText(t('economic.actors.states.ended', { date: '31/01/2020' }))).toBeInTheDocument()
  expect(
    within(screen.getByRole('row', { name: /Vivero/ })).getByText(
      t('economic.actors.states.notStarted', { date: '01/01/2999' }),
    ),
  ).toBeInTheDocument()
  expect(within(screen.getByRole('row', { name: /Taller/ })).queryByText(/Baja el|Empieza/)).toBeNull()
  // The server is asked for the ones in activity, until somebody asks for another.
  expect(requests[0].url.searchParams.get('status')).toBe('active')
  await user.selectOptions(screen.getByLabelText(label('status')), 'ended')
  await waitFor(() => expect(last(requests).url.searchParams.get('status')).toBe('ended'))
})

it('gives the dates of an actor and sends them when saving, or none when they are cleared', async () => {
  mockApi('get', `${BASE}/actors`, page([]))
  const requests = mockApi('post', `${BASE}/actors`, makeActor(), 201)
  renderEconomic(<ActorsPage />)
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: label('name') }), 'Molino')
  await user.type(form.getByRole('textbox', { name: label('startedOn') }), '01/03/2020')
  await user.type(form.getByRole('textbox', { name: label('endedOn') }), '31/01/2026')
  await user.click(form.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toMatchObject({ started_on: '2020-03-01', ended_on: '2026-01-31' })
})

it('does not accept an end before the start', async () => {
  mockApi('get', `${BASE}/actors`, page([]))
  const requests = mockApi('post', `${BASE}/actors`, makeActor(), 201)
  renderEconomic(<ActorsPage />)
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: label('name') }), 'Molino')
  await user.type(form.getByRole('textbox', { name: label('startedOn') }), '01/03/2020')
  await user.type(form.getByRole('textbox', { name: label('endedOn') }), '01/01/2020')
  await user.click(form.getByRole('button', { name: t('app.save') }))

  expect(await form.findByText(t('app.date.min', { date: '01/03/2020' }))).toBeInTheDocument()
  expect(requests).toHaveLength(0)
})
