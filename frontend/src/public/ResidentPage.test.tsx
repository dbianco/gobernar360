import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../App'
import { renderApp, t } from '../test/render'
import { mockApi, mockApiError } from '../test/server'
import { FORM } from './complaints/testData'

const DOOR = '/cidi/residents/noetinger'
const SESSION = '/resident/noetinger/session'
const label = (key: string, options = {}) => t(`public.cidi.${key}`, options)

const COMPLAINTS = '/public/noetinger/complaints'

function open(session: object | null, search = '') {
  mockApi('get', DOOR, { slug: 'noetinger', name: 'Noetinger' })
  if (session) mockApi('get', SESSION, { slug: 'noetinger', name: 'Noetinger', ...session })
  else mockApiError('get', SESSION, 401, 'not_authenticated')
  renderApp(<App />, { me: null, route: `/p/noetinger/cidi${search}` })
  return userEvent.setup()
}

it('offers to sign in with CiDi and says what is kept', async () => {
  open(null)
  expect(await screen.findByRole('link', { name: label('signIn') })).toHaveAttribute(
    'href',
    '/api/cidi/residents/noetinger/start',
  )
  expect(screen.getByText(label('kept'))).toBeInTheDocument()
})

it.each([
  ['cancelled', 'cancelled'],
  ['whatever', 'failed'],
])('says that they came back with %s', async (code, text) => {
  open(null, `?error=${code}`)
  expect(await screen.findByText(label(`errors.${text}`))).toBeInTheDocument()
})

it('tells whoever signed in how sure CiDi is of who they are, and lets them out', async () => {
  const user = open({ level: 2, full_name: 'Ana Peralta' })
  expect(await screen.findByText(label('verified', { level: 2 }))).toBeInTheDocument()
  expect(screen.getByText(label('signedInAs', { name: 'Ana Peralta' }))).toBeInTheDocument()
  expect(screen.queryByText(label('howToVerify'))).toBeNull()
  mockApiError('delete', SESSION, 500, 'boom')
  await user.click(screen.getByRole('button', { name: label('signOut') }))
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
  mockApi('delete', SESSION, undefined, 204)
  await user.click(screen.getByRole('button', { name: label('signOut') }))
  expect(await screen.findByRole('link', { name: label('signIn') })).toBeInTheDocument()
})

it('tells whoever has level 1 what they lack and how to get it', async () => {
  open({ level: 1, full_name: '' })
  expect(await screen.findByText(label('confirmed', { level: 1 }))).toBeInTheDocument()
  expect(screen.getByText(label('howToVerify'))).toBeInTheDocument()
})

it('is not found where residents cannot sign in', async () => {
  renderApp(<App />, { me: null, route: '/p/noetinger/cidi' })
  expect(await screen.findByText(t('public.notFoundTitle'))).toBeInTheDocument()
})

it('reports a session that cannot be read', async () => {
  mockApi('get', DOOR, { slug: 'noetinger', name: 'Noetinger' })
  mockApiError('get', SESSION, 500, 'boom')
  renderApp(<App />, { me: null, route: '/p/noetinger/cidi' })
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it.each([
  ['Ana Peralta', 'complainAsMe'],
  ['', 'complain'],
])('leads to the complaint form while it is open: %s', async (full_name, text) => {
  mockApi('get', COMPLAINTS, { ...FORM, is_open: true })
  open({ level: full_name ? 2 : 1, full_name })
  expect(await screen.findByRole('link', { name: label(text) })).toHaveAttribute(
    'href',
    '/p/noetinger/reclamos',
  )
})
