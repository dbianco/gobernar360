import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import type { AccessLevel } from '../../platform/types'
import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import JobsRoutes from './routes'
import {
  BAKERY,
  FACTORY,
  HIDDEN,
  HUGO,
  JUANA,
  makeApplication,
  makeOffer,
  NOBODY,
  ROWS,
  SUMMARY,
} from './testData'
import type { Application, Offer } from './types'

const API = '/dashboards/jobs'
const OFFER = `${API}/offers/of-1`
const APPLICANT = `${API}/applicants/ap-1`
const label = (key: string, options = {}) => t(`jobs.${key}`, options)
const button = (name: string) => screen.getByRole('button', { name })
const query = (request: { url: URL }) => Object.fromEntries(request.url.searchParams)

function open(path = '', level: AccessLevel = 'editor') {
  renderApp(
    <Routes>
      <Route path="/d/jobs/*" element={<JobsRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { jobs: level } }), route: `/d/jobs${path}` },
  )
  return userEvent.setup()
}

function openOffer(
  overrides: Partial<Offer> = {},
  applications: Application[] = [makeApplication()],
  level: AccessLevel = 'editor',
) {
  mockApi('get', OFFER, makeOffer(overrides))
  mockApi('get', `${OFFER}/applications`, applications)
  return open('/offers/of-1', level)
}

// Summary

it('the summary says how many, and who offers without naming who must not be', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  const user = open()
  expect(await screen.findByText('3 puestos. 1 vencida sin cerrar')).toBeInTheDocument()
  expect(screen.getByText('31 postulaciones')).toBeInTheDocument()
  const employers = within(screen.getByRole('table', { name: label('summary.employers') }))
  expect(employers.getByRole('row', { name: 'Panadería La Espiga 2 3 1' })).toBeInTheDocument()
  expect(employers.getByText(t('parties.restricted'))).toBeInTheDocument()

  const hired = screen.getByRole('region', { name: label('summary.monthly.hired') })
  await user.click(within(hired).getByRole('button', { name: t('app.chart.showTable') }))
  expect(within(hired).getByRole('row', { name: `${t('status.months.2')} 8` })).toBeVisible()
  expect(screen.getByRole('link', { name: label('summary.download') })).toHaveAttribute(
    'href',
    expect.stringContaining('/export/offers.csv?year='),
  )
})

it('a year is chosen, and one with nothing says where to start', async () => {
  const requests = mockApi('get', `${API}/summary`, {
    ...SUMMARY,
    open_offers: 0,
    expired: 0,
    offers: 0,
    applications: 0,
    employers: [],
  })
  const user = open()
  expect(await screen.findByRole('link', { name: label('summary.goToOffers') })).toHaveAttribute(
    'href',
    '/d/jobs/offers',
  )
  await user.selectOptions(screen.getByRole('combobox', { name: t('app.year') }), '2025')
  await waitFor(() => expect(requests.map(query)).toContainEqual({ year: '2025' }))
})

it('offers of other years still open are told without employers of this one', async () => {
  mockApi('get', `${API}/summary`, { ...SUMMARY, expired: 0, employers: [] })
  open('', 'viewer')
  expect(await screen.findByText('3 puestos')).toBeInTheDocument()
  expect(screen.queryByRole('table', { name: label('summary.employers') })).toBeNull()
})

it('reports a summary that cannot be loaded', async () => {
  mockApiError('get', `${API}/summary`, 500, 'boom')
  open()
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

// Offers

it('lists those that can be applied to, and searches the rest', async () => {
  const requests = mockApi('get', `${API}/offers`, {
    items: [makeOffer(), makeOffer({ id: 'of-2', title: 'Costurera', employer: HIDDEN, closes_on: null })],
    total: 2,
  })
  const user = open('/offers', 'viewer')
  const table = within(await screen.findByRole('table', { name: label('offers.tableLabel') }))
  expect(table.getByRole('link', { name: 'Ayudante de panadería' })).toHaveAttribute(
    'href',
    '/d/jobs/offers/of-1',
  )
  expect(table.getByText(t('parties.restricted'))).toBeInTheDocument()
  expect(requests[0] && query(requests[0])).toMatchObject({ state: 'open' })
  expect(screen.queryByRole('button', { name: label('offers.create') })).toBeNull()

  await user.selectOptions(screen.getByRole('combobox', { name: label('offers.state') }), '')
  await user.type(screen.getByRole('searchbox'), 'c')
  await waitFor(() => {
    const last = query(requests[requests.length - 1])
    expect(last.q).toBe('c')
    expect(last.state).toBeUndefined()
  })
})

it('tells nothing open from a search that finds nothing, and reports a failure', async () => {
  mockApi('get', `${API}/offers`, { items: [], total: 0 })
  const user = open('/offers')
  expect(await screen.findByText(label('offers.empty'))).toBeInTheDocument()
  await user.type(screen.getByRole('searchbox'), 'x')
  expect(await screen.findByText(label('offers.noMatches'))).toBeInTheDocument()
  mockApiError('get', `${API}/offers`, 500, 'boom')
  await user.type(screen.getByRole('searchbox'), 'y')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('an offer is made with its employer and opened', async () => {
  mockApi('get', `${API}/offers`, { items: [], total: 0 })
  mockApi('get', `${API}/employers`, [BAKERY, FACTORY])
  mockApi('get', OFFER, makeOffer({ applications: NOBODY }))
  mockApi('get', `${OFFER}/applications`, [])
  const posted = mockApi('post', `${API}/offers`, makeOffer(), 201)
  const user = open('/offers')
  await user.click(await screen.findByRole('button', { name: label('offers.create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.click(form.getByRole('combobox', { name: new RegExp(label('offerForm.employer')) }))
  await user.click(await screen.findByRole('option', { name: /Metalúrgica/ }))
  await user.type(form.getByRole('textbox', { name: new RegExp(label('offerForm.title')) }), 'Tornero')
  await user.type(form.getByRole('textbox', { name: label('offerForm.requirements') }), 'Taller')
  await user.type(form.getByRole('textbox', { name: label('offerForm.description') }), 'Turnos')
  const openings = form.getByRole('textbox', { name: new RegExp(label('offerForm.openings')) })
  await user.clear(openings)
  await user.type(openings, '3')
  await user.click(form.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(posted).toHaveLength(1))
  expect(posted[0].body).toMatchObject({
    employer: { dashboard_key: 'economic', kind: 'actor', ref: 'ac-2' },
    title: 'Tornero',
    requirements: 'Taller',
    description: 'Turnos',
    openings: 3,
    closes_on: null,
  })
  expect(await screen.findByRole('heading', { name: 'Ayudante de panadería' })).toBeInTheDocument()
})

it('says why an offer was refused, and can be given up', async () => {
  mockApi('get', `${API}/employers`, [])
  mockApiError('patch', OFFER, 422, 'personal_data')
  const user = openOffer()
  await user.click(await screen.findByRole('button', { name: t('app.edit') }))
  const form = within(await screen.findByRole('dialog'))
  await user.click(form.getByRole('button', { name: t('app.save') }))
  expect(await form.findByRole('alert')).toBeInTheDocument()
  await user.click(form.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

it('somebody who may not be known stays the employer unless another is chosen', async () => {
  mockApi('get', `${API}/employers`, [BAKERY])
  const patched = mockApi('patch', OFFER, makeOffer())
  const user = openOffer({ employer: HIDDEN })
  await user.click(await screen.findByRole('button', { name: t('app.edit') }))
  const form = within(await screen.findByRole('dialog'))
  expect(form.getByText(t('parties.restricted'))).toBeInTheDocument()
  await user.click(form.getByRole('button', { name: t('app.save') }))
  await waitFor(() => expect(patched).toHaveLength(1))
  expect(patched[0].body).not.toHaveProperty('employer')
  expect(patched[0].body).toMatchObject({ title: 'Ayudante de panadería', closes_on: '2026-12-20' })
})

it('is filled, closed and opened again', async () => {
  const patched = mockApi('patch', OFFER, makeOffer())
  const user = openOffer()
  await user.click(await screen.findByRole('button', { name: label('offer.fill') }))
  await waitFor(() => expect(patched).toHaveLength(1))
  mockApi('get', OFFER, makeOffer({ state: 'filled', ended_on: '2026-11-20' }))
  await user.click(button(label('offer.close')))
  await user.click(await screen.findByRole('button', { name: label('offer.reopen') }))
  await waitFor(() =>
    expect(patched.map((request) => request.body)).toEqual([
      { state: 'filled' },
      { state: 'closed' },
      { state: 'open' },
    ]),
  )
  // Nobody is added to what is over.
  expect(screen.queryByRole('button', { name: label('offer.addApplicant') })).toBeNull()
  expect(screen.getByText('20/11/2026')).toBeInTheDocument()
})

it('what nobody closed in time says what to do, and one with no applicants can be deleted', async () => {
  mockApi('get', `${API}/offers`, { items: [], total: 0 })
  const deleted = mockApi('delete', OFFER, undefined, 204)
  const user = openOffer({ state: 'expired', applications: NOBODY }, [])
  expect(await screen.findByText(label('offer.expired'))).toBeInTheDocument()
  expect(await screen.findByText(label('offer.nobody'))).toBeInTheDocument()
  await user.click(button(t('app.delete')))
  await answerConfirm(user, false)
  await user.click(button(t('app.delete')))
  await answerConfirm(user, true)
  expect(await screen.findByText(label('offers.empty'))).toBeInTheDocument()
  expect(deleted).toHaveLength(1)
})

it('a viewer reads how many applied and asks for nobody', async () => {
  const applications = mockApi('get', `${OFFER}/applications`, [])
  mockApi('get', OFFER, makeOffer())
  open('/offers/of-1', 'viewer')
  expect(
    await screen.findByText('Se postularon 3 personas. Convocadas: 1. Contratadas: 1.'),
  ).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: t('app.edit') })).toBeNull()
  expect(applications).toHaveLength(0)
})

it('reports an offer or its applicants that cannot be loaded', async () => {
  mockApi('get', OFFER, makeOffer())
  mockApiError('get', `${OFFER}/applications`, 500, 'boom')
  open('/offers/of-1')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('reports an offer that does not exist', async () => {
  mockApiError('get', OFFER, 404, 'not_found')
  open('/offers/of-1')
  expect(await screen.findByRole('alert')).toBeInTheDocument()
})

// Applications

it('how each application went is said where it is read', async () => {
  const patched = mockApi('patch', `${API}/applications/pl-1`, makeApplication({ state: 'called' }))
  const user = openOffer({}, [
    makeApplication(),
    makeApplication({ id: 'pl-2', applicant: HUGO, state: 'hired', state_on: '2026-11-18' }),
  ])
  const table = within(await screen.findByRole('table', { name: label('applications.ofOffer') }))
  expect(table.getByRole('link', { name: 'Pérez, Juana' })).toHaveAttribute(
    'href',
    '/d/jobs/applicants/ap-1',
  )
  expect(table.getByText('3537 400100')).toBeInTheDocument()
  expect(table.getByText(label('applications.since', { date: '18/11/2026' }))).toBeInTheDocument()
  await user.selectOptions(
    table.getByRole('combobox', { name: label('applications.stateOf', { name: 'Pérez, Juana' }) }),
    label('applicationStates.called'),
  )
  await waitFor(() => expect(patched.map((one) => one.body)).toEqual([{ state: 'called' }]))
})

it('one loaded by mistake is deleted after confirming, and a failure is told', async () => {
  mockApiError('delete', `${API}/applications/pl-1`, 500, 'boom')
  const user = openOffer()
  const name = label('applications.deleteNamed', { name: 'Pérez, Juana' })
  await user.click(await screen.findByRole('button', { name }))
  await answerConfirm(user, false)
  await user.click(button(name))
  await answerConfirm(user, true)
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('somebody already loaded applies with one button', async () => {
  const requests = mockApi('get', `${API}/applicants`, { items: ROWS, total: 11 })
  const posted = mockApi('post', `${OFFER}/applications`, makeApplication(), 201)
  const user = openOffer()
  await user.click(await screen.findByRole('button', { name: label('offer.addApplicant') }))
  const panel = within(await screen.findByRole('region', { name: label('add.title') }))
  expect(await panel.findByText(label('add.already'))).toBeInTheDocument()
  expect(panel.getByText(label('add.more', { count: 9 }))).toBeInTheDocument()
  await user.click(panel.getByRole('button', { name: label('add.applyNamed', { name: 'Arias, Hugo' }) }))
  await waitFor(() => expect(posted.map((one) => one.body)).toEqual([{ applicant_id: 'ap-2' }]))
  await user.type(panel.getByRole('searchbox'), 'h')
  await waitFor(() => expect(query(requests[requests.length - 1])).toMatchObject({ q: 'h' }))
  await user.click(panel.getByRole('button', { name: label('add.close') }))
  expect(screen.queryByRole('region', { name: label('add.title') })).toBeNull()
})

it('somebody new is loaded and applies at once', async () => {
  mockApi('get', `${API}/applicants`, { items: [], total: 0 })
  const created = mockApi('post', `${API}/applicants`, JUANA, 201)
  const posted = mockApi('post', `${OFFER}/applications`, makeApplication(), 201)
  const user = openOffer({}, [])
  await user.click(await screen.findByRole('button', { name: label('offer.addApplicant') }))
  expect(await screen.findByText(label('add.nobody'))).toBeInTheDocument()
  await user.click(button(label('add.new')))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: t('people.firstName') }), 'Juana')
  await user.type(form.getByRole('textbox', { name: t('people.lastName') }), 'Pérez')
  await user.type(form.getByRole('textbox', { name: label('applicants.profile') }), 'Panadera')
  await user.click(form.getByRole('button', { name: t('app.save') }))
  await waitFor(() => expect(posted.map((one) => one.body)).toEqual([{ applicant_id: 'ap-1' }]))
  expect(created[0].body).toMatchObject({ person: { first_name: 'Juana' }, profile: 'Panadera' })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

it('nobody has to be loaded: each window can be closed', async () => {
  mockApi('get', `${API}/applicants`, { items: [], total: 0 })
  const user = openOffer({}, [])
  await user.click(await screen.findByRole('button', { name: label('offer.addApplicant') }))
  await user.click(await screen.findByRole('button', { name: label('add.new') }))
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

it.each([
  ['/applicants', label('applicants.create')],
  ['/applicants/ap-1', t('app.edit')],
])('the form of %s closes without saving', async (path, name) => {
  mockApi('get', `${API}/applicants`, { items: [], total: 0 })
  mockApi('get', APPLICANT, JUANA)
  mockApi('get', `${APPLICANT}/applications`, [])
  const user = open(path)
  await user.click(await screen.findByRole('button', { name }))
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

it('says why nobody could be found or added', async () => {
  mockApiError('get', `${API}/applicants`, 500, 'boom')
  const user = openOffer()
  await user.click(await screen.findByRole('button', { name: label('offer.addApplicant') }))
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('says when somebody already applied', async () => {
  mockApi('get', `${API}/applicants`, { items: ROWS, total: 2 })
  mockApiError('post', `${OFFER}/applications`, 409, 'already_applied')
  const user = openOffer({}, [])
  await user.click(await screen.findByRole('button', { name: label('offer.addApplicant') }))
  await user.click(
    await screen.findByRole('button', { name: label('add.applyNamed', { name: 'Pérez, Juana' }) }),
  )
  expect(await screen.findByText(t('errors.already_applied'))).toBeInTheDocument()
})

// People

it('lists who is looking for a job, and searches them', async () => {
  const requests = mockApi('get', `${API}/applicants`, { items: ROWS, total: 2 })
  const user = open('/applicants')
  const table = within(await screen.findByRole('table', { name: label('applicants.tableLabel') }))
  expect(
    table.getByRole('row', { name: 'Pérez, Juana 30.222.111 3537 400100 Panadera. 2 1' }),
  ).toBeInTheDocument()
  await user.type(screen.getByRole('searchbox'), 'p')
  await waitFor(() => expect(query(requests[requests.length - 1])).toMatchObject({ q: 'p' }))
})

it('tells no people from nobody found, reports a failure and opens the form', async () => {
  mockApi('get', `${API}/applicants`, { items: [], total: 0 })
  const user = open('/applicants')
  expect(await screen.findByText(label('applicants.empty'))).toBeInTheDocument()
  await user.click(button(label('applicants.create')))
  const form = within(await screen.findByRole('dialog'))
  await user.click(form.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  await user.type(screen.getByRole('searchbox'), 'x')
  expect(await screen.findByText(t('app.noMatches'))).toBeInTheDocument()
  mockApiError('get', `${API}/applicants`, 500, 'boom')
  await user.type(screen.getByRole('searchbox'), 'y')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('somebody known by their document is shown where they are', async () => {
  mockApi('get', `${API}/applicants`, { items: [], total: 0 })
  mockApi('get', `${API}/applicants/lookup`, { person: JUANA.person, registered_id: 'ap-1' })
  const user = open('/applicants')
  await user.click(await screen.findByRole('button', { name: label('applicants.create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: t('people.dni') }), '30222111')
  await user.tab()
  expect(await form.findByRole('link', { name: t('people.openExisting') })).toHaveAttribute(
    'href',
    '/d/jobs/applicants/ap-1',
  )
})

it('shows somebody with what they applied to, and corrects them', async () => {
  mockApi('get', APPLICANT, JUANA)
  mockApi('get', `${APPLICANT}/applications`, [makeApplication({ state: 'discarded' })])
  const patched = mockApi('patch', APPLICANT, JUANA)
  const user = open('/applicants/ap-1')
  const table = within(await screen.findByRole('table', { name: label('applications.ofApplicant') }))
  expect(table.getByRole('link', { name: 'Ayudante de panadería' })).toHaveAttribute(
    'href',
    '/d/jobs/offers/of-1',
  )
  await user.click(button(t('app.edit')))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: label('applicants.profile') }), ' Hornos.')
  await user.click(form.getByRole('button', { name: t('app.save') }))
  await waitFor(() => expect(patched).toHaveLength(1))
  expect(patched[0].body).toMatchObject({ profile: 'Panadera. Hornos.' })
})

it('somebody is taken out only after confirming what is lost', async () => {
  mockApi('get', `${API}/applicants`, { items: [], total: 0 })
  mockApi('get', APPLICANT, JUANA)
  mockApi('get', `${APPLICANT}/applications`, [])
  mockApiError('delete', APPLICANT, 500, 'boom')
  const user = open('/applicants/ap-1')
  expect(await screen.findByText(label('applicant.none'))).toBeInTheDocument()
  await user.click(await screen.findByRole('button', { name: t('app.delete') }))
  expect(
    await screen.findByText(label('applicant.deleteConfirm', { name: 'Pérez, Juana' })),
  ).toBeInTheDocument()
  await answerConfirm(user, true)
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
  mockApi('delete', APPLICANT, undefined, 204)
  await user.click(button(t('app.delete')))
  await answerConfirm(user, true)
  expect(await screen.findByText(label('applicants.empty'))).toBeInTheDocument()
})

it('reports somebody that cannot be loaded', async () => {
  mockApiError('get', APPLICANT, 404, 'not_found')
  mockApiError('get', `${APPLICANT}/applications`, 404, 'not_found')
  open('/applicants/ap-1')
  expect((await screen.findAllByRole('alert')).length).toBeGreaterThan(0)
})

// Parameters and sections

it('administrators write how to apply', async () => {
  mockApi('get', `${API}/settings`, { how_to_apply: 'En persona.' })
  const put = mockApi('put', `${API}/settings`, { how_to_apply: 'En persona. De 8 a 12.' })
  const user = open('/parameters', 'admin')
  const field = await screen.findByRole('textbox', { name: label('parameters.howToApply') })
  await user.type(field, ' De 8 a 12.')
  await user.click(button(t('app.save')))
  expect(await screen.findByText(t('settings.saved'))).toBeInTheDocument()
  expect(put[0].body).toEqual({ how_to_apply: 'En persona. De 8 a 12.' })
  await user.type(field, '!')
  expect(screen.queryByText(t('settings.saved'))).toBeNull()
  mockApiError('put', `${API}/settings`, 500, 'boom')
  await user.click(button(t('app.save')))
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('reports parameters that cannot be loaded', async () => {
  mockApiError('get', `${API}/settings`, 500, 'boom')
  open('/parameters', 'admin')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it.each([
  ['viewer', ['summary', 'offers']],
  ['editor', ['summary', 'offers', 'applicants']],
  ['admin', ['summary', 'offers', 'applicants', 'parameters']],
] as const)('a %s has its sections and no others', async (level, sections) => {
  mockApi('get', `${API}/summary`, SUMMARY)
  open('/nowhere', level)
  await screen.findByText('31 postulaciones')
  expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual(
    sections.map((key) => label(`tabs.${key}`)),
  )
})

it('goes from one section to another', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  mockApi('get', `${API}/offers`, { items: [], total: 0 })
  const user = open()
  await user.click(screen.getByRole('tab', { name: label('tabs.offers') }))
  expect(await screen.findByText(label('offers.empty'))).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: label('tabs.summary') }))
  expect(await screen.findByText('31 postulaciones')).toBeInTheDocument()
})
