import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { PartySelect } from './PartySelect'
import { BUILDER, CONCRETE } from './testData'
import { BASE, renderProcurement } from './testRender'

const box = () => screen.getByRole('combobox', { name: /Proveedor/ })

function renderSelect() {
  const onChange = vi.fn()
  renderProcurement(<PartySelect label="Proveedor" onChange={onChange} />)
  return onChange
}

it('searches by name or CUIT and gives what was chosen', async () => {
  const requests = mockApi('get', `${BASE}/parties`, ({ url }) =>
    (url.searchParams.get('q') === '30-7' ? [CONCRETE] : [BUILDER, CONCRETE]) as never,
  )
  const onChange = renderSelect()
  const user = userEvent.setup()

  await user.click(box())
  const option = await screen.findByRole('option', {
    name: 'Constructora Tres Ríos SRL · 30-70000001-6',
  })
  await user.click(option)
  expect(onChange).toHaveBeenLastCalledWith({
    dashboard_key: 'economic',
    kind: 'actor',
    ref: 'p-1',
  })
  expect(box()).toHaveValue('Constructora Tres Ríos SRL · 30-70000001-6')
  // Its name in the box is not a search.
  expect(requests.map(({ url }) => url.searchParams.get('q'))).not.toContain(
    'Constructora Tres Ríos SRL · 30-70000001-6',
  )

  await user.clear(box())
  await user.type(box(), '30-7')
  await waitFor(() => expect(requests.at(-1)!.url.searchParams.get('q')).toBe('30-7'))
  await user.click(await screen.findByRole('option', { name: /Hormigones/ }))
  expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ ref: 'p-2' }))
})

it('says when nobody matches and where suppliers are added', async () => {
  mockApi('get', `${BASE}/parties`, [])
  renderSelect()

  await userEvent.click(box())

  expect(await screen.findByText(t('app.noMatches'))).toBeInTheDocument()
  expect(screen.getByText(t('procurement.party.searchHint'))).toBeInTheDocument()
})

it('says why it could not search', async () => {
  mockApiError('get', `${BASE}/parties`, 403, 'forbidden')
  renderSelect()

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})
