import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import CommunicationRoutes from './routes'
import { MAYOR, MUNICIPALITY, SUMMARY } from './testData'
import { weeksBetween } from './weeks'

const API = '/dashboards/communication'
const label = (key: string, options = {}) => t(`communication.${key}`, options)

function open(path = '', level: AccessLevel = 'editor') {
  renderApp(
    <Routes>
      <Route path="/d/communication/*" element={<CommunicationRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { communication: level } }), route: `/d/communication${path}` },
  )
  return userEvent.setup()
}

// Summary

it('renders the summary with the weekly posts by account and who went quiet', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  const user = open()

  const mayor = await screen.findByRole('region', { name: MAYOR.label })
  expect(screen.getByText(label('summary.silent', { count: 13 }))).toBeInTheDocument()
  expect(screen.queryByText(label('summary.silent', { count: 3 }))).not.toBeInTheDocument()
  await user.click(within(mayor).getByRole('button', { name: t('app.chart.showTable') }))
  expect(within(mayor).getByRole('row', { name: '09/11/2026 1' })).toBeVisible()
  // A week with no posts is still a week.
  expect(within(mayor).getByRole('row', { name: '16/11/2026 0' })).toBeVisible()
})

it('an account that never posted is flagged', async () => {
  mockApi('get', `${API}/summary`, {
    ...SUMMARY,
    weekly: [],
    accounts: [{ ...SUMMARY.accounts[0], last_post_on: null, days_since: null }],
  })
  open()
  expect(await screen.findByText(label('summary.silentNever'))).toBeInTheDocument()
  expect(screen.getByText(label('summary.neverPosted'))).toBeInTheDocument()
})

it('a year is chosen', async () => {
  const requests = mockApi('get', `${API}/summary`, SUMMARY)
  const user = open()
  await user.selectOptions(await screen.findByRole('combobox', { name: t('app.year') }), '2025')
  await waitFor(() =>
    expect(requests.map((request) => request.url.searchParams.get('year'))).toContain('2025'),
  )
})

it('shows the empty state when there are no accounts yet and links to the parameters', async () => {
  mockApi('get', `${API}/summary`, { year: 2026, weekly: [], monthly: [], accounts: [] })
  open('', 'admin')
  expect(await screen.findByText(label('summary.empty'))).toBeInTheDocument()
  expect(screen.getByRole('link', { name: label('summary.goToParameters') })).toHaveAttribute(
    'href',
    '/d/communication/parameters',
  )
})

it('without accounts, an editor is not sent to the parameters', async () => {
  mockApi('get', `${API}/summary`, { year: 2026, weekly: [], monthly: [], accounts: [] })
  open()
  expect(await screen.findByText(label('summary.empty'))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('summary.goToParameters') })).not.toBeInTheDocument()
})

it('shows the error alert when the summary fails', async () => {
  mockApiError('get', `${API}/summary`, 500, 'boom')
  open()
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('counts the weeks between two Mondays, both included', () => {
  expect(weeksBetween('2026-11-02', '2026-11-16')).toEqual(['2026-11-02', '2026-11-09', '2026-11-16'])
  expect(weeksBetween('2026-11-02', '2026-11-02')).toEqual(['2026-11-02'])
})

// Parameters

it('the parameters page adds an account and shows the server error on a duplicate', async () => {
  mockApi('get', `${API}/accounts`, [MUNICIPALITY, MAYOR])
  const posted = mockApi('post', `${API}/accounts`, MAYOR, 201)
  const user = open('/parameters', 'admin')

  await user.type(await screen.findByRole('textbox', { name: label('parameters.label') }), ' TikTok del municipio ')
  await user.click(screen.getByRole('button', { name: label('parameters.add') }))
  await waitFor(() =>
    expect(posted.map((request) => request.body)).toEqual([
      { label: 'TikTok del municipio', network: 'instagram', kind: 'municipality', active: true },
    ]),
  )

  mockApiError('post', `${API}/accounts`, 409, 'conflict')
  await user.type(screen.getByRole('textbox', { name: label('parameters.label') }), 'Otra')
  await user.click(screen.getByRole('button', { name: label('parameters.add') }))
  expect(await screen.findByText(t('errors.conflict'))).toBeInTheDocument()
})

it('the network and the owner of a new account are chosen', async () => {
  mockApi('get', `${API}/accounts`, [])
  const posted = mockApi('post', `${API}/accounts`, MAYOR, 201)
  const user = open('/parameters', 'admin')

  expect(await screen.findByText(label('parameters.none'))).toBeInTheDocument()
  await user.type(screen.getByRole('textbox', { name: label('parameters.label') }), 'Canal')
  await user.selectOptions(screen.getByRole('combobox', { name: label('parameters.network') }), label('networks.youtube'))
  await user.selectOptions(screen.getByRole('combobox', { name: label('parameters.kind') }), label('kinds.mayor'))
  await user.click(screen.getByRole('button', { name: label('parameters.add') }))
  await waitFor(() =>
    expect(posted.map((request) => request.body)).toEqual([
      { label: 'Canal', network: 'youtube', kind: 'mayor', active: true },
    ]),
  )
})

it('an account is made inactive and one with no posts is deleted after confirming', async () => {
  mockApi('get', `${API}/accounts`, [MUNICIPALITY, MAYOR])
  const put = mockApi('put', `${API}/accounts/ac-1`, MUNICIPALITY)
  const deleted = mockApi('delete', `${API}/accounts/ac-2`, null, 204)
  const user = open('/parameters', 'admin')

  await user.click(await screen.findByRole('switch', { name: label('parameters.activeOf', { name: MUNICIPALITY.label }) }))
  await waitFor(() =>
    expect(put.map((request) => request.body)).toEqual([
      { network: 'instagram', kind: 'municipality', label: MUNICIPALITY.label, active: false },
    ]),
  )
  const rows = screen.getAllByRole('row')
  // The account with posts cannot be deleted, only left inactive.
  expect(within(rows[1]).getByRole('button', { name: t('app.delete') })).toBeDisabled()
  await user.click(within(rows[2]).getByRole('button', { name: t('app.delete') }))
  await answerConfirm(user, true, label('parameters.deleteTitle'))
  await waitFor(() => expect(deleted).toHaveLength(1))
})

it('cancelling the confirmation keeps the account', async () => {
  mockApi('get', `${API}/accounts`, [MAYOR])
  const deleted = mockApi('delete', `${API}/accounts/ac-2`, null, 204)
  const user = open('/parameters', 'admin')
  await user.click(await screen.findByRole('button', { name: t('app.delete') }))
  await answerConfirm(user, false, label('parameters.deleteTitle'))
  expect(deleted).toHaveLength(0)
})

it('reports accounts that cannot be loaded', async () => {
  mockApiError('get', `${API}/accounts`, 500, 'boom')
  open('/parameters', 'admin')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

// Sections

it.each([
  ['viewer', ['summary', 'posts', 'achievements']],
  ['editor', ['summary', 'posts', 'achievements', 'load']],
  ['admin', ['summary', 'posts', 'achievements', 'load', 'parameters']],
] as const)('a %s has its sections and no others', async (level, sections) => {
  mockApi('get', `${API}/summary`, SUMMARY)
  open('/nowhere', level)
  await waitFor(() =>
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual(
      sections.map((key) => (key === 'load' ? t('imports.tab') : label(`tabs.${key}`))),
    ),
  )
  await screen.findByRole('region', { name: MAYOR.label })
})

it('a viewer who types the address of the parameters is not let in', async () => {
  mockApi('get', `${API}/accounts`, [MUNICIPALITY])
  open('/parameters', 'viewer')
  expect(screen.queryByRole('textbox', { name: label('parameters.label') })).not.toBeInTheDocument()
  await waitFor(() => expect(screen.queryByText(label('parameters.accounts'))).not.toBeInTheDocument())
})

it('goes from one section to another', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  mockApi('get', `${API}/accounts`, [])
  const user = open('', 'admin')
  await user.click(await screen.findByRole('tab', { name: label('tabs.parameters') }))
  expect(await screen.findByText(label('parameters.none'))).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: label('tabs.summary') }))
  expect(await screen.findByRole('region', { name: MAYOR.label })).toBeInTheDocument()
})

it('an account without posts says so in its chart', async () => {
  mockApi('get', `${API}/summary`, {
    ...SUMMARY,
    accounts: [
      ...SUMMARY.accounts,
      { ...SUMMARY.accounts[0], account_id: 'ac-3', label: 'Canal nuevo', last_post_on: null, days_since: null },
    ],
  })
  open()
  const chart = within(await screen.findByRole('region', { name: 'Canal nuevo' }))
  expect(chart.getByText(t('app.chart.noData'))).toBeInTheDocument()
})

it('pressing Enter in the new account form with only spaces sends nothing', async () => {
  mockApi('get', `${API}/accounts`, [])
  const posted = mockApi('post', `${API}/accounts`, MAYOR, 201)
  const user = open('/parameters', 'admin')
  await user.type(await screen.findByRole('textbox', { name: label('parameters.label') }), '   {Enter}')
  expect(posted).toHaveLength(0)
})
