import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import App from '../../App'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import type { PublicSurvey } from './api'
import { deviceNumber, rememberAnswered, wasAnswered } from './device'

const API = '/public/noetinger/surveys'
const ONE = `${API}/barrio24`
const SURVEY: PublicSurvey = {
  slug: 'noetinger',
  name: 'Noetinger',
  title: '¿Cómo está tu barrio?',
  intro: 'Son dos minutos.',
  closes_on: '2026-12-15',
  questions: [
    { id: 'qu-1', kind: 'rating', text: '¿Y la limpieza?', options: [] },
    {
      id: 'qu-2',
      kind: 'choice',
      text: '¿Qué falta?',
      options: [
        { id: 'op-1', text: 'Árboles' },
        { id: 'op-2', text: 'Luces' },
      ],
    },
  ],
  zones: [
    { id: 'zo-1', name: 'Centro' },
    { id: 'zo-2', name: 'Norte' },
  ],
}
const label = (key: string, options = {}) => t(`public.surveys.${key}`, options)
const send = () => screen.getByRole('button', { name: label('send') })
const pick = (question: RegExp, answer: string) =>
  within(screen.getByRole('group', { name: question })).getByRole('radio', { name: answer })

async function open(survey = SURVEY) {
  mockApi('get', ONE, survey)
  renderApp(<App />, { me: null, route: '/p/noetinger/encuestas/barrio24' })
  await screen.findByRole('heading', { name: survey.title, level: 1 })
  return userEvent.setup()
}

beforeEach(() => {
  window.localStorage.clear()
  vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined)
})
afterEach(() => vi.restoreAllMocks())

it('sends what was answered, of nobody, and thanks', async () => {
  const sent = mockApi('post', `${ONE}/responses`, null, 204)
  const user = await open()
  expect(screen.getByText(new RegExp(label('until', { date: '15/12/2026' })))).toBeInTheDocument()
  expect(send()).toBeDisabled()

  await user.click(pick(/limpieza/, t('surveys.ratings.2')))
  await user.click(pick(/falta/, 'Luces'))
  await user.selectOptions(screen.getByLabelText(label('zone')), 'zo-2')
  expect(screen.getByText(label('progress', { count: 2, total: 2 }))).toBeInTheDocument()
  await user.click(send())

  const heading = await screen.findByRole('heading', { name: label('thanks') })
  await waitFor(() => expect(heading).toHaveFocus())
  expect(sent[0].body).toEqual({
    device: deviceNumber(),
    website: '',
    zone_id: 'zo-2',
    answers: [
      { question_id: 'qu-1', rating: 2 },
      { question_id: 'qu-2', option_id: 'op-2' },
    ],
  })
  expect(wasAnswered('barrio24')).toBe(true)
})

it('nothing is compulsory, and an answer can be taken back', async () => {
  const sent = mockApi('post', `${ONE}/responses`, null, 204)
  const user = await open({ ...SURVEY, zones: [], intro: '', closes_on: null })
  expect(screen.queryByLabelText(label('zone'))).not.toBeInTheDocument()
  await user.click(pick(/limpieza/, t('surveys.ratings.5')))
  await user.click(pick(/falta/, 'Árboles'))
  await user.click(screen.getByRole('button', { name: label('clearNamed', { number: 1 }) }))
  expect(pick(/limpieza/, t('surveys.ratings.5'))).not.toBeChecked()
  await user.click(send())
  await screen.findByRole('heading', { name: label('thanks') })
  expect(sent[0].body).toMatchObject({
    zone_id: null,
    answers: [{ question_id: 'qu-2', option_id: 'op-1' }],
  })
})

it('keeps what was answered when it cannot be sent, and says why', async () => {
  mockApiError('post', `${ONE}/responses`, 429, 'too_many_answers')
  const user = await open()
  await user.click(pick(/limpieza/, t('surveys.ratings.3')))
  await user.click(send())
  expect(await screen.findByText(t('errors.too_many_answers'))).toBeInTheDocument()
  expect(pick(/limpieza/, t('surveys.ratings.3'))).toBeChecked()
  expect(send()).toBeEnabled()
  expect(wasAnswered('barrio24')).toBe(false)
})

it('what fills in every field is told apart from people', async () => {
  const sent = mockApi('post', `${ONE}/responses`, null, 204)
  const user = await open()
  const trap = document.querySelector<HTMLInputElement>('input[name=website]')!
  expect(trap.tabIndex).toBe(-1)
  fireEvent.change(trap, { target: { value: 'https://spam.test' } })
  await user.click(pick(/limpieza/, t('surveys.ratings.3')))
  await user.click(send())
  await screen.findByRole('heading', { name: label('thanks') })
  expect(sent[0].body).toMatchObject({ website: 'https://spam.test' })
})

it('who already answered is told so, here or by the server', async () => {
  mockApiError('post', `${ONE}/responses`, 409, 'already_answered')
  const user = await open()
  await user.click(pick(/limpieza/, t('surveys.ratings.3')))
  await user.click(send())
  expect(await screen.findByRole('heading', { name: label('already') })).toBeInTheDocument()
  expect(wasAnswered('barrio24')).toBe(true)
})

it('coming back to one already answered does not ask again', async () => {
  rememberAnswered('barrio24')
  await open()
  expect(screen.getByRole('heading', { name: label('already') })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('send') })).not.toBeInTheDocument()
})

it('one that closed says so', async () => {
  mockApiError('get', ONE, 404, 'not_found')
  renderApp(<App />, { me: null, route: '/p/noetinger/encuestas/barrio24' })
  expect(await screen.findByText(label('closedTitle'))).toBeInTheDocument()
})

it('the public page shows those open, and nothing when there is none', async () => {
  const site = {
    slug: 'noetinger',
    name: 'Noetinger',
    kind: 'municipality',
    small_count_threshold: 5,
    dashboards: [],
    indicators: [],
    contents: {},
    datasets: [],
    reports: [],
    catalog_datasets: 0,
  }
  mockApi('get', '/public/noetinger', site)
  mockApi('get', API, [
    { code: 'barrio24', title: 'Tu barrio', closes_on: '2026-12-15' },
    { code: 'plazas22', title: 'Plazas', closes_on: null },
  ])
  renderApp(<App />, { me: null, route: '/p/noetinger' })
  const section = within(await screen.findByRole('region', { name: label('sectionTitle') }))
  expect(section.getByRole('link', { name: 'Tu barrio' })).toHaveAttribute(
    'href',
    '/p/noetinger/encuestas/barrio24',
  )
  expect(section.getAllByText(/^Hasta el/)).toHaveLength(1)
})

it('a browser has one number, made up and kept', () => {
  const number = deviceNumber()
  expect(number).toMatch(/^[0-9a-f]{32}$/)
  expect(deviceNumber()).toBe(number)
  window.localStorage.clear()
  expect(deviceNumber()).not.toBe(number)
})

it('a browser that keeps nothing can still answer', () => {
  for (const method of ['getItem', 'setItem'] as const) {
    vi.spyOn(Storage.prototype, method).mockImplementation(() => {
      throw new Error('blocked')
    })
  }
  expect(deviceNumber()).toMatch(/^[0-9a-f]{32}$/)
  expect(() => rememberAnswered('barrio24')).not.toThrow()
  expect(wasAnswered('barrio24')).toBe(false)
})
