import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../../App'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { STEP_STATES } from './api'
import { API, CODE, FORM, TRACKED } from './testData'

const label = (key: string, options = {}) => t(`public.complaints.${key}`, options)
const PATH = '/p/noetinger/reclamos/seguimiento'

function open(route = PATH) {
  mockApi('get', API, FORM)
  renderApp(<App />, { me: null, route })
  return userEvent.setup()
}

it('the link of the confirmation shows how it is going', async () => {
  const asked = mockApi('get', `${API}/tracking`, TRACKED)
  open(`${PATH}#${CODE}`)

  const progress = within(await screen.findByRole('region', { name: label('progress') }))

  expect(progress.getByRole('heading', { name: label('number', { number: 12 }) })).toBeInTheDocument()
  expect(
    progress.getByText(label('sentOn', { type: 'Luminaria apagada', date: '02/03/2026' })),
  ).toBeInTheDocument()
  expect(progress.getByText(label('photosReceived', { count: 1 }))).toBeInTheDocument()
  expect(progress.getByText(label('stateHelp.waiting'))).toBeInTheDocument()
  expect(progress.getByText('¿De qué lado de la calle está?')).toBeInTheDocument()
  expect(progress.getByText('03/03/2026')).toBeInTheDocument()
  // The code travels where nobody writes it down.
  expect(asked[0].headers.get('X-Tracking-Code')).toBe(CODE)
  expect(asked[0].url.search).toBe('')
  expect(screen.getByRole('textbox', { name: label('code') })).toHaveValue('K7M4P-2QX9R')
})

it('a code typed by hand works however it is written', async () => {
  const asked = mockApi('get', `${API}/tracking`, { ...TRACKED, photos: 0 })
  const user = open()
  await user.type(await screen.findByRole('textbox', { name: label('code') }), ' k7m4p 2qx9r')
  expect(asked).toHaveLength(0)

  await user.click(screen.getByRole('button', { name: label('look') }))

  await screen.findByRole('region', { name: label('progress') })
  expect(asked.map(({ headers }) => headers.get('X-Tracking-Code'))).toEqual([CODE])
  expect(screen.queryByText(label('photosReceived', { count: 0 }))).not.toBeInTheDocument()
  // Again, to see whether there is something new.
  await user.click(screen.getByRole('button', { name: label('look') }))
  await waitFor(() => expect(asked).toHaveLength(2))
})

it('says that a code is not of any complaint', async () => {
  mockApiError('get', `${API}/tracking`, 404, 'not_found')
  open(`${PATH}#AAAAAAAAAA`)
  expect(await screen.findByText(label('unknownCode'))).toBeInTheDocument()
})

it('says that it could not be asked', async () => {
  mockApiError('get', `${API}/tracking`, 429, 'rate_limited')
  open(`${PATH}#${CODE}`)
  expect(await screen.findByText(t('errors.rate_limited'))).toBeInTheDocument()
})

it('every state has a name and says what it means', () => {
  for (const state of STEP_STATES) {
    expect(label(`states.${state}`)).not.toContain('states.')
    expect(label(`stateHelp.${state}`)).not.toContain('stateHelp.')
  }
})
