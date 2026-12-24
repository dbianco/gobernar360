import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../../App'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { MAP_SETTINGS } from './testData'
import type { MunicipalitySettings } from './types'

const label = (key: string) => t(`settings.appearance.${key}`)
const SETTINGS: MunicipalitySettings = {
  notification_emails: [],
  digest_emails: [],
  cidi_enabled: false,
  cidi_staff_enabled: false,
  cidi_residents_enabled: false,
  cidi_sign_in_available: false,
  sso_enabled: false,
  sso_available: false,
  ...MAP_SETTINGS,
}

function renderForm(theme = 'classic') {
  const current = { ...SETTINGS, ui_theme: theme }
  mockApi('get', '/admin/settings', () => current as never)
  mockApi('get', '/admin/email-templates', [])
  const saved = mockApi('put', '/admin/settings/theme', (request) => {
    Object.assign(current, request.body)
    return current as never
  })
  renderApp(<App />, { me: makeMe({ isAdmin: true, theme }), route: '/admin/settings/appearance' })
  return { user: userEvent.setup(), saved }
}

const choice = (name: string) =>
  screen.findByRole('radio', { name: new RegExp(label(`themes.${name}.name`)) })
const save = () => screen.getByRole('button', { name: t('app.save') })

it('is a tab of its own, and shows the look the municipality has', async () => {
  renderForm('forest')

  expect(await choice('forest')).toBeChecked()
  expect(await choice('classic')).not.toBeChecked()
  expect(save()).toBeDisabled()
})

it('saves the look chosen and says so', async () => {
  const { user, saved } = renderForm()

  await user.click(await choice('forest'))
  await user.click(save())

  expect(await screen.findByText(t('settings.saved'))).toBeInTheDocument()
  expect(saved.map((request) => request.body)).toEqual([{ ui_theme: 'forest' }])
  expect(await choice('forest')).toBeChecked()
})

it('shows why it could not be saved', async () => {
  const { user } = renderForm()
  mockApiError('put', '/admin/settings/theme', 500, 'internal_error')

  await user.click(await choice('forest'))
  await user.click(save())

  expect(await screen.findByRole('alert')).toBeInTheDocument()
  await waitFor(() => expect(save()).toBeEnabled())
})
