import { screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'

import { makeEvolution, makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { OverviewPage } from '../overview/OverviewPage'
import { PLAN } from './testData'
import { BASE } from './testRender'

const title = t('projects.plan.title')
const PROGRESS = makeEvolution('projects.plan_progress', 52, 'percent')

function home(indicators: unknown[]) {
  mockApi('get', '/overview', [{ dashboard_key: 'projects', indicators, status: [] }])
  renderApp(<OverviewPage />, { me: makeMe() })
}

it('the home page says how the plan is going, in all and by axis', async () => {
  const requests = mockApi('get', `${BASE}/plan`, PLAN)
  home([makeEvolution('projects.active', 9), PROGRESS])

  const block = within(await screen.findByRole('region', { name: title }))
  expect(block.getByText(PLAN.term.name)).toBeInTheDocument()
  expect(document.querySelector('[data-indicator="projects.plan_progress"]')).toHaveTextContent(
    '52 %',
  )
  expect(
    block.getByRole('button', { name: t('indicators.open', { name: t('projects.plan.total') }) }),
  ).toBeInTheDocument()
  expect(block.getByText('Ciudad inclusiva').parentElement).toHaveTextContent('52 %')
  expect(block.getByText('Ciudad segura').parentElement).toHaveTextContent(
    t('projects.plan.unmeasured'),
  )
  expect(block.getByRole('link', { name: t('projects.plan.see') })).toHaveAttribute(
    'href',
    '/d/projects/plan',
  )
  expect(block.getByRole('link', { name: 'Ciudad segura' })).toHaveAttribute(
    'href',
    '/d/projects/plan#a-2',
  )
  // The most recent one, whatever term was being looked at.
  expect(requests[0].url.search).toBe('')
})

it('says nothing of a plan that nothing measures yet', async () => {
  const requests = mockApi('get', `${BASE}/plan`, PLAN)
  home([makeEvolution('projects.active', 9)])
  await screen.findByRole('link', { name: new RegExp(t('projects.title')) })
  expect(screen.queryByRole('region', { name: title })).not.toBeInTheDocument()
  expect(requests).toHaveLength(0)
})

it('the rest of the home page is there without it', async () => {
  const requests = mockApiError('get', `${BASE}/plan`, 500, 'boom')
  home([PROGRESS])
  await waitFor(() => expect(requests.length).toBeGreaterThan(0))
  expect(screen.getByRole('link', { name: new RegExp(t('projects.title')) })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: title })).not.toBeInTheDocument()
})
