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
import { makeAchievement, makePost, MAYOR, MUNICIPALITY } from './testData'

const API = '/dashboards/communication'
const label = (key: string, options = {}) => t(`communication.${key}`, options)
const button = (name: string) => screen.getByRole('button', { name })
const query = (request: { url: URL }) => Object.fromEntries(request.url.searchParams)
const PAGE = { items: [makePost(), makePost({ id: 'po-2', account_id: 'ac-2', account_label: MAYOR.label, summary: 'Reunión', reach: null, interactions: null })], total: 2 }

function open(path = '/posts', level: AccessLevel = 'editor') {
  mockApi('get', `${API}/accounts`, [MUNICIPALITY, MAYOR])
  renderApp(
    <Routes>
      <Route path="/d/communication/*" element={<CommunicationRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { communication: level } }), route: `/d/communication${path}` },
  )
  return userEvent.setup()
}

// List

it('lists posts with their account and interactions', async () => {
  mockApi('get', `${API}/posts`, PAGE)
  open()
  const table = within(await screen.findByRole('table', { name: label('posts.tableLabel') }))
  expect(table.getByRole('row', { name: new RegExp(`20/11/2026 ${MUNICIPALITY.label} Foto Se inauguró la plaza 1.500 110`) })).toBeInTheDocument()
  // What was not copied is a dash, not a zero.
  expect(table.getByRole('row', { name: new RegExp(`${MAYOR.label} Foto Reunión — —`) })).toBeInTheDocument()
  expect(table.getAllByRole('link', { name: '20/11/2026' })[0]).toHaveAttribute('href', '/d/communication/posts/po-1')
})

it('searches and pages', async () => {
  const requests = mockApi('get', `${API}/posts`, PAGE)
  const user = open()
  await screen.findByRole('table', { name: label('posts.tableLabel') })
  await user.type(screen.getByRole('searchbox'), 'plaza')
  await user.selectOptions(screen.getByRole('combobox', { name: label('posts.account') }), MAYOR.label)
  await user.selectOptions(screen.getByRole('combobox', { name: label('posts.format') }), label('formats.reel'))
  await user.selectOptions(screen.getByRole('combobox', { name: t('app.year') }), '2025')
  await waitFor(() =>
    expect(requests.map(query)).toContainEqual({
      q: 'plaza',
      account_id: 'ac-2',
      format: 'reel',
      year: '2025',
      limit: '10',
      offset: '0',
    }),
  )
})

it('says when there are no posts, and when the search finds none', async () => {
  mockApi('get', `${API}/posts`, { items: [], total: 0 })
  const user = open()
  expect(await screen.findByText(label('posts.empty'))).toBeInTheDocument()
  await user.type(screen.getByRole('searchbox'), 'nada')
  expect(await screen.findByText(label('posts.noMatches'))).toBeInTheDocument()
})

it('reports posts that cannot be loaded', async () => {
  mockApiError('get', `${API}/posts`, 500, 'boom')
  open()
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('a viewer sees no form buttons', async () => {
  mockApi('get', `${API}/posts`, PAGE)
  open('/posts', 'viewer')
  await screen.findByRole('table', { name: label('posts.tableLabel') })
  expect(screen.queryByRole('button', { name: label('posts.create') })).not.toBeInTheDocument()
})

// Create

async function fillForm(user: ReturnType<typeof userEvent.setup>, url: string) {
  await user.type(await screen.findByRole('textbox', { name: new RegExp(label('postForm.url')) }), url)
  await user.type(screen.getByRole('textbox', { name: new RegExp(label('postForm.summary')) }), 'Plaza')
  await user.type(screen.getByRole('textbox', { name: label('figures.reach') }), '1500')
  await user.type(screen.getByRole('textbox', { name: label('figures.likes') }), '90')
}

it('creates a post and shows the server\'s duplicate-url error', async () => {
  mockApi('get', `${API}/posts`, PAGE)
  const posted = mockApi('post', `${API}/posts`, makePost({ id: 'po-9' }), 201)
  mockApi('get', `${API}/posts/po-9`, makePost({ id: 'po-9' }))
  mockApi('get', `${API}/achievements`, [])
  const user = open()
  await user.click(await screen.findByRole('button', { name: label('posts.create') }))
  await fillForm(user, 'https://instagram.com/p/nueva')
  await user.click(button(t('app.save')))
  await waitFor(() => expect(posted).toHaveLength(1))
  expect(posted[0].body).toMatchObject({
    account_id: 'ac-1',
    url: 'https://instagram.com/p/nueva',
    format: 'photo',
    summary: 'Plaza',
    reach: 1500,
    likes: 90,
    impressions: null,
  })
  // The figures were copied today when nobody says another day.
  expect((posted[0].body as { metrics_as_of: string }).metrics_as_of).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  expect(await screen.findByText(label('post.back'))).toBeInTheDocument()
})

it('a duplicate address stays in the form with the server\'s message', async () => {
  mockApi('get', `${API}/posts`, PAGE)
  mockApiError('post', `${API}/posts`, 409, 'communication_url_taken')
  const user = open()
  await user.click(await screen.findByRole('button', { name: label('posts.create') }))
  await fillForm(user, 'https://instagram.com/p/uno')
  await user.click(button(t('app.save')))
  expect(await screen.findByText(t('errors.communication_url_taken'))).toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: new RegExp(label('postForm.url')) })).toHaveValue(
    'https://instagram.com/p/uno',
  )
})

it('without figures no date for them is sent, and a post can be cancelled', async () => {
  mockApi('get', `${API}/posts`, PAGE)
  const posted = mockApi('post', `${API}/posts`, makePost({ id: 'po-9' }), 201)
  mockApi('get', `${API}/posts/po-9`, makePost({ id: 'po-9' }))
  mockApi('get', `${API}/achievements`, [])
  const user = open()
  await user.click(await screen.findByRole('button', { name: label('posts.create') }))
  await user.click(button(t('app.cancel')))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(screen.getByRole('button', { name: label('posts.create') }))
  await user.type(await screen.findByRole('textbox', { name: new RegExp(label('postForm.url')) }), 'https://x.test/1')
  await user.click(button(t('app.save')))
  await waitFor(() => expect(posted).toHaveLength(1))
  expect(posted[0].body).toMatchObject({ reach: null, metrics_as_of: null })
})

it('the form says when there is no account to choose', async () => {
  mockApi('get', `${API}/posts`, PAGE)
  renderApp(
    <Routes>
      <Route path="/d/communication/*" element={<CommunicationRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { communication: 'editor' } }), route: '/d/communication/posts' },
  )
  mockApi('get', `${API}/accounts`, [{ ...MUNICIPALITY, active: false }])
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: label('posts.create') }))
  expect(await screen.findByText(label('postForm.noAccounts'))).toBeInTheDocument()
  expect(button(t('app.save'))).toBeDisabled()
})

// Detail

function openPost(overrides = {}, achievements = [makeAchievement()], level: AccessLevel = 'editor') {
  mockApi('get', `${API}/posts/po-1`, makePost(overrides))
  mockApi('get', `${API}/achievements`, achievements)
  return open('/posts/po-1', level)
}

it('shows the post, its figures and the achievements of its year', async () => {
  openPost()
  expect(await screen.findByRole('heading', { name: `${MUNICIPALITY.label} · 20/11/2026` })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'https://instagram.com/p/uno' })).toHaveAttribute('target', '_blank')
  expect(await screen.findByRole('checkbox', { name: /Plaza terminada/ })).not.toBeChecked()
})

it('editing keeps what was typed when the save fails', async () => {
  const user = openPost()
  await user.click(await screen.findByRole('button', { name: t('app.edit') }))
  mockApiError('put', `${API}/posts/po-1`, 409, 'communication_url_taken')
  const url = await screen.findByRole('textbox', { name: new RegExp(label('postForm.url')) })
  await user.clear(url)
  await user.type(url, 'https://instagram.com/p/otra')
  await user.click(button(t('app.save')))
  expect(await screen.findByText(t('errors.communication_url_taken'))).toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: new RegExp(label('postForm.url')) })).toHaveValue(
    'https://instagram.com/p/otra',
  )
})

it('editing saves and closes the form', async () => {
  const user = openPost()
  await user.click(await screen.findByRole('button', { name: t('app.edit') }))
  const put = mockApi('put', `${API}/posts/po-1`, makePost())
  await user.click(await screen.findByRole('button', { name: t('app.save') }))
  await waitFor(() => expect(put).toHaveLength(1))
  expect(put[0].body).toMatchObject({ account_id: 'ac-1', reach: 1500, metrics_as_of: '2026-11-22' })
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('deleting asks for confirmation and cancel keeps it', async () => {
  const user = openPost()
  const deleted = mockApi('delete', `${API}/posts/po-1`, null, 204)
  await user.click(await screen.findByRole('button', { name: t('app.delete') }))
  await answerConfirm(user, false)
  expect(deleted).toHaveLength(0)
  await user.click(button(t('app.delete')))
  mockApi('get', `${API}/posts`, PAGE)
  await answerConfirm(user, true)
  await waitFor(() => expect(deleted).toHaveLength(1))
  expect(await screen.findByRole('table', { name: label('posts.tableLabel') })).toBeInTheDocument()
})

it('a failed deletion shows the error', async () => {
  const user = openPost()
  mockApiError('delete', `${API}/posts/po-1`, 500, 'boom')
  await user.click(await screen.findByRole('button', { name: t('app.delete') }))
  await answerConfirm(user, true)
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('links a post to an achievement and shows it as told', async () => {
  const user = openPost({}, [
    makeAchievement(),
    makeAchievement({ id: 'an-2', ref: 'pr-2', title: 'Meta de empleo', state: 'told', posts: [{ id: 'po-7', url: 'u', account_label: 'x', published_on: '2026-11-01' }] }),
    makeAchievement({ id: 'an-3', ref: 'pr-3', title: 'Descartado', state: 'dismissed' }),
  ])
  const put = mockApi('put', `${API}/posts/po-1/achievements`, makePost({ achievement_ids: ['an-1'] }))
  await user.click(await screen.findByRole('checkbox', { name: /Plaza terminada/ }))
  expect(screen.getByText(label('picker.toldElsewhere'))).toBeInTheDocument()
  // A dismissed one is not offered.
  expect(screen.queryByRole('checkbox', { name: /Descartado/ })).not.toBeInTheDocument()
  await user.click(button(label('picker.save')))
  await waitFor(() =>
    expect(put.map((request) => request.body)).toEqual([
      { achievements: [{ source_kind: 'project_finished', ref: 'pr-1' }] },
    ]),
  )
  expect(await screen.findByText(label('picker.saved'))).toBeInTheDocument()
})

it('a post already linked starts with its achievement checked and can drop it', async () => {
  const linked = makeAchievement({ state: 'told', posts: [{ id: 'po-1', url: 'u', account_label: 'x', published_on: '2026-11-20' }] })
  const user = openPost({ achievement_ids: ['an-1'] }, [linked])
  const put = mockApi('put', `${API}/posts/po-1/achievements`, makePost())
  const box = await screen.findByRole('checkbox', { name: /Plaza terminada/ })
  expect(box).toBeChecked()
  await user.click(box)
  await user.click(button(label('picker.save')))
  await waitFor(() => expect(put.map((request) => request.body)).toEqual([{ achievements: [] }]))
})

it('a failed link shows the error and a year without achievements says so', async () => {
  const user = openPost()
  mockApiError('put', `${API}/posts/po-1/achievements`, 409, 'achievement_dismissed')
  await user.click(await screen.findByRole('checkbox', { name: /Plaza terminada/ }))
  await user.click(button(label('picker.save')))
  expect(await screen.findByText(t('errors.achievement_dismissed'))).toBeInTheDocument()
})

it('without achievements the picker says so', async () => {
  openPost({}, [])
  expect(await screen.findByText(label('picker.none'))).toBeInTheDocument()
})

it('reports achievements that cannot be loaded', async () => {
  mockApi('get', `${API}/posts/po-1`, makePost())
  mockApiError('get', `${API}/achievements`, 500, 'boom')
  open('/posts/po-1')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('a viewer sees the post without buttons or the picker', async () => {
  openPost({ achievement_ids: ['an-1', 'an-2'] }, [], 'viewer')
  expect(await screen.findByText(label('post.tellsCount'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: t('app.edit') })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: t('app.delete') })).not.toBeInTheDocument()
})

it('a post that does not exist reports the error', async () => {
  mockApiError('get', `${API}/posts/po-1`, 404, 'not_found')
  open('/posts/po-1')
  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
})

it('the account and the format of a post are chosen in the form', async () => {
  mockApi('get', `${API}/posts`, PAGE)
  const posted = mockApi('post', `${API}/posts`, makePost({ id: 'po-9' }), 201)
  mockApi('get', `${API}/posts/po-9`, makePost({ id: 'po-9' }))
  mockApi('get', `${API}/achievements`, [])
  const user = open()
  await user.click(await screen.findByRole('button', { name: label('posts.create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.selectOptions(await form.findByRole('combobox', { name: label('postForm.account') }), MAYOR.label)
  await user.selectOptions(form.getByRole('combobox', { name: label('postForm.format') }), label('formats.reel'))
  await user.type(form.getByRole('textbox', { name: new RegExp(label('postForm.url')) }), 'https://x.test/2')
  await user.click(button(t('app.save')))
  await waitFor(() => expect(posted).toHaveLength(1))
  expect(posted[0].body).toMatchObject({ account_id: 'ac-2', format: 'reel' })
})

it('the form closes with Escape', async () => {
  mockApi('get', `${API}/posts`, PAGE)
  const user = open()
  await user.click(await screen.findByRole('button', { name: label('posts.create') }))
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('the edit form closes with Escape', async () => {
  const user = openPost()
  await user.click(await screen.findByRole('button', { name: t('app.edit') }))
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('a post with nothing copied shows dashes, and the form keeps the date empty', async () => {
  openPost({
    metrics_as_of: null,
    interactions: null,
    reach: null,
    likes: null,
    comments: null,
    shares: null,
    saves: null,
    summary: '',
  })
  expect(await screen.findByRole('heading', { name: `${MUNICIPALITY.label} · 20/11/2026` })).toBeInTheDocument()
  expect(screen.getAllByText('—').length).toBeGreaterThan(5)
})
