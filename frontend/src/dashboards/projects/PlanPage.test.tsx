import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it, vi } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { ObjectivePage } from './ObjectivePage'
import { PlanPage } from './PlanPage'
import { OBJECTIVE, PLAN } from './testData'
import { BASE, mockCatalogs, renderProjects } from './testRender'
import { TermProvider } from './TermProvider'

const label = (key: string, options = {}) => t(`projects.plan.${key}`, options)
const ONE = `${BASE}/objectives/o-1`

function openObjective(level: AccessLevel = 'admin', data = OBJECTIVE) {
  mockApi('get', ONE, data)
  renderProjects(
    <Routes>
      <Route path="/d/projects/plan/:id" element={<ObjectivePage />} />
    </Routes>,
    { level, route: '/d/projects/plan/o-1' },
  )
  return userEvent.setup()
}

// The plan

it('shows each axis and objective with how much of it has been done', async () => {
  const requests = mockApi('get', `${BASE}/plan`, PLAN)
  renderProjects(<PlanPage />, { level: 'viewer' })

  const total = within(await screen.findByRole('region', { name: label('total') }))
  expect(total.getByText('52 %')).toBeInTheDocument()
  expect(total.getByText(new RegExp(label('missing', { count: 1 })))).toBeInTheDocument()
  expect(requests[0].url.searchParams.get('term_id')).toBe('t-1')
  const houses = within(screen.getByRole('article', { name: OBJECTIVE.name }))
  expect(houses.getByText('120 casas.')).toBeInTheDocument()
  expect(
    houses.getByText('3 proyectos · 1 finalizado · 1 retrasado · 2 indicadores'),
  ).toBeInTheDocument()
  expect(houses.getByRole('link', { name: OBJECTIVE.name })).toHaveAttribute(
    'href',
    '/d/projects/plan/o-1',
  )
  const ditches = within(screen.getByRole('article', { name: 'Zanjas' }))
  expect(ditches.getByText('Sin proyectos · sin indicadores')).toBeInTheDocument()
  expect(ditches.getByText(label('unmeasured'))).toBeInTheDocument()
  const safe = within(screen.getByRole('region', { name: 'Ciudad segura' }))
  expect(safe.getByText(label('noObjectives'))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('edit') })).not.toBeInTheDocument()
})

it('whoever administers the municipality is led to publish it', async () => {
  mockCatalogs()
  mockApi('get', `${BASE}/plan`, { ...PLAN, unmeasured: 0, axes: [] })
  renderApp(
    <TermProvider>
      <PlanPage />
    </TermProvider>,
    { me: makeMe({ isAdmin: true, dashboards: { projects: 'admin' } }), route: '/d/projects/plan' },
  )
  expect(await screen.findByText(label('empty'))).toBeInTheDocument()
  expect(screen.getByRole('link', { name: label('publish') })).toHaveAttribute(
    'href',
    '/admin/publication',
  )
  expect(screen.getByRole('link', { name: label('edit') })).toBeInTheDocument()
})

it('whoever administers only the dashboard changes the plan and does not publish', async () => {
  mockApi('get', `${BASE}/plan`, PLAN)
  renderProjects(<PlanPage />, { level: 'admin' })
  expect(await screen.findByRole('link', { name: label('edit') })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('publish') })).not.toBeInTheDocument()
})

it('goes to the axis the home page leads to', async () => {
  mockApi('get', `${BASE}/plan`, PLAN)
  const gone: string[] = []
  const scroll = vi
    .spyOn(HTMLElement.prototype, 'scrollIntoView')
    .mockImplementation(function (this: HTMLElement) {
      gone.push(this.id)
    })
  renderProjects(<PlanPage />, { level: 'viewer', route: '/d/projects/plan#a-2' })
  await screen.findByRole('region', { name: 'Ciudad segura' })
  await waitFor(() => expect(gone).toEqual(['a-2']))
  scroll.mockRestore()
})

it('reports a plan that cannot be loaded', async () => {
  mockApiError('get', `${BASE}/plan`, 500, 'boom')
  renderProjects(<PlanPage />)
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

// An objective

it('shows what each thing adds to the objective', async () => {
  openObjective('viewer')
  const projects = within(await screen.findByRole('table', { name: label('projectsTitle') }))
  const typed = within(projects.getByRole('row', { name: /Mejoras/ }))
  expect(typed.getByText(label('byHand'))).toBeInTheDocument()
  expect(typed.getByText('30 %')).toBeInTheDocument()
  const lots = within(projects.getByRole('row', { name: /Lotes/ }))
  expect(lots.queryByText(label('byHand'))).not.toBeInTheDocument()

  const indicators = within(screen.getByRole('table', { name: label('indicatorsTitle') }))
  expect(indicators.getByRole('row', { name: /Familias/ })).toHaveTextContent(
    'Familias0 familias40 familias120 familias33 %',
  )
  expect(indicators.getByRole('row', { name: /Escrituras/ })).toHaveTextContent(
    'Escrituras——10—',
  )
  const online = indicators.getByRole('row', { name: new RegExp(t('overview.indicators.procedures.online_ratio')) })
  expect(online).toHaveTextContent(t('procedures.title'))
  expect(online).toHaveTextContent('24 %30 %80 %')
  expect(indicators.getByRole('row', { name: label('restricted') + ' — — — —' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: t('app.edit') })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('addMeasure') })).not.toBeInTheDocument()
})

it('says what is missing in one that was just written', async () => {
  openObjective('viewer', {
    ...OBJECTIVE,
    description: '',
    progress: null,
    projects: [],
    indicators: [],
    measures: [],
  })
  for (const key of ['noCommitment', 'unmeasured', 'noProjects', 'noIndicators']) {
    expect(await screen.findByText(label(key))).toBeInTheDocument()
  }
})

it('writes what the municipality commits to', async () => {
  const user = openObjective()
  await user.click(await screen.findByRole('button', { name: t('app.edit') }))
  const dialog = within(await screen.findByRole('dialog'))
  const field = dialog.getByRole('textbox', { name: label('commitment') })
  await user.clear(field)
  await user.type(field, 'Ninguna familia sin casa.')
  await user.type(dialog.getByRole('textbox', { name: label('name') }), '!')
  mockApiError('patch', ONE, 422, 'published_personal_data')
  await user.click(dialog.getByRole('button', { name: t('app.save') }))
  expect(await dialog.findByText(t('errors.published_personal_data'))).toBeInTheDocument()

  const saved = mockApi('patch', ONE, {})
  await user.click(dialog.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(saved[0].body).toEqual({
    name: `${OBJECTIVE.name}!`,
    description: 'Ninguna familia sin casa.',
  })
})

it('adds an indicator of another dashboard that is not there yet', async () => {
  const user = openObjective()
  mockApi('get', `${BASE}/measurable-indicators`, [
    { indicator_key: 'procedures.online_ratio', dashboard_key: 'procedures' },
    { indicator_key: 'procedures.online', dashboard_key: 'procedures' },
    { indicator_key: 'social.deliveries_year', dashboard_key: 'social' },
  ])
  await user.click(await screen.findByRole('button', { name: label('addMeasure') }))
  const dialog = within(await screen.findByRole('dialog'))
  const name = (key: string) => t(`overview.indicators.${key}`)
  await dialog.findByRole('option', { name: name('procedures.online') })
  expect(dialog.queryByRole('option', { name: name('procedures.online_ratio') })).toBeNull()
  await user.selectOptions(dialog.getByLabelText(label('indicator')), 'social.deliveries_year')
  mockApiError('post', `${ONE}/measures`, 409, 'conflict')
  await user.click(dialog.getByRole('button', { name: t('app.add') }))
  expect(await dialog.findByText(t('errors.conflict'))).toBeInTheDocument()

  const added = mockApi('post', `${ONE}/measures`, OBJECTIVE, 201)
  await user.click(dialog.getByRole('button', { name: t('app.add') }))

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(added[0].body).toEqual({ indicator_key: 'social.deliveries_year' })
})

it('leaves both forms without changing anything', async () => {
  const user = openObjective()
  mockApiError('get', `${BASE}/measurable-indicators`, 500, 'boom')
  await user.click(await screen.findByRole('button', { name: label('addMeasure') }))
  const dialog = within(await screen.findByRole('dialog'))
  expect(await dialog.findByText(t('errors.generic'))).toBeInTheDocument()
  await user.click(dialog.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(screen.getByRole('button', { name: t('app.edit') }))
  await user.click(await screen.findByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(screen.getByRole('button', { name: t('app.edit') }))
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('takes an indicator away, and says why when it cannot', async () => {
  const user = openObjective()
  const name = label('removeMeasureNamed', { name: t('overview.indicators.procedures.online_ratio') })
  mockApiError('delete', `${BASE}/measures/me-1`, 403, 'forbidden')
  await user.click(await screen.findByRole('button', { name }))
  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  const removed = mockApi('delete', `${BASE}/measures/me-1`, null, 204)
  await user.click(screen.getByRole('button', { name }))
  await waitFor(() => expect(removed).toHaveLength(1))
  // One of a dashboard they do not see can be taken away too.
  expect(
    screen.getByRole('button', { name: label('removeMeasureNamed', { name: label('restricted') }) }),
  ).toBeInTheDocument()
})

it('reports an objective that is not there', async () => {
  openObjective()
  mockApiError('get', ONE, 404, 'not_found')
  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
})
