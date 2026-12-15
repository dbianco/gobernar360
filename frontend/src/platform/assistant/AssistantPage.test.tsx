import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { AssistantPage } from './AssistantPage'
import type { Report } from './types'

const READY: Report = {
  state: 'ready',
  day: '2026-12-15',
  diagnosis: 'La producción sube.\n- Mirar los trámites\n- Revisar la meta',
  generated_at: '2026-12-15T12:30:00Z',
  regenerations_left: 2,
  regenerations_cap: 3,
  outdated: false,
  dashboards: ['economic'],
  error: '',
}

const label = (key: string, options = {}) => t(`assistant.report.${key}`, options)

function renderPage(report: Partial<Report> = {}) {
  mockApi('get', '/assistant/report', { ...READY, ...report })
  mockApi('get', '/assistant/conversations', [])
  renderApp(<AssistantPage />, { me: makeMe({ dashboards: { economic: 'viewer' } }) })
  return userEvent.setup()
}

it('shows the day, when it was made, what is left and where the data goes', async () => {
  renderPage()

  expect(await screen.findByText(label('title', { date: '15/12/2026' }))).toBeInTheDocument()
  // 12:30 UTC is 09:30 in Argentina.
  expect(
    screen.getByText(label('meta', { time: '09:30', left: 2, total: 3 })),
  ).toBeInTheDocument()
  expect(screen.getByText('La producción sube.')).toBeInTheDocument()
  expect(screen.getAllByRole('listitem')).toHaveLength(2)
  expect(screen.getByText(label('notice'))).toBeInTheDocument()
})

it('regenerates, and shows that it is being made until the polled report is ready', async () => {
  // What the API answers changes when somebody asks for a new report, then once it is made.
  let current: Report = READY
  mockApi('get', '/assistant/report', () => current)
  mockApi('get', '/assistant/conversations', [])
  renderApp(<AssistantPage />, { me: makeMe({ dashboards: { economic: 'viewer' } }) })
  const user = userEvent.setup()
  const posts = mockApi('post', '/assistant/report/regenerate', () => {
    current = { ...READY, state: 'generating' }
    return current
  })

  await user.click(await screen.findByRole('button', { name: label('regenerate') }))

  expect(await screen.findByText(label('generating'))).toBeInTheDocument()
  expect(posts).toHaveLength(1)
  expect(screen.getByRole('button', { name: label('regenerate') })).toBeDisabled()
  current = { ...READY, diagnosis: 'Ahora sí.', regenerations_left: 1 }
  // The page asks again every two seconds while it is being made.
  expect(await screen.findByText('Ahora sí.', {}, { timeout: 5000 })).toBeInTheDocument()
  expect(screen.queryByText(label('generating'))).not.toBeInTheDocument()
}, 10_000)

it('cannot regenerate with none left, and says why', async () => {
  const user = renderPage({ regenerations_left: 0 })

  const button = await screen.findByRole('button', { name: label('regenerate') })
  expect(button).toBeDisabled()
  await user.hover(button.parentElement!)
  expect(await screen.findByText(label('regenerateWhy.none'))).toBeInTheDocument()
})

it('warns that the report is older than the municipality prompt', async () => {
  renderPage({ outdated: true })

  expect(await screen.findByText(label('outdated.title'))).toBeInTheDocument()
  expect(screen.getByText(label('outdated.text'))).toBeInTheDocument()
})

it('offers to make the first report of the day', async () => {
  const user = renderPage({ state: 'none', diagnosis: '', generated_at: null })
  const posts = mockApi('post', '/assistant/report', { ...READY, state: 'generating' })

  await user.click(await screen.findByRole('button', { name: label('generate') }))

  await waitFor(() => expect(posts).toHaveLength(1))
  expect(screen.queryByRole('button', { name: label('regenerate') })).not.toBeInTheDocument()
})

it('has nothing to analyse for a member without dashboards', async () => {
  renderPage({ state: 'none', dashboards: [], diagnosis: '', generated_at: null })

  expect(await screen.findByText(label('noDashboards'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('generate') })).not.toBeInTheDocument()
})

it('says why a report failed and lets it be tried again', async () => {
  const user = renderPage({ state: 'failed', error: 'limit', diagnosis: '', generated_at: null })
  const posts = mockApi('post', '/assistant/report', { ...READY, state: 'generating' })

  expect(await screen.findByText(label('failed.title'))).toBeInTheDocument()
  expect(screen.getByText(label('failed.limit'))).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: label('failed.retry') }))

  await waitFor(() => expect(posts).toHaveLength(1))
})

it('falls back to a general text for a reason it does not know', async () => {
  renderPage({ state: 'failed', error: 'new_reason', diagnosis: '', generated_at: null })

  expect(await screen.findByText(label('failed.generic'))).toBeInTheDocument()
})

it('shows the error of an action that was refused', async () => {
  const user = renderPage()
  mockApiError('post', '/assistant/report/regenerate', 429, 'assistant_limit')

  await user.click(await screen.findByRole('button', { name: label('regenerate') }))

  expect(await screen.findByText(t('errors.assistant_limit'))).toBeInTheDocument()
})

it('shows the error when the report cannot be read', async () => {
  mockApiError('get', '/assistant/report', 403, 'assistant_unavailable')
  renderApp(<AssistantPage />, { me: makeMe({ dashboards: { economic: 'viewer' } }) })

  expect(await screen.findByText(t('errors.assistant_unavailable'))).toBeInTheDocument()
})
