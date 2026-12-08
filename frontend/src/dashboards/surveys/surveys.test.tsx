import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { moved } from './draft'
import SurveysRoutes from './routes'
import { DRAFT, makeSurvey, RESULTS, ROW, SUMMARY } from './testData'
import type { Survey } from './types'

const API = '/dashboards/surveys'
const ONE = `${API}/surveys/su-1`
const label = (key: string, options = {}) => t(`surveys.${key}`, options)
const button = (name: string) => screen.getByRole('button', { name })
const field = (name: string) => screen.getByRole('textbox', { name })

function open(path = '', level: AccessLevel = 'admin') {
  renderApp(
    <Routes>
      <Route path="/d/surveys/*" element={<SurveysRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { surveys: level } }), route: `/d/surveys${path}` },
  )
  return userEvent.setup()
}

function openSurvey(overrides: Partial<Survey> = {}, level: AccessLevel = 'admin') {
  mockApi('get', ONE, makeSurvey(overrides))
  mockApi('get', `${ONE}/results`, RESULTS)
  return open('/surveys/su-1', level)
}

// Summary

it('the summary says what residents think of each service, and what is open', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  open()
  const topics = within(await screen.findByRole('table', { name: label('summary.topics') }))
  expect(topics.getByRole('row', { name: /Limpieza/ })).toHaveTextContent('62,5 %3,7136')
  expect(topics.getByRole('row', { name: /Salud/ })).toHaveTextContent(
    `${label('summary.few')}${t('app.none')}3`,
  )
  const surveys = within(screen.getByRole('table', { name: label('summary.open') }))
  expect(surveys.getByRole('link', { name: ROW.title })).toHaveAttribute(
    'href',
    '/d/surveys/surveys/su-1',
  )
})

it('the summary invites to make the first one, and reports a failure', async () => {
  mockApi('get', `${API}/summary`, { ...SUMMARY, responses: 0, topics: [], open: [] })
  open()
  expect(await screen.findByText(label('summary.empty'))).toBeInTheDocument()
})

it('reports a summary that cannot be loaded', async () => {
  mockApiError('get', `${API}/summary`, 500, 'boom')
  open()
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

// List and sections

it('lists the surveys, searched by title and state', async () => {
  const closed = {
    ...ROW,
    id: 'su-2',
    title: 'Plazas',
    state: 'closed',
    closed_at: '2026-10-30T12:00:00Z',
  }
  const requests = mockApi('get', `${API}/surveys`, { items: [ROW, closed], total: 2 })
  const user = open('/surveys')
  const row = await screen.findByRole('row', { name: /tu barrio/ })
  expect(row).toHaveTextContent(`${label('states.open')}02/11/202615/12/202612`)
  expect(screen.getByRole('row', { name: /Plazas/ })).toHaveTextContent('30/10/2026')

  await user.selectOptions(screen.getByLabelText(label('list.state')), 'open')
  await user.type(screen.getByPlaceholderText(label('list.searchHint')), 'barrio')

  await waitFor(() => {
    const asked = requests.at(-1)!.url.searchParams
    expect([asked.get('state'), asked.get('q')]).toEqual(['open', 'barrio'])
  })
})

it('says so when there is none, or none like that', async () => {
  mockApi('get', `${API}/surveys`, { items: [], total: 0 })
  const user = open('/surveys', 'viewer')
  expect(await screen.findByText(label('list.empty'))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('list.create') })).not.toBeInTheDocument()
  await user.selectOptions(screen.getByLabelText(label('list.state')), 'draft')
  expect(await screen.findByText(label('list.noMatches'))).toBeInTheDocument()
})

it('reports a list that cannot be loaded', async () => {
  mockApiError('get', `${API}/surveys`, 500, 'boom')
  open('/surveys')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('moves between sections, and keeps the parameters for who administers', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  mockApi('get', `${API}/surveys`, { items: [ROW], total: 1 })
  const user = open()
  await user.click(screen.getByRole('tab', { name: label('tabs.surveys') }))
  expect(await screen.findByPlaceholderText(label('list.searchHint'))).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: label('tabs.parameters') }))
  await waitFor(() =>
    expect(screen.queryByPlaceholderText(label('list.searchHint'))).not.toBeInTheDocument(),
  )
  await user.click(screen.getByRole('tab', { name: label('tabs.summary') }))
  expect(await screen.findByRole('table', { name: label('summary.topics') })).toBeInTheDocument()
})

it('whoever only reads has no parameters and writes no surveys', async () => {
  open('/surveys/new', 'viewer')
  expect(await screen.findByText(t('dashboards.forbiddenTitle'))).toBeInTheDocument()
  expect(screen.queryByRole('tab', { name: label('tabs.parameters') })).not.toBeInTheDocument()
})

// Writing one

const question = (number: number) =>
  within(screen.getByRole('region', { name: label('form.question', { number }) }))

it('writes a survey with its questions in order', async () => {
  const created = mockApi('post', `${API}/surveys`, makeSurvey(DRAFT), 201)
  mockApi('get', ONE, makeSurvey(DRAFT))
  const user = open('/surveys/new', 'editor')
  await screen.findByRole('textbox', { name: label('form.title') })
  await user.type(field(label('form.title')), 'Servicios')
  await user.type(field(label('form.intro')), 'Dos minutos.')
  await user.type(field(label('form.closesOn')), '15/12/2026')
  await user.click(screen.getByRole('switch', { name: new RegExp(label('form.listed')) }))
  await user.click(screen.getByRole('switch', { name: new RegExp(label('form.asksZone')) }))
  await user.type(question(1).getByRole('textbox', { name: label('form.text') }), '¿Y la limpieza?')
  await user.selectOptions(question(1).getByLabelText(label('form.topic')), 'cleaning')

  await user.click(button(label('form.addQuestion')))
  await user.type(question(2).getByRole('textbox', { name: label('form.text') }), '¿Qué falta?')
  await user.click(question(2).getByRole('radio', { name: label('kinds.choice') }))
  const option = (number: number) =>
    question(2).getByRole('textbox', { name: label('form.option', { number }) })
  // Two at least.
  expect(question(2).getByRole('button', { name: label('form.removeOption', { number: 1 }) })).toBeDisabled()
  await user.click(question(2).getByRole('button', { name: label('form.addOption') }))
  await user.type(option(1), 'Nada')
  await user.type(option(2), 'Árboles')
  await user.type(option(3), 'Luces')
  await user.click(question(2).getByRole('button', { name: label('form.removeOption', { number: 1 }) }))
  await user.click(button(label('form.moveUp', { number: 2 })))
  await user.click(button(label('form.save')))

  await screen.findByRole('heading', { name: ROW.title })
  expect(created[0].body).toEqual({
    title: 'Servicios',
    intro: 'Dos minutos.',
    closes_on: '2026-12-15',
    is_listed: false,
    asks_zone: true,
    questions: [
      { kind: 'choice', text: '¿Qué falta?', options: ['Árboles', 'Luces'] },
      { kind: 'rating', text: '¿Y la limpieza?', topic: 'cleaning' },
    ],
  })
})

it('goes on writing a draft, and keeps it when it cannot be saved', async () => {
  const user = openSurvey(DRAFT)
  await user.click(await screen.findByRole('button', { name: t('app.edit') }))
  expect(question(2).getByRole('textbox', { name: label('form.option', { number: 2 }) })).toHaveValue('Luces')
  await user.click(button(label('form.moveDown', { number: 2 })))
  await user.click(button(label('form.removeQuestion', { number: 1 })))
  await user.type(field(label('form.title')), ' 2')
  mockApiError('put', ONE, 409, 'survey_not_draft')
  await user.click(button(label('form.save')))
  expect(await screen.findByText(t('errors.survey_not_draft'))).toBeInTheDocument()

  const saved = mockApi('put', ONE, makeSurvey(DRAFT))
  await user.click(button(label('form.save')))

  await screen.findByRole('region', { name: label('detail.actions') })
  expect(saved[0].body).toMatchObject({
    title: '¿Cómo está tu barrio? 2',
    closes_on: null,
    questions: [
      { kind: 'rating', text: '¿Y el club?', topic: null },
      { kind: 'choice', text: '¿Qué falta?', options: ['Árboles', 'Luces'] },
    ],
  })
})

it('leaves the draft as it was', async () => {
  const user = openSurvey(DRAFT)
  await user.click(await screen.findByRole('button', { name: t('app.edit') }))
  await user.click(button(t('app.cancel')))
  expect(await screen.findByText(label('detail.rating'))).toBeInTheDocument()
  expect(screen.getByText('Árboles · Luces')).toBeInTheDocument()
})

it('asks ten questions and offers ten options at most', async () => {
  const user = open('/surveys/new')
  await screen.findByRole('textbox', { name: label('form.title') })
  for (let number = 2; number <= 10; number++) await user.click(button(label('form.addQuestion')))
  expect(screen.queryByRole('button', { name: label('form.addQuestion') })).not.toBeInTheDocument()
  await user.click(question(1).getByRole('radio', { name: label('kinds.choice') }))
  for (let number = 3; number <= 10; number++) {
    await user.click(question(1).getByRole('button', { name: label('form.addOption') }))
  }
  expect(question(1).queryByRole('button', { name: label('form.addOption') })).toBeNull()
})

it('moves a thing in a list', () => {
  expect(moved(['a', 'b', 'c'], 0, 1)).toEqual(['b', 'a', 'c'])
  expect(moved(['a', 'b', 'c'], 2, 0)).toEqual(['c', 'a', 'b'])
})

// Opening, closing, repeating and deleting

it('is opened after saying that what it asks will not change', async () => {
  const opened = mockApi('post', `${ONE}/opening`, makeSurvey())
  const user = openSurvey(DRAFT)
  await user.click(await screen.findByRole('button', { name: label('detail.open') }))
  expect(await screen.findByText(label('detail.openConfirm'))).toBeInTheDocument()
  await user.click(button(t('app.cancel')))
  expect(opened).toHaveLength(0)

  await user.click(button(label('detail.open')))
  mockApi('get', ONE, makeSurvey())
  await user.click(
    within(await screen.findByRole('dialog')).getByRole('button', { name: label('detail.open') }),
  )

  expect(await screen.findByRole('img', { name: t('share.qr') })).toBeInTheDocument()
  expect(opened).toHaveLength(1)
})

it('one without questions is not opened', async () => {
  openSurvey({ ...DRAFT, questions: [] })
  expect(await screen.findByText(label('detail.noQuestions'))).toBeInTheDocument()
  expect(button(label('detail.open'))).toBeDisabled()
})

it('whoever loads data writes it, and waits for who administers', async () => {
  openSurvey(DRAFT, 'editor')
  expect(await screen.findByText(label('detail.adminOpens'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('detail.open') })).not.toBeInTheDocument()
  expect(button(label('detail.remove'))).toBeInTheDocument()
})

it('whoever only reads sees it without touching it', async () => {
  openSurvey({}, 'viewer')
  expect(await screen.findByRole('heading', { name: label('results.title') })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: label('detail.actions') })).not.toBeInTheDocument()
})

it('while open its last day changes, or whether it is listed', async () => {
  const user = openSurvey()
  await user.click(await screen.findByRole('button', { name: label('detail.settings') }))
  const dialog = within(await screen.findByRole('dialog'))
  await user.clear(dialog.getByRole('textbox', { name: label('form.closesOn') }))
  await user.click(dialog.getByRole('switch', { name: new RegExp(label('form.listed')) }))
  mockApiError('patch', ONE, 409, 'survey_not_open')
  await user.click(dialog.getByRole('button', { name: t('app.save') }))
  expect(await dialog.findByText(t('errors.survey_not_open'))).toBeInTheDocument()

  const changed = mockApi('patch', ONE, makeSurvey())
  await user.click(dialog.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(changed[0].body).toEqual({ closes_on: null, is_listed: false })

  await user.click(button(label('detail.settings')))
  await user.click(await screen.findByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await user.click(button(label('detail.settings')))
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(changed).toHaveLength(1)
})

it('one without a last day is open until it is closed', async () => {
  const closed = mockApi('post', `${ONE}/closing`, makeSurvey())
  const user = openSurvey({ closes_on: null })
  expect(await screen.findByText(label('detail.noEnd'))).toBeInTheDocument()
  await user.click(button(label('detail.close')))
  mockApi('get', ONE, makeSurvey({ state: 'closed', closed_at: '2026-11-20T12:00:00Z' }))
  await answerConfirm(user, true)
  expect(await screen.findByText(label('states.closed'))).toBeInTheDocument()
  expect(closed).toHaveLength(1)
  expect(screen.getByText('20/11/2026')).toBeInTheDocument()
  expect(screen.queryByRole('img', { name: t('share.qr') })).not.toBeInTheDocument()
})

it('says that nobody can answer without a public page', async () => {
  openSurvey({ path: null })
  expect(await screen.findByText(label('detail.noPage'))).toBeInTheDocument()
})

it('a copy opens to be changed, and a failed one says why', async () => {
  const user = openSurvey({ state: 'closed', closed_at: '2026-11-20T12:00:00Z' })
  mockApiError('post', `${ONE}/copies`, 403, 'forbidden')
  await user.click(await screen.findByRole('button', { name: label('detail.copy') }))
  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()

  const copy = makeSurvey({ ...DRAFT, id: 'su-9', title: 'La copia' })
  mockApi('post', `${ONE}/copies`, copy, 201)
  mockApi('get', `${API}/surveys/su-9`, copy)
  await user.click(button(label('detail.copy')))
  expect(await screen.findByRole('heading', { name: 'La copia' })).toBeInTheDocument()
})

it('is deleted with its answers, after saying how many', async () => {
  const deleted = mockApi('delete', ONE, null, 204)
  mockApi('get', `${API}/surveys`, { items: [], total: 0 })
  const user = openSurvey()
  await user.click(await screen.findByRole('button', { name: label('detail.remove') }))
  expect(await screen.findByText(label('detail.removeConfirm', { count: 12 }))).toBeInTheDocument()
  await answerConfirm(user, false)
  expect(deleted).toHaveLength(0)
  await user.click(button(label('detail.remove')))
  await answerConfirm(user, true)
  expect(await screen.findByText(label('list.empty'))).toBeInTheDocument()
  expect(deleted).toHaveLength(1)
})

it('says that a survey is not there', async () => {
  mockApiError('get', ONE, 404, 'not_found')
  open('/surveys/su-1')
  expect(await screen.findByText(t('errors.not_found'))).toBeInTheDocument()
})

// Results

it('adds up each question and compares the zones, hiding those with few answers', async () => {
  openSurvey()
  const results = within(await screen.findByRole('region', { name: label('results.title') }))
  expect(await results.findByText(new RegExp(label('results.count', { count: 12 })))).toBeInTheDocument()
  expect(results.getByText('60 %')).toBeInTheDocument()
  expect(results.getByText('3,67')).toBeInTheDocument()
  expect(results.getByRole('link', { name: label('results.download') })).toHaveAttribute(
    'href',
    `/api${ONE}/results.csv`,
  )
  const user = userEvent.setup()
  await user.click(results.getAllByRole('button', { name: t('app.chart.showTable') })[0])
  expect(results.getByRole('row', { name: /Muy bien/ })).toHaveTextContent('Muy bien5')

  const zones = within(results.getByRole('table', { name: label('results.byZone') }))
  const hidden = t('geo.breakdown.hidden')
  expect(zones.getByRole('row', { name: /Centro/ })).toHaveTextContent(`Centro750 %${hidden}`)
  expect(zones.getByRole('row', { name: /No lo dijeron/ })).toHaveTextContent(
    `${label('results.noZone')}${hidden}${hidden}${hidden}`,
  )
  expect(zones.getByText(label('results.question', { number: 3 }))).toBeInTheDocument()
})

it('shows nothing until enough residents answered', async () => {
  openSurvey()
  mockApi('get', `${ONE}/results`, {
    responses: 3,
    threshold: 5,
    enough: false,
    questions: [],
    zones: [],
  })
  expect(await screen.findByText(label('results.tooFew', { count: 5 }))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('results.download') })).not.toBeInTheDocument()
})

it('reports results that cannot be loaded', async () => {
  openSurvey()
  mockApiError('get', `${ONE}/results`, 500, 'boom')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})
