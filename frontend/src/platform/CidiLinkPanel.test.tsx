import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'

import { answerConfirm } from '../test/confirm'
import { makeMe } from '../test/fixtures'
import { renderApp, t } from '../test/render'
import { mockApi, mockApiError } from '../test/server'
import { CidiLinkPanel } from './CidiLinkPanel'
import { leaveFor } from './leaveFor'

vi.mock('./leaveFor')

const LINK = '/auth/cidi/link'
const NOT_LINKED = { linked: false, linked_at: null, available: true }
const LINKED = { linked: true, linked_at: '2026-11-20T15:00:00Z', available: true }
const label = (key: string, options = {}) => t(`account.cidi.${key}`, options)

beforeEach(() => vi.mocked(leaveFor).mockClear())

function open(link: object, route = '/account', hasPassword = true) {
  mockApi('get', LINK, link)
  renderApp(<CidiLinkPanel hasPassword={hasPassword} />, { me: makeMe(), route })
  return userEvent.setup()
}

async function link(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(new RegExp(t('account.current'))), 'secreta-1234')
  await user.click(screen.getByRole('button', { name: label('link') }))
}

it('goes to CiDi to link the account once the password is given', async () => {
  const posted = mockApi('post', LINK, { url: 'https://cidi.test/' })
  const user = open(NOT_LINKED)
  await link(user)
  await waitFor(() => expect(leaveFor).toHaveBeenCalledWith('https://cidi.test/'))
  expect(posted[0].body).toEqual({ current_password: 'secreta-1234' })
})

it.each([
  ['invalid_credentials', 403, 'account.wrongCurrent'],
  ['cidi_sign_in_unavailable', 409, 'errors.cidi_sign_in_unavailable'],
])('stays when the answer is %s', async (code, status, text) => {
  mockApiError('post', LINK, status, code)
  const user = open(NOT_LINKED)
  await link(user)
  expect(await screen.findByText(t(text))).toBeInTheDocument()
  expect(leaveFor).not.toHaveBeenCalled()
})

it.each([
  ['taken', 'taken'],
  ['cancelled', 'cancelled'],
  ['whatever', 'failed'],
])('says that it came back with %s', async (code, text) => {
  open(NOT_LINKED, `/account?cidi=${code}`)
  expect(await screen.findByText(label(`results.${text}`))).toBeInTheDocument()
})

it('says that it is linked and since when, and unlinks it after confirming', async () => {
  const deleted = mockApi('delete', LINK, undefined, 204)
  const user = open(LINKED, '/account?cidi=linked')
  expect(await screen.findByText(label('results.linked'))).toBeInTheDocument()
  expect(screen.getByText(label('linkedSince', { date: '20/11/2026' }))).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: label('unlink') }))
  await answerConfirm(user, false)
  await user.click(screen.getByRole('button', { name: label('unlink') }))
  mockApi('get', LINK, NOT_LINKED)
  await answerConfirm(user, true)
  expect(await screen.findByRole('button', { name: label('link') })).toBeInTheDocument()
  expect(deleted).toHaveLength(1)
  // What it came back with is not so any more.
  expect(screen.queryByText(label('results.linked'))).toBeNull()
})

it('says why it could not be unlinked', async () => {
  mockApiError('delete', LINK, 500, 'boom')
  const user = open(LINKED)
  await user.click(await screen.findByRole('button', { name: label('unlink') }))
  await answerConfirm(user, true)
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('an account without a password is told to choose one', async () => {
  open(NOT_LINKED, '/account', false)
  expect(await screen.findByText(label('needsPassword'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('link') })).toBeNull()
})

it('is not there where it would be of no use, except to undo it', async () => {
  open({ ...NOT_LINKED, available: false })
  await waitFor(() => expect(screen.queryByRole('region')).toBeNull())
})

it('can be undone where it no longer works', async () => {
  open({ ...LINKED, available: false })
  expect(await screen.findByRole('button', { name: label('unlink') })).toBeInTheDocument()
})
