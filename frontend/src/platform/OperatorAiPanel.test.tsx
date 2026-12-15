import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { makeMe } from '../test/fixtures'
import { renderApp, t } from '../test/render'
import { mockApi, mockApiError } from '../test/server'
import type { AiInstallation, AiMunicipality } from './assistant/types'
import { InstallationAiPanel, MunicipalityAiPanel } from './OperatorAiPanel'

const label = (key: string, options = {}) => t(`platform.ai.${key}`, options)
const OPERATOR = makeMe({ isOperator: true, municipalities: [] })

const INSTALLATION: AiInstallation = {
  token_loaded: true,
  model: 'claude-sonnet-5-5',
  regenerations_per_day: 3,
  messages_per_user_day: 30,
  messages_per_municipality_day: 300,
}

const MUNICIPALITY: AiMunicipality = {
  allowed: true,
  regenerations_per_day: null,
  messages_per_user_day: 10,
  messages_per_municipality_day: null,
  usage: { reports: 4, messages: 12, input_tokens: 123456, output_tokens: 7890 },
}

function renderInstallation(settings: Partial<AiInstallation> = {}) {
  mockApi('get', '/platform/ai', { ...INSTALLATION, ...settings })
  renderApp(<InstallationAiPanel />, { me: OPERATOR })
  return userEvent.setup()
}

const cap = (name: string) => screen.findByRole('textbox', { name: new RegExp(label(`caps.${name}`)) })

it('never shows the token that is loaded, and leaving it empty sends none', async () => {
  const user = renderInstallation()
  const puts = mockApi('put', '/platform/ai', INSTALLATION)

  const field = await screen.findByLabelText(new RegExp(label('token')))
  expect(field).toHaveValue('')
  expect(field).toHaveAttribute('placeholder', label('loaded'))
  await user.click(screen.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(puts).toHaveLength(1))
  expect(puts[0].body).toEqual({
    model: 'claude-sonnet-5-5',
    regenerations_per_day: 3,
    messages_per_user_day: 30,
    messages_per_municipality_day: 300,
  })
  expect(await screen.findByText(t('settings.saved'))).toBeInTheDocument()
})

it('sends a new token, and the model and caps that changed', async () => {
  const user = renderInstallation({ token_loaded: false })
  const puts = mockApi('put', '/platform/ai', INSTALLATION)

  await user.type(await screen.findByLabelText(new RegExp(label('token'))), 'sk-new')
  await user.clear(screen.getByRole('textbox', { name: label('model') }))
  await user.type(screen.getByRole('textbox', { name: label('model') }), 'claude-opus-5-5')
  await user.clear(await cap('messages_per_user_day'))
  await user.type(await cap('messages_per_user_day'), '0')
  await user.click(screen.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(puts).toHaveLength(1))
  expect(puts[0].body).toEqual({
    token: 'sk-new',
    model: 'claude-opus-5-5',
    regenerations_per_day: 3,
    messages_per_user_day: 0,
    messages_per_municipality_day: 300,
  })
  // What was typed is gone once it is saved.
  expect(screen.getByLabelText(new RegExp(label('token')))).toHaveValue('')
})

it('accepts caps from 0 to 1000 and refuses the rest', async () => {
  const user = renderInstallation()
  const box = await cap('regenerations_per_day')

  await user.clear(box)
  await user.type(box, '1000')
  expect(screen.getByRole('button', { name: t('app.save') })).toBeEnabled()
  await user.clear(box)
  await user.type(box, '1001')

  expect(await screen.findByText(label('capInvalid', { max: 1000 }))).toBeInTheDocument()
  expect(screen.getByRole('button', { name: t('app.save') })).toBeDisabled()
  await user.clear(box)
  expect(screen.getByRole('button', { name: t('app.save') })).toBeDisabled()
})

it('shows why the installation could not be saved or read', async () => {
  const user = renderInstallation()
  mockApiError('put', '/platform/ai', 422, 'validation_error')

  await user.click(await screen.findByRole('button', { name: t('app.save') }))

  expect(await screen.findByText(t('errors.validation_error'))).toBeInTheDocument()
})

it('shows why the installation could not be read', async () => {
  mockApiError('get', '/platform/ai', 403, 'forbidden')
  renderApp(<InstallationAiPanel />, { me: OPERATOR })

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

function renderMunicipality(settings: Partial<AiMunicipality> = {}) {
  mockApi('get', '/platform/municipalities/m-1/ai', { ...MUNICIPALITY, ...settings })
  renderApp(<MunicipalityAiPanel municipalityId="m-1" />, { me: OPERATOR })
  return userEvent.setup()
}

it('shows what a municipality may do and what it used this month', async () => {
  renderMunicipality()

  expect(await screen.findByRole('switch', { name: label('allowed') })).toBeChecked()
  expect(await cap('messages_per_user_day')).toHaveValue('10')
  expect(await cap('regenerations_per_day')).toHaveValue('')
  expect(
    screen.getByText(
      label('usage.text', { reports: '4', messages: '12', input: '123.456', output: '7.890' }),
    ),
  ).toBeInTheDocument()
})

it('switches it off for a municipality, and an empty cap goes back to the default', async () => {
  const user = renderMunicipality()
  const puts = mockApi('put', '/platform/municipalities/m-1/ai', MUNICIPALITY)

  await user.click(await screen.findByRole('switch', { name: label('allowed') }))
  await user.clear(await cap('messages_per_user_day'))
  await user.type(await cap('messages_per_municipality_day'), '50')
  await user.click(screen.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(puts).toHaveLength(1))
  expect(puts[0].body).toEqual({
    allowed: false,
    regenerations_per_day: null,
    messages_per_user_day: null,
    messages_per_municipality_day: 50,
  })
})

it('shows why a municipality could not be saved or read', async () => {
  const user = renderMunicipality()
  mockApiError('put', '/platform/municipalities/m-1/ai', 403, 'forbidden')

  await user.click(await screen.findByRole('button', { name: t('app.save') }))

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})

it('shows why a municipality could not be read', async () => {
  mockApiError('get', '/platform/municipalities/m-1/ai', 404, 'not_found')
  renderApp(<MunicipalityAiPanel municipalityId="m-1" />, { me: OPERATOR })

  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
})

it('refuses a cap of a municipality out of range', async () => {
  const user = renderMunicipality()

  const box = await cap('messages_per_user_day')
  await user.clear(box)
  await user.type(box, '1001')

  expect(await screen.findByText(label('capInvalid', { max: 1000 }))).toBeInTheDocument()
  expect(screen.getByRole('button', { name: t('app.save') })).toBeDisabled()
})
