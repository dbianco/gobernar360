import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { ParametersPage } from './ParametersPage'
import { BASE, renderProcurement } from './testRender'

const label = (key: string) => t(`procurement.parameters.${key}`)
const SETTINGS = { buyer_name: 'Municipalidad', buyer_tax_id: '30999999995', closing_alert_days: 3 }

const saveSettings = () =>
  within(screen.getByRole('region', { name: label('title') })).getByRole('button', {
    name: t('app.save'),
  })

function renderParameters() {
  mockApi('get', `${BASE}/settings`, SETTINGS)
  mockApi('get', `${BASE}/targets`, [
    {
      key: 'procurement.awarded_year',
      unit: 'money',
      higher_is_better: null,
      reconstructible: true,
      target: 5000000,
    },
  ])
  renderProcurement(<ParametersPage />, { level: 'admin' })
}

it('keeps who the municipality is when it buys and when it is warned', async () => {
  renderParameters()
  const requests = mockApi('put', `${BASE}/settings`, SETTINGS)
  const user = userEvent.setup()

  const name = await screen.findByRole('textbox', { name: label('buyerName') })
  expect(name).toHaveValue('Municipalidad')
  const taxId = screen.getByRole('textbox', { name: label('buyerTaxId') })
  expect(taxId).toHaveValue('30-99999999-5')
  await user.clear(name)
  await user.type(name, 'Municipalidad de Noetinger')
  await user.clear(taxId)
  const days = screen.getByRole('textbox', { name: label('alertDays') })
  await user.clear(days)
  await user.type(days, '7')
  await user.click(saveSettings())

  expect(await screen.findByText(label('saved'))).toBeInTheDocument()
  expect(requests[0].body).toEqual({
    buyer_name: 'Municipalidad de Noetinger',
    buyer_tax_id: '',
    closing_alert_days: 7,
  })
})

it('does not send what is not a CUIT, and says why it was not saved', async () => {
  renderParameters()
  const requests = mockApiError('put', `${BASE}/settings`, 422, 'validation_error')
  const user = userEvent.setup()
  const taxId = await screen.findByRole('textbox', { name: label('buyerTaxId') })

  await user.clear(taxId)
  await user.type(taxId, '123')
  await user.click(saveSettings())
  expect(taxId).toBeInvalid()
  expect(requests).toHaveLength(0)

  await user.clear(taxId)
  await user.type(taxId, '30999999994')
  await user.click(saveSettings())
  expect(await screen.findByText(t('errors.validation_error'))).toBeInTheDocument()
  expect(screen.queryByText(label('saved'))).not.toBeInTheDocument()
})

it('has the targets of its indicators, some without a better side', async () => {
  renderParameters()

  expect(await screen.findByText(t('indicators.detail.neutral'))).toBeInTheDocument()
  const target = screen.getByRole('spinbutton', { name: /Adjudicado en el año/ })
  expect(target).toHaveValue(5000000)
  expect(screen.queryByText('%')).not.toBeInTheDocument()
})

it('says why the settings cannot be shown', async () => {
  mockApiError('get', `${BASE}/settings`, 403, 'forbidden')
  mockApi('get', `${BASE}/targets`, [])
  renderProcurement(<ParametersPage />, { level: 'admin' })

  await waitFor(() => expect(screen.getAllByText(t('errors.forbidden')).length).toBeGreaterThan(0))
})
