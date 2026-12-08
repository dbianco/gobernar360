import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import { mapFrame } from '../../platform/geo/testData'
import type { AccessLevel } from '../../platform/types'
import { answerConfirm } from '../../test/confirm'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { parseCount } from './counts'
import TrafficRoutes from './routes'
import { HELMET, makeIncident, RESERVED, SPEED, SUMMARY } from './testData'

const API = '/dashboards/traffic'
const ONE = `${API}/incidents/tr-1`
const YEAR = new Date().getFullYear()
const label = (key: string, options = {}) => t(`traffic.${key}`, options)
const button = (name: string) => screen.getByRole('button', { name })
const query = (request: { url: URL }) => Object.fromEntries(request.url.searchParams)

function open(path = '', level: AccessLevel = 'editor') {
  renderApp(
    <Routes>
      <Route path="/d/traffic/*" element={<TrafficRoutes />} />
    </Routes>,
    { me: makeMe({ dashboards: { traffic: level } }), route: `/d/traffic${path}` },
  )
  return userEvent.setup()
}

// Summary

it('the summary compares the year with the same days of the one before', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  open()

  const incidents = within(
    await screen.findByRole('region', { name: label('summary.incidentsTitle') }),
  )
  expect(incidents.getByText('21')).toBeInTheDocument()
  expect(incidents.getByText('30 al 20/11 de 2025')).toBeInTheDocument()
  expect(incidents.getByText('1 al 20/11 de 2025')).toBeInTheDocument()
  // What there was none of is left out of the chart.
  expect(incidents.queryByText(label('kinds.fall'))).toBeNull()
  expect(screen.queryByText(label('mapRestricted'))).toBeNull()
})

it('a past year is compared whole', async () => {
  const requests = mockApi('get', `${API}/summary`, { ...SUMMARY, compared_to: '2025-12-31' })
  const user = open()
  await screen.findByText('30 en 2025')
  await user.selectOptions(screen.getByRole('combobox', { name: t('app.year') }), String(YEAR - 1))
  await waitFor(() => expect(requests.map(query)).toContainEqual({ year: String(YEAR - 1) }))
})

it('the months can be read as a table, and one without fines loaded is not zero', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  const user = open()
  const incidents = await screen.findByRole('region', { name: label('summary.monthly') })
  await user.click(within(incidents).getByRole('button', { name: t('app.chart.showTable') }))
  expect(
    within(incidents).getByRole('row', { name: `${t('status.months.1')} 2 3` }),
  ).toBeInTheDocument()

  const fines = screen.getByRole('region', { name: label('summary.finesMonthly') })
  expect(within(fines).getByText('1.245 multas en el año.')).toBeInTheDocument()
  await user.click(within(fines).getByRole('button', { name: t('app.chart.showTable') }))
  expect(within(fines).getByRole('row', { name: `${t('status.months.10')} 129` })).toBeVisible()
  expect(within(fines).getByRole('row', { name: `${t('status.months.11')} —` })).toBeVisible()
  await user.click(within(fines).getByRole('button', { name: t('app.chart.showChart') }))
  expect(within(fines).queryByRole('table')).toBeNull()
})

it('viewers are told what a hidden count means', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  open('', 'viewer')
  expect(await screen.findByText(label('mapRestricted'))).toBeInTheDocument()
})

it('with nothing loaded it says so, and where to start to who can', async () => {
  const nothing = { incidents: 0, injured: 0, killed: 0 }
  mockApi('get', `${API}/summary`, {
    ...SUMMARY,
    totals: nothing,
    before: nothing,
    by_infraction: [],
  })
  open()
  expect(await screen.findByText(label('summary.empty'))).toBeInTheDocument()
  expect(screen.getByRole('link', { name: label('summary.goToIncidents') })).toHaveAttribute(
    'href',
    '/d/traffic/incidents',
  )
})

it('a year with fines and no incidents has charts that say there is nothing', async () => {
  const nothing = { incidents: 0, injured: 0, killed: 0 }
  mockApi('get', `${API}/summary`, {
    ...SUMMARY,
    totals: nothing,
    before: nothing,
    monthly: SUMMARY.monthly.map((row) => ({ ...row, incidents: 0, incidents_before: 0 })),
  })
  open()
  const months = await screen.findByRole('region', { name: label('summary.monthly') })
  expect(within(months).getByText(t('app.chart.noData'))).toBeInTheDocument()
})

it('reports a summary that cannot be loaded', async () => {
  mockApiError('get', `${API}/summary`, 500, 'boom')
  open()
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

// Incidents

it('lists the incidents of the year, and narrows them', async () => {
  const requests = mockApi('get', `${API}/incidents`, {
    items: [makeIncident(), makeIncident({ id: 'tr-2', time: null, vehicles: [], address: '' })],
    total: 2,
  })
  const user = open('/incidents')
  const table = within(await screen.findByRole('table', { name: label('list.tableLabel') }))
  expect(table.getAllByRole('link', { name: '14/11/2026' })[0]).toHaveAttribute(
    'href',
    '/d/traffic/incidents/tr-1',
  )
  expect(table.getByText('Auto, Moto')).toBeInTheDocument()
  expect(table.getByText('San Martín y Belgrano')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: label('list.download') })).toHaveAttribute(
    'href',
    expect.stringContaining(`/export/incidents.csv?year=${YEAR}`),
  )

  await user.selectOptions(
    screen.getByRole('combobox', { name: label('list.kind') }),
    label('kinds.run_over'),
  )
  await user.selectOptions(
    screen.getByRole('combobox', { name: label('list.severity') }),
    label('severities.fatal'),
  )
  await user.selectOptions(screen.getByRole('combobox', { name: t('app.year') }), String(YEAR - 1))
  await user.type(screen.getByRole('searchbox'), 'r')
  await waitFor(() =>
    expect(query(requests[requests.length - 1])).toMatchObject({
      q: 'r',
      kind: 'run_over',
      severity: 'fatal',
      year: String(YEAR - 1),
    }),
  )
})

it('viewers do not see where it was, nor can they search it or load one', async () => {
  mockApi('get', `${API}/incidents`, { items: [makeIncident(RESERVED)], total: 1 })
  open('/incidents', 'viewer')
  const table = within(await screen.findByRole('table', { name: label('list.tableLabel') }))
  expect(table.getByText('14/11/2026')).toBeInTheDocument()
  expect(table.queryByRole('link')).toBeNull()
  expect(table.queryByRole('columnheader', { name: new RegExp(label('list.address')) })).toBeNull()
  expect(screen.getByText(label('reservedHint'))).toBeInTheDocument()
  expect(screen.queryByRole('searchbox')).toBeNull()
  expect(screen.queryByRole('button', { name: label('list.create') })).toBeNull()
})

it('tells an empty year from a search that finds nothing, and reports a failure', async () => {
  mockApi('get', `${API}/incidents`, { items: [], total: 0 })
  const user = open('/incidents')
  expect(await screen.findByText(label('list.empty'))).toBeInTheDocument()
  await user.type(screen.getByRole('searchbox'), 'x')
  expect(await screen.findByText(t('app.noMatches'))).toBeInTheDocument()
  mockApiError('get', `${API}/incidents`, 500, 'boom')
  await user.type(screen.getByRole('searchbox'), 'y')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('records an incident and goes on to mark its place', async () => {
  mockApi('get', `${API}/incidents`, { items: [], total: 0 })
  mockApi('get', ONE, makeIncident())
  const posted = mockApi('post', `${API}/incidents`, makeIncident(), 201)
  const user = open('/incidents')
  await user.click(await screen.findByRole('button', { name: label('list.create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.type(form.getByRole('textbox', { name: label('form.time') }), '21:05')
  await user.selectOptions(
    form.getByRole('combobox', { name: label('form.kind') }),
    label('kinds.run_over'),
  )
  await user.clear(form.getByRole('textbox', { name: label('form.injured') }))
  await user.type(form.getByRole('textbox', { name: label('form.injured') }), '2')
  await user.clear(form.getByRole('textbox', { name: label('form.killed') }))
  await user.click(form.getByRole('checkbox', { name: label('vehicles.motorcycle') }))
  await user.type(form.getByRole('textbox', { name: label('form.address') }), 'Mitre y Colón')
  await user.type(form.getByRole('textbox', { name: label('form.circumstances') }), 'Llovía')
  await user.click(form.getByRole('button', { name: t('app.save') }))

  await waitFor(() => expect(posted).toHaveLength(1))
  expect(posted[0].body).toMatchObject({
    time: '21:05',
    kind: 'run_over',
    injured: 2,
    killed: 0,
    vehicles: ['motorcycle'],
    address: 'Mitre y Colón',
    circumstances: 'Llovía',
  })
  expect(await screen.findByRole('heading', { name: 'Choque · 14/11/2026' })).toBeInTheDocument()
})

it('says why an incident was refused, and can be given up', async () => {
  mockApi('get', `${API}/incidents`, { items: [], total: 0 })
  mockApiError('post', `${API}/incidents`, 422, 'validation_error')
  const user = open('/incidents')
  await user.click(await screen.findByRole('button', { name: label('list.create') }))
  const form = within(await screen.findByRole('dialog'))
  await user.click(form.getByRole('button', { name: t('app.save') }))
  expect(await form.findByRole('alert')).toBeInTheDocument()
  await user.click(form.getByRole('button', { name: t('app.cancel') }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

// One incident

it('shows one with what is reserved, and corrects it', async () => {
  mockApi('get', ONE, makeIncident())
  const patched = mockApi('patch', ONE, makeIncident({ killed: 1 }))
  const user = open('/incidents/tr-1')
  expect(await screen.findByText('La moto circulaba por la derecha.')).toBeInTheDocument()
  expect(screen.getByText('Auto, Moto')).toBeInTheDocument()

  await user.click(button(t('app.edit')))
  const form = within(await screen.findByRole('dialog'))
  expect(form.getByRole('checkbox', { name: label('vehicles.car') })).toBeChecked()
  await user.clear(form.getByRole('textbox', { name: label('form.time') }))
  await user.click(form.getByRole('button', { name: t('app.save') }))
  await waitFor(() => expect(patched).toHaveLength(1))
  expect(patched[0].body).toMatchObject({ time: null, date: '2026-11-14', injured: 2 })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

it('is deleted only after confirming, and a failure is told', async () => {
  mockApi('get', ONE, makeIncident())
  mockApi('get', `${API}/incidents`, { items: [], total: 0 })
  mockApiError('delete', ONE, 500, 'boom')
  const user = open('/incidents/tr-1')
  await user.click(await screen.findByRole('button', { name: t('app.delete') }))
  await answerConfirm(user, false)
  await user.click(button(t('app.delete')))
  await answerConfirm(user, true)
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()

  const deleted = mockApi('delete', ONE, undefined, 204)
  await user.click(button(t('app.delete')))
  await answerConfirm(user, true)
  expect(await screen.findByText(label('list.empty'))).toBeInTheDocument()
  expect(deleted).toHaveLength(1)
})

it('reports one that does not exist', async () => {
  mockApiError('get', ONE, 404, 'not_found')
  open('/incidents/tr-1')
  expect(await screen.findByRole('alert')).toBeInTheDocument()
})

// Map

it('the map has the filters of the list', async () => {
  const features = { restricted: false, total: 0, features: [], clusters: [], truncated: false }
  const requests = mockApi('get', `${API}/geo/incidents/features`, features)
  const user = open('/map')
  await mapFrame(t('geo.map.labels.traffic.incidents'))
  await user.selectOptions(
    screen.getByRole('combobox', { name: label('list.severity') }),
    label('severities.injured'),
  )
  await waitFor(() =>
    expect(query(requests[requests.length - 1])).toMatchObject({
      year: String(YEAR),
      severity: 'injured',
    }),
  )
  expect(
    screen.getByRole('region', { name: t('geo.unzoned.titles.traffic.incidents') }),
  ).toBeInTheDocument()
})

it('viewers get counts by zone of the year they choose, and no map of incidents', async () => {
  const features = mockApi('get', `${API}/geo/incidents/features`, {})
  const user = open('/map', 'viewer')
  expect(await screen.findByText(label('mapRestricted'))).toBeInTheDocument()
  const year = screen.getByRole('combobox', { name: t('app.year') })
  await user.selectOptions(year, String(YEAR - 1))
  expect(year).toHaveValue(String(YEAR - 1))
  expect(features).toHaveLength(0)
})

// Fines

const COUNTS = [
  { infraction_id: SPEED.id, year: YEAR, month: 1, count: 1200 },
  { infraction_id: SPEED.id, year: YEAR, month: 2, count: 0 },
  { infraction_id: HELMET.id, year: YEAR, month: 1, count: 30 },
]
const cell = (name: string, month: number) =>
  screen.getByRole('textbox', {
    name: label('fines.cell', { infraction: name, month: t(`status.months.${month}`) }),
  })

it('those who load them type the fines of each month', async () => {
  mockApi('get', `${API}/infractions`, [SPEED, HELMET])
  mockApi('get', `${API}/fines`, COUNTS)
  const put = mockApi('put', `${API}/fines`, COUNTS[0])
  const user = open('/fines')
  await screen.findByRole('table', { name: label('fines.tableLabel') })

  await user.type(cell(HELMET.name, 3), '1.045')
  await user.tab()
  await waitFor(() => expect(put).toHaveLength(1))
  expect(put[0].body).toEqual({ infraction_id: HELMET.id, year: YEAR, month: 3, count: 1045 })
  await user.clear(cell(SPEED.name, 1))
  await user.tab()
  await waitFor(() => expect(put).toHaveLength(2))
  expect(put[1].body).toMatchObject({ month: 1, count: null })
  await user.type(cell(HELMET.name, 4), '-3')
  await user.tab()
  expect(cell(HELMET.name, 4)).toBeInvalid()
  expect(put).toHaveLength(2)
})

it('keeps what could not be saved, and says why', async () => {
  mockApi('get', `${API}/infractions`, [HELMET])
  mockApi('get', `${API}/fines`, [])
  mockApiError('put', `${API}/fines`, 500, 'boom')
  const user = open('/fines')
  await screen.findByRole('table', { name: label('fines.tableLabel') })
  await user.type(cell(HELMET.name, 3), '7')
  await user.tab()
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
  expect(cell(HELMET.name, 3)).toHaveValue('7')
})

it('viewers read them, with totals that leave out what nobody loaded', async () => {
  mockApi('get', `${API}/infractions`, [SPEED, HELMET])
  const requests = mockApi('get', `${API}/fines`, COUNTS)
  const user = open('/fines', 'viewer')
  const table = within(await screen.findByRole('table', { name: label('fines.tableLabel') }))
  const none = ' —'.repeat(10)
  expect(
    table.getByRole('row', { name: `${SPEED.name} 1.200 0${none} 1.200` }),
  ).toBeInTheDocument()
  expect(
    table.getByRole('row', { name: `${label('fines.total')} 1.230 0${none} 1.230` }),
  ).toBeInTheDocument()
  expect(table.queryByRole('textbox')).toBeNull()
  expect(screen.getByText(label('fines.hint'))).toBeInTheDocument()
  await user.selectOptions(screen.getByRole('combobox', { name: t('app.year') }), String(YEAR - 1))
  await waitFor(() => expect(requests.map(query)).toContainEqual({ year: String(YEAR - 1) }))
})

it('without kinds of infraction it says who can add them', async () => {
  mockApi('get', `${API}/infractions`, [])
  mockApi('get', `${API}/fines`, [])
  open('/fines', 'admin')
  expect(await screen.findByRole('link', { name: label('fines.goToParameters') })).toHaveAttribute(
    'href',
    '/d/traffic/parameters',
  )
})

it('reports fines that cannot be loaded', async () => {
  mockApi('get', `${API}/infractions`, [])
  mockApiError('get', `${API}/fines`, 500, 'boom')
  open('/fines')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it.each([
  ['', null],
  [' 12 ', 12],
  ['1.200', 1200],
  ['0', 0],
  ['1,5', undefined],
  ['1.5', undefined],
  ['-1', undefined],
  ['doce', undefined],
])('reads the count %j as %s', (text, count) => {
  expect(parseCount(text)).toBe(count)
})

// Parameters and sections

it('administrators name the kinds of infraction', async () => {
  mockApi('get', `${API}/infractions`, [SPEED])
  const posted = mockApi('post', `${API}/infractions`, HELMET, 201)
  const patched = mockApi('patch', `${API}/infractions/in-1`, SPEED)
  mockApiError('delete', `${API}/infractions/in-1`, 409, 'in_use')
  const user = open('/parameters', 'admin')
  const name = label('parameters.addInfraction')
  await user.type(await screen.findByRole('textbox', { name }), HELMET.name)
  await user.click(button(t('app.add')))
  await waitFor(() => expect(posted.map((request) => request.body)).toEqual([{ name: HELMET.name }]))
  await user.click(button(t('app.list.renameNamed', { name: SPEED.name })))
  await user.click(button(t('app.save')))
  await waitFor(() => expect(patched).toHaveLength(1))
  await user.click(button(t('app.list.deleteNamed', { name: SPEED.name })))
  expect(await screen.findByText(t('errors.in_use'))).toBeInTheDocument()
})

it('reports kinds that cannot be loaded', async () => {
  mockApiError('get', `${API}/infractions`, 500, 'boom')
  open('/parameters', 'admin')
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it.each([
  ['viewer', ['summary', 'incidents', 'map', 'fines']],
  ['editor', ['summary', 'incidents', 'map', 'fines', 'load']],
  ['admin', ['summary', 'incidents', 'map', 'fines', 'load', 'parameters']],
] as const)('a %s has its sections and no others', async (level, sections) => {
  mockApi('get', `${API}/summary`, SUMMARY)
  open('/nowhere', level)
  const special: Record<string, string> = { map: t('geo.tab'), load: t('imports.tab') }
  await waitFor(() =>
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual(
      sections.map((key) => special[key] ?? label(`tabs.${key}`)),
    ),
  )
  await screen.findByRole('region', { name: label('summary.incidentsTitle') })
})

it('goes from one section to another', async () => {
  mockApi('get', `${API}/summary`, SUMMARY)
  mockApi('get', `${API}/incidents`, { items: [], total: 0 })
  const user = open()
  await user.click(screen.getByRole('tab', { name: label('tabs.incidents') }))
  expect(await screen.findByText(label('list.empty'))).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: label('tabs.summary') }))
  expect(
    await screen.findByRole('region', { name: label('summary.incidentsTitle') }),
  ).toBeInTheDocument()
})
