import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../App'
import { makeMe, NOETINGER } from '../test/fixtures'
import { renderApp, t } from '../test/render'
import { mockApi, mockApiError } from '../test/server'
import { MAP_SETTINGS } from './settings/testData'
import type { EmailTemplate, MunicipalitySettings } from './settings/types'

const OPERATOR = makeMe({ isOperator: true, municipalities: [] })
const BASE = `/platform/municipalities/${NOETINGER.id}`
const SETTINGS: MunicipalitySettings = {
  notification_emails: ['jefa@noetinger.test'],
  digest_emails: [],
  cidi_enabled: true,
  cidi_staff_enabled: false,
  cidi_residents_enabled: false,
  cidi_sign_in_available: true,
  sso_enabled: false,
  sso_available: true,
  ...MAP_SETTINGS,
}
const RESET: EmailTemplate = {
  key: 'password_reset',
  subject: 'Elegí una contraseña nueva',
  html: '<p>{{link}}</p>',
  customized: true,
  variables: ['name', 'link', 'expires'],
  required: ['link'],
}

function renderPage(options: { me?: ReturnType<typeof makeMe>; id?: string } = {}) {
  mockApi('get', '/platform/municipalities', [{ ...NOETINGER, dashboards: ['projects'] }])
  mockApi('get', `${BASE}/settings`, SETTINGS)
  mockApi('get', `${BASE}/email-templates`, [RESET])
  return renderApp(<App />, {
    me: options.me ?? OPERATOR,
    route: `/platform/municipalities/${options.id ?? NOETINGER.id}/settings`,
  })
}

it('shows the operator the configuration of the municipality, with a way back', async () => {
  renderPage()

  expect(await screen.findByLabelText(t('settings.recipients.label'))).toHaveValue(
    'jefa@noetinger.test',
  )
  expect(screen.getByRole('heading', { name: 'Noetinger' })).toBeInTheDocument()
  expect(
    await screen.findByLabelText(t('settings.templates.subject'), { exact: false }),
  ).toHaveValue(RESET.subject)
  expect(screen.getByRole('link', { name: t('platform.backToMunicipality') })).toHaveAttribute(
    'href',
    `/platform/municipalities/${NOETINGER.id}`,
  )
})

it('saves what the operator changes in that municipality', async () => {
  const settings = mockApi('put', `${BASE}/settings`, { ...SETTINGS, sso_enabled: true })
  const template = mockApi('put', `${BASE}/email-templates/password_reset`, {
    ...RESET,
    subject: 'Elegí una contraseña nueva ya',
  })
  renderPage()
  const user = userEvent.setup()
  const openTab = async (key: string) =>
    user.click(await screen.findByRole('tab', { name: t(`settings.tabs.${key}`) }))

  await openTab('access')
  const toggle = await screen.findByRole('switch', {
    name: (name) => name.startsWith(t('settings.sso.label')),
  })
  await user.click(toggle)
  await waitFor(() => expect(settings).toHaveLength(1))
  expect(settings[0].body).toEqual({
    notification_emails: ['jefa@noetinger.test'],
    sso_enabled: true,
  })
  await waitFor(() => expect(toggle).toBeChecked())

  await openTab('emails')
  await user.type(
    await screen.findByLabelText(t('settings.templates.subject'), { exact: false }),
    ' ya',
  )
  await user.click(screen.getByRole('button', { name: t('settings.templates.save') }))
  await waitFor(() => expect(template).toHaveLength(1))
  expect(template[0].body).toEqual({ subject: 'Elegí una contraseña nueva ya', html: RESET.html })
})

it('says so when the municipality does not exist', async () => {
  renderPage({ id: 'missing' })

  expect(await screen.findByText(t('platform.notFound'))).toBeInTheDocument()
  expect(screen.queryByLabelText(t('settings.recipients.label'))).toBeNull()
})

it('keeps the configuration of a municipality away from non-operators', async () => {
  mockApi('get', '/overview', [])
  renderPage({ me: makeMe({ isAdmin: true }) })

  expect(await screen.findByRole('heading', { name: t('overview.title') })).toBeInTheDocument()
})

it('says when the municipality cannot be loaded', async () => {
  renderPage()
  mockApiError('get', '/platform/municipalities', 500, 'boom')

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
  expect(screen.queryByText(t('platform.notFound'))).toBeNull()
  expect(screen.getByRole('link', { name: t('platform.backToMunicipality') })).toBeInTheDocument()
})

it('leaves the users and the zones to the municipality, which has its own screen for them', async () => {
  renderPage()

  const tabs = await screen.findAllByRole('tab')

  expect(tabs.map((one) => one.textContent)).toEqual([
    t('settings.tabs.emails'),
    t('settings.tabs.access'),
    t('settings.tabs.cidi'),
    t('settings.tabs.maps'),
    t('settings.tabs.appearance'),
  ])
  await userEvent.setup().click(screen.getByRole('tab', { name: t('settings.tabs.maps') }))
  expect(await screen.findByRole('heading', { name: t('settings.map.title') })).toBeVisible()
  expect(screen.queryByRole('heading', { name: t('geo.zones.title') })).toBeNull()
})

it('never shows the stored layers to the operator, even with the Maps dashboard', async () => {
  renderPage({ me: makeMe({ isOperator: true, dashboards: { maps: 'admin' } }) })

  await screen.findByRole('tab', { name: t('settings.tabs.maps') })
  expect(screen.queryByRole('tab', { name: t('settings.tabs.layers') })).toBeNull()
})

it('has no tab of the assistant for the operator, who has a panel of its own', async () => {
  renderPage()

  await screen.findByRole('tab', { name: t('settings.tabs.maps') })
  expect(screen.queryByRole('tab', { name: t('settings.tabs.ai') })).toBeNull()
})
