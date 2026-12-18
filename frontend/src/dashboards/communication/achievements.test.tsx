import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import CommunicationRoutes from './routes'
import { makeAchievement, makePost, MUNICIPALITY, SUMMARY } from './testData'

const API = '/dashboards/communication'
const label = (key: string, options = {}) => t(`communication.${key}`, options)
const button = (name: string) => screen.getByRole('button', { name })

const UNTOLD = makeAchievement()
const DISMISSED = makeAchievement({
  id: 'an-3',
  ref: 'pr-3',
  title: 'Cordón cuneta',
  state: 'dismissed',
  dismissed_reason: 'No es noticia',
  occurred_on: '2026-10-05',
})
const TOLD = makeAchievement({
  id: 'an-2',
  ref: 'pr-2',
  title: 'Meta de empleo',
  source_kind: 'target_met',
  dashboard_key: 'jobs',
  state: 'told',
  occurred_on: '2026-11-18',
  posts: [{ id: 'po-1', url: 'u', account_label: 'x', published_on: '2026-11-20' }],
})
const MANUAL = makeAchievement({
  id: 'an-4',
  source_kind: 'manual',
  ref: 'm-1',
  title: 'Visita del gobernador',
  dashboard_key: null,
  occurred_on: '2026-11-02',
})
const ALL = [UNTOLD, TOLD, DISMISSED, MANUAL]

function open(level: AccessLevel = 'editor', achievements = ALL) {
  mockApi('get', `${API}/achievements`, achievements)
  mockApi('get', `${API}/summary`, SUMMARY)
  renderApp(
    <Routes>
      <Route path="/d/communication/*" element={<CommunicationRoutes />} />
    </Routes>,
    {
      me: makeMe({ dashboards: { communication: level } }),
      route: '/d/communication/achievements',
    },
  )
  return userEvent.setup()
}

it('shows the three lanes with the counts of each month', async () => {
  open()
  const timeline = within(await screen.findByRole('region', { name: label('timeline.title') }))
  // November: two live achievements besides the dismissed October one, seven posts, two untold.
  expect(
    timeline.getByRole('columnheader', {
      name: label('timeline.month', { month: 'noviembre', achievements: 3, posts: 7, untold: 2 }),
    }),
  ).toBeInTheDocument()
  expect(
    timeline.getByRole('columnheader', {
      name: label('timeline.month', { month: 'octubre', achievements: 0, posts: 0, untold: 0 }),
    }),
  ).toBeInTheDocument()
  for (const lane of ['achievements', 'posts', 'untold']) {
    expect(timeline.getByRole('rowheader', { name: label(`timeline.lanes.${lane}`) })).toBeInTheDocument()
  }
})

it('lists untold achievements with their source, and what was set aside', async () => {
  open()
  const list = within(await screen.findByRole('table', { name: label('achievements.pending') }))
  expect(list.getByRole('row', { name: new RegExp('Plaza terminada Proyectos 10/11/2026 Sin contar') })).toBeInTheDocument()
  expect(list.getByRole('row', { name: new RegExp('Visita del gobernador Registrado a mano') })).toBeInTheDocument()
  expect(list.getByText(label('achievements.dismissedState', { reason: 'No es noticia' }))).toBeInTheDocument()
  // What is told already is in the timeline and on its post, not here.
  expect(list.queryByText('Meta de empleo')).not.toBeInTheDocument()
})

it('links an untold achievement to a post and it leaves the list', async () => {
  const user = open()
  mockApi('get', `${API}/posts`, { items: [makePost()], total: 1 })
  const put = mockApi('put', `${API}/posts/po-1/achievements`, makePost())
  await user.click((await screen.findAllByRole('button', { name: label('achievements.link') }))[0])
  const dialog = within(await screen.findByRole('dialog'))
  await user.click(await dialog.findByRole('button', { name: label('achievements.linkTo', { post: 'Se inauguró la plaza' }) }))
  await waitFor(() =>
    expect(put.map((request) => request.body)).toEqual([
      {
        achievements: [
          { source_kind: 'target_met', ref: 'pr-2' },
          { source_kind: 'project_finished', ref: 'pr-1' },
        ],
      },
    ]),
  )
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('a failed link shows the error in the dialog', async () => {
  const user = open()
  mockApi('get', `${API}/posts`, { items: [makePost()], total: 1 })
  mockApiError('put', `${API}/posts/po-1/achievements`, 409, 'achievement_dismissed')
  await user.click((await screen.findAllByRole('button', { name: label('achievements.link') }))[0])
  const dialog = within(await screen.findByRole('dialog'))
  await user.click(await dialog.findByRole('button', { name: /Vincular a/ }))
  expect(await dialog.findByText(t('errors.achievement_dismissed'))).toBeInTheDocument()
})

it('searches the posts, and says when none matches', async () => {
  const user = open()
  mockApi('get', `${API}/posts`, { items: [], total: 0 })
  await user.click((await screen.findAllByRole('button', { name: label('achievements.link') }))[0])
  expect(await screen.findByText(label('achievements.noPosts'))).toBeInTheDocument()
})

it('creates the post right there and links it', async () => {
  const user = open()
  mockApi('get', `${API}/posts`, { items: [], total: 0 })
  mockApi('get', `${API}/accounts`, [MUNICIPALITY])
  const created = makePost({ id: 'po-9', published_on: '2026-12-01' })
  const posted = mockApi('post', `${API}/posts`, created, 201)
  const put = mockApi('put', `${API}/posts/po-9/achievements`, created)
  await user.click((await screen.findAllByRole('button', { name: label('achievements.link') }))[0])
  await user.click(await screen.findByRole('button', { name: label('achievements.createPost') }))
  await user.type(await screen.findByRole('textbox', { name: new RegExp(label('postForm.url')) }), 'https://x.test/nueva')
  await user.click(button(t('app.save')))
  await waitFor(() => expect(posted).toHaveLength(1))
  await waitFor(() => expect(put).toHaveLength(1))
  expect(put[0].body).toEqual({ achievements: [{ source_kind: 'project_finished', ref: 'pr-1' }] })
})

it('going back from the new post form returns to the list of posts', async () => {
  const user = open()
  mockApi('get', `${API}/posts`, { items: [], total: 0 })
  mockApi('get', `${API}/accounts`, [MUNICIPALITY])
  await user.click((await screen.findAllByRole('button', { name: label('achievements.link') }))[0])
  await user.click(await screen.findByRole('button', { name: label('achievements.createPost') }))
  await user.click(await screen.findByRole('button', { name: t('app.cancel') }))
  expect(await screen.findByText(label('achievements.noPosts'))).toBeInTheDocument()
})

it('dismissing asks for a reason and cancel keeps it', async () => {
  const user = open()
  const posted = mockApi('post', `${API}/achievements/dismiss`, DISMISSED)
  await user.click((await screen.findAllByRole('button', { name: label('achievements.dismiss') }))[0])
  const dialog = within(await screen.findByRole('dialog'))
  await user.click(dialog.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(posted).toHaveLength(0)

  await user.click((await screen.findAllByRole('button', { name: label('achievements.dismiss') }))[0])
  const again = within(await screen.findByRole('dialog'))
  await user.type(again.getByRole('textbox', { name: new RegExp(label('achievements.reason')) }), ' No es noticia ')
  await user.click(again.getByRole('button', { name: label('achievements.dismiss') }))
  await waitFor(() =>
    expect(posted.map((request) => request.body)).toEqual([
      { source_kind: 'project_finished', ref: 'pr-1', reason: 'No es noticia' },
    ]),
  )
})

it('dismissing without a reason sends none, and a failure is shown', async () => {
  const user = open()
  mockApiError('post', `${API}/achievements/dismiss`, 404, 'achievement_unknown')
  await user.click((await screen.findAllByRole('button', { name: label('achievements.dismiss') }))[0])
  const dialog = within(await screen.findByRole('dialog'))
  await user.click(dialog.getByRole('button', { name: label('achievements.dismiss') }))
  expect(await dialog.findByText(t('errors.achievement_unknown'))).toBeInTheDocument()
})

it('restoring a dismissed one', async () => {
  const user = open()
  const restored = mockApi('post', `${API}/achievements/an-3/restore`, UNTOLD)
  await user.click(await screen.findByRole('button', { name: label('achievements.restore') }))
  await waitFor(() => expect(restored).toHaveLength(1))
})

it('a failed restore is shown', async () => {
  const user = open()
  mockApiError('post', `${API}/achievements/an-3/restore`, 500, 'boom')
  await user.click(await screen.findByRole('button', { name: label('achievements.restore') }))
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('creates a manual achievement', async () => {
  const user = open()
  const posted = mockApi('post', `${API}/achievements`, MANUAL, 201)
  await user.click(await screen.findByRole('button', { name: label('achievements.register') }))
  const dialog = within(await screen.findByRole('dialog'))
  await user.type(dialog.getByRole('textbox', { name: new RegExp(label('achievements.titleField')) }), ' Visita ')
  await user.click(dialog.getByRole('button', { name: t('app.save') }))
  await waitFor(() => expect(posted).toHaveLength(1))
  expect(posted[0].body).toMatchObject({ title: 'Visita' })
  expect((posted[0].body as { occurred_on: string }).occurred_on).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('a manual achievement that fails stays in the form, and cancel closes it', async () => {
  const user = open()
  mockApiError('post', `${API}/achievements`, 422, 'validation_error')
  await user.click(await screen.findByRole('button', { name: label('achievements.register') }))
  const dialog = within(await screen.findByRole('dialog'))
  await user.type(dialog.getByRole('textbox', { name: new RegExp(label('achievements.titleField')) }), 'X')
  await user.click(dialog.getByRole('button', { name: t('app.save') }))
  expect(await dialog.findByText(t('errors.validation_error'))).toBeInTheDocument()
  await user.click(dialog.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('says so when nothing is pending', async () => {
  open('editor', [TOLD])
  expect(await screen.findByText(label('achievements.nothingPending'))).toBeInTheDocument()
})

it('shows the error alert when the list fails', async () => {
  mockApiError('get', `${API}/achievements`, 500, 'boom')
  mockApi('get', `${API}/summary`, SUMMARY)
  renderApp(
    <Routes>
      <Route path="/d/communication/*" element={<CommunicationRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { communication: 'editor' } }), route: '/d/communication/achievements' },
  )
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('a viewer sees the lanes and the list without actions', async () => {
  open('viewer')
  await screen.findByRole('table', { name: label('achievements.pending') })
  expect(screen.queryByRole('button', { name: label('achievements.register') })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('achievements.link') })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('achievements.restore') })).not.toBeInTheDocument()
})

it('a year is chosen', async () => {
  const user = open()
  await user.selectOptions(await screen.findByRole('combobox', { name: t('app.year') }), '2025')
  await waitFor(() => expect(screen.getByRole('combobox', { name: t('app.year') })).toHaveValue('2025'))
})

// Load

it('the load tab explains the file and offers the template', async () => {
  mockApi('get', '/imports/dashboards/communication/kinds', [
    {
      kind: 'posts',
      name: 'Publicaciones',
      description: 'Una fila por publicación.',
      fields: [],
      templates: [],
    },
  ])
  mockApi('get', '/imports/dashboards/communication', { items: [], total: 0 })
  renderApp(
    <Routes>
      <Route path="/d/communication/*" element={<CommunicationRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { communication: 'editor' } }), route: '/d/communication/load' },
  )
  const card = within(await screen.findByRole('region', { name: 'Publicaciones' }))
  expect(card.getByText('Una fila por publicación.')).toBeInTheDocument()
  expect(card.getByRole('link', { name: t('imports.templateOf', { name: 'Publicaciones' }) })).toHaveAttribute(
    'href',
    expect.stringContaining('/kinds/posts/template.xlsx'),
  )
})

it('a viewer has no load tab and is not let into it', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  renderApp(
    <Routes>
      <Route path="/d/communication/*" element={<CommunicationRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { communication: 'viewer' } }), route: '/d/communication/load' },
  )
  await screen.findByRole('tab', { name: label('tabs.summary') })
  expect(screen.queryByRole('tab', { name: t('imports.tab') })).not.toBeInTheDocument()
})

it('the dialogs of an achievement close with Escape', async () => {
  const user = open()
  mockApi('get', `${API}/posts`, { items: [], total: 0 })
  await user.click((await screen.findAllByRole('button', { name: label('achievements.link') }))[0])
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(screen.getAllByRole('button', { name: label('achievements.dismiss') })[0])
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(screen.getByRole('button', { name: label('achievements.register') }))
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('a dismissed one with no reason shows a dash, and posts without text show their address', async () => {
  const user = open('editor', [{ ...DISMISSED, dismissed_reason: null }, UNTOLD])
  expect(await screen.findByText(label('achievements.dismissedState', { reason: '—' }))).toBeInTheDocument()
  mockApi('get', `${API}/posts`, { items: [makePost({ summary: '' })], total: 1 })
  await user.click(screen.getByRole('button', { name: label('achievements.link') }))
  expect(await screen.findByRole('button', { name: label('achievements.linkTo', { post: 'https://instagram.com/p/uno' }) })).toBeInTheDocument()
})

it('the posts that cannot be loaded are reported in the dialog', async () => {
  const user = open()
  mockApiError('get', `${API}/posts`, 500, 'boom')
  await user.click((await screen.findAllByRole('button', { name: label('achievements.link') }))[0])
  expect(await within(await screen.findByRole('dialog')).findByText(t('errors.generic'))).toBeInTheDocument()
})

it('the lanes are drawn even when the posts of the year cannot be counted', async () => {
  mockApi('get', `${API}/achievements`, ALL)
  mockApiError('get', `${API}/summary`, 500, 'boom')
  renderApp(
    <Routes>
      <Route path="/d/communication/*" element={<CommunicationRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { communication: 'editor' } }), route: '/d/communication/achievements' },
  )
  const timeline = within(await screen.findByRole('region', { name: label('timeline.title') }))
  expect(
    timeline.getByRole('columnheader', {
      name: label('timeline.month', { month: 'noviembre', achievements: 3, posts: 0, untold: 2 }),
    }),
  ).toBeInTheDocument()
})
