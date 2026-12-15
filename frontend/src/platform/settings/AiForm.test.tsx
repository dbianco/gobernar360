import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import type { AiSettings } from '../assistant/types'
import { AiForm } from './AiForm'

const label = (key: string, options = {}) => t(`settings.ai.${key}`, options)
const URL = '/admin/settings/ai'

const SETTINGS: AiSettings = {
  available: false,
  enabled: false,
  allowed: true,
  token_loaded: true,
  prompt: '',
  prompt_version: 1,
}

function renderForm(settings: Partial<AiSettings> = {}) {
  mockApi('get', URL, { ...SETTINGS, ...settings })
  renderApp(<AiForm />, { me: makeMe({ isAdmin: true }) })
  return userEvent.setup()
}

it('saves whether it is on and the prompt of the municipality', async () => {
  const user = renderForm()
  const puts = mockApi('put', URL, { ...SETTINGS, enabled: true, prompt: 'Foco en obras.' })

  await user.click(await screen.findByRole('switch', { name: label('enable') }))
  await user.type(screen.getByRole('textbox', { name: new RegExp(label('prompt')) }), 'Foco en obras.')
  await user.click(screen.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(puts).toHaveLength(1))
  expect(puts[0].body).toEqual({ enabled: true, prompt: 'Foco en obras.' })
  expect(await screen.findByText(t('settings.saved'))).toBeInTheDocument()
})

it('shows what is saved, and the notice about the external provider', async () => {
  renderForm({ enabled: true, prompt: 'Foco en obras.' })

  expect(await screen.findByRole('switch', { name: label('enable') })).toBeChecked()
  expect(screen.getByRole('textbox', { name: new RegExp(label('prompt')) })).toHaveValue(
    'Foco en obras.',
  )
  expect(screen.getByText(label('counter', { count: 14, max: 5000 }))).toBeInTheDocument()
  expect(screen.getByText(label('notice'))).toBeInTheDocument()
})

it('cannot be switched on while the operator has not loaded the token, and says why', async () => {
  renderForm({ token_loaded: false })

  expect(await screen.findByRole('switch', { name: label('enable') })).toBeDisabled()
  expect(screen.getByText(label('noToken'))).toBeInTheDocument()
})

it('cannot be switched on when the operator closed it for the municipality, and says why', async () => {
  renderForm({ allowed: false })

  expect(await screen.findByRole('switch', { name: label('enable') })).toBeDisabled()
  expect(screen.getByText(label('closed'))).toBeInTheDocument()
})

it('refuses a prompt of more than 5000 characters', async () => {
  const user = renderForm()
  const puts = mockApi('put', URL, SETTINGS)
  const box = await screen.findByRole('textbox', { name: new RegExp(label('prompt')) })

  await user.click(box)
  await user.paste('x'.repeat(5001))

  expect(await screen.findByText(label('tooLong', { max: 5000 }))).toBeInTheDocument()
  expect(screen.getByRole('button', { name: t('app.save') })).toBeDisabled()
  expect(puts).toHaveLength(0)
})

it('shows why it could not be saved', async () => {
  const user = renderForm()
  mockApiError('put', URL, 403, 'forbidden')

  await user.click(await screen.findByRole('switch', { name: label('enable') }))
  await user.click(screen.getByRole('button', { name: t('app.save') }))

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

it('shows why the settings could not be read', async () => {
  mockApiError('get', URL, 403, 'forbidden')
  renderApp(<AiForm />, { me: makeMe({ isAdmin: true }) })

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})
