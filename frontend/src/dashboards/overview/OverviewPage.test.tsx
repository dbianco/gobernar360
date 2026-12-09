import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { makeEvolution, makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { OverviewPage } from './OverviewPage'

const section = (key: string, indicators: unknown[] = [], status: unknown[] = []) => ({
  dashboard_key: key,
  indicators,
  status,
})
const renderOverview = () => renderApp(<OverviewPage />, { me: makeMe() })
const tile = (key: string) => screen.findByRole('link', { name: new RegExp(t(`${key}.title`)) })
const state = (color: string) => t(`status.states.${color}`)

it('shows each dashboard in the group of the menu it is in, in the order of the menu', async () => {
  mockApi('get', '/overview', [
    section('budget'),
    section('economic'),
    section('environment'),
    section('projects'),
  ])
  renderOverview()

  const areas = await screen.findByRole('region', { name: t('overview.lights') })
  expect(
    within(areas)
      .getAllByRole('region')
      .map((area) => [
        within(area).getByRole('heading').textContent,
        within(area).getAllByRole('link').map((link) => link.getAttribute('href')),
      ]),
  ).toEqual([
    [t('nav.groups.management'), ['/d/projects']],
    [t('nav.groups.finance'), ['/d/budget']],
    [t('nav.groups.territory'), ['/d/environment', '/d/economic']],
  ])
})

describe('the main number of a dashboard', () => {
  it('is the one chosen for it, in its unit', async () => {
    mockApi('get', '/overview', [
      section('projects', [
        makeEvolution('projects.active', 7),
        makeEvolution('projects.average_progress', 42, 'percent'),
      ]),
      section('procurement', [makeEvolution('procurement.awarded_year', 134_200_000, 'money')]),
    ])
    renderOverview()

    const projects = within(await tile('projects'))
    expect(projects.getByText('42 %')).toBeInTheDocument()
    expect(
      projects.getByText(t('overview.indicators.projects.average_progress')),
    ).toBeInTheDocument()
    expect(projects.queryByText('7')).toBeNull()
    // There is little room: money goes in millions.
    expect(within(await tile('procurement')).getByText('$ 134,2 M')).toBeInTheDocument()
  })

  it('is the first one with a value when the chosen one has none', async () => {
    mockApi('get', '/overview', [
      section('projects', [
        makeEvolution('projects.average_progress', null, 'percent'),
        makeEvolution('projects.finished', null),
        makeEvolution('projects.active', 7),
      ]),
    ])
    renderOverview()

    expect(within(await tile('projects')).getByText('7')).toBeInTheDocument()
  })

  it('is missing while there is no data, and it says so', async () => {
    mockApi('get', '/overview', [section('projects', [makeEvolution('projects.active', null)])])
    renderOverview()

    expect(within(await tile('projects')).getByText(t('overview.noData'))).toBeInTheDocument()
  })
})

it.each([
  [[true, true], 0],
  [[true, false], 1],
  [[false, false], 2],
])('counts the indicators that miss their target: %j', async (onTrack, count) => {
  mockApi('get', '/overview', [
    section('projects', [
      ...onTrack.map((on_track, index) =>
        makeEvolution(`projects.${index ? 'active' : 'finished'}`, 3, null, {
          target: 4,
          on_track,
        }),
      ),
      makeEvolution('projects.delayed', 1),
    ]),
  ])
  renderOverview()

  expect(
    within(await tile('projects')).getByText(t('overview.missed', { count })),
  ).toBeInTheDocument()
})

it('says nothing of targets when a dashboard has none', async () => {
  mockApi('get', '/overview', [section('projects', [makeEvolution('projects.active', 7)])])
  renderOverview()

  expect(
    within(await tile('projects')).queryByText(t('overview.missed', { count: 0 })),
  ).toBeNull()
})

// Tests run on 23 November 2026.
it("shows the latest light, and its month when it is not this month's", async () => {
  mockApi('get', '/overview', [
    section('projects', [], [
      { year: 2026, month: 11, color: 'red' },
      { year: 2026, month: 10, color: 'green' },
    ]),
    section('environment', [], [{ year: 2026, month: 9, color: 'yellow' }]),
    section('economic', [], [{ year: 2025, month: 11, color: 'green' }]),
    section('budget'),
  ])
  renderOverview()

  const shown = async (key: string) => {
    const link = await tile(key)
    return [link.querySelector('[data-status]')!.getAttribute('data-status'), link.textContent]
  }
  const old = (color: string, month: number, year: number) =>
    t('overview.stateOf', {
      state: state(color),
      month: t(`status.months.${month}`).toLowerCase(),
      year,
    })
  expect(await shown('projects')).toEqual(['red', expect.stringContaining(state('red'))])
  expect((await shown('projects'))[1]).not.toContain('2026')
  expect(await shown('environment')).toEqual([
    'yellow',
    expect.stringContaining(old('yellow', 9, 2026)),
  ])
  expect(await shown('economic')).toEqual([
    'green',
    expect.stringContaining(old('green', 11, 2025)),
  ])
  expect(await shown('budget')).toEqual(['none', expect.stringContaining(state('none'))])
})

it('shows an empty state when the user has no dashboards', async () => {
  mockApi('get', '/overview', [])
  renderOverview()

  expect(await screen.findByText(t('overview.emptyTitle'))).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: t('overview.lights') })).toBeNull()
})

it('leaves out a dashboard this version does not know', async () => {
  mockApi('get', '/overview', [section('retired'), section('projects')])
  renderOverview()

  await tile('projects')
  const areas = screen.getByRole('region', { name: t('overview.lights') })
  expect(within(areas).getAllByRole('link')).toHaveLength(1)
})

it('says why the overview cannot be loaded', async () => {
  mockApiError('get', '/overview', 500, 'boom')
  renderOverview()

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

describe('the indicators that combine dashboards', () => {
  it('come after the dashboards, without targets and saying what they measure', async () => {
    mockApi('get', '/overview', [section('projects')])
    mockApi('get', '/overview/combined', [
      {
        ...makeEvolution('combined.online_procedures_per_actor', 0.5, null, {
          previous_value: 0.4,
        }),
        dashboard_keys: ['procedures', 'economic'],
      },
    ])
    renderOverview()

    const combined = await screen.findByRole('region', { name: t('overview.combined.title') })
    const label = t('overview.indicators.combined.online_procedures_per_actor')
    expect(within(combined).getByText(label)).toBeInTheDocument()
    expect(within(combined).getByText('0,5')).toBeInTheDocument()
    expect(within(combined).queryByText(t('indicators.noTarget'))).not.toBeInTheDocument()
    expect(
      within(combined).getByRole('button', { name: t('help.about', { column: label }) }),
    ).toBeInTheDocument()
    const areas = screen.getByRole('region', { name: t('overview.lights') })
    expect(areas.compareDocumentPosition(combined) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('are left out when the member sees none', async () => {
    mockApi('get', '/overview', [section('projects')])
    const combined = mockApi('get', '/overview/combined', [])
    renderOverview()

    await tile('projects')
    await waitFor(() => expect(combined).toHaveLength(1))
    expect(screen.queryByRole('region', { name: t('overview.combined.title') })).toBeNull()
  })
})

describe('what the member owes and is late', () => {
  const owed = (id: string, due_date: string, rest = {}) => ({
    id,
    description: `Compromiso ${id}`,
    owner: { id: 'u-1', full_name: 'Ana Gómez' },
    due_date,
    state: 'overdue',
    completed_on: null,
    news: [],
    ...rest,
  })
  const strip = () => screen.findByRole('region', { name: t('overview.overdue.title') })

  it('goes first, and opens it', async () => {
    mockApi('get', '/overview', [])
    mockApi('get', '/notifications', {
      mine: [owed('c-1', '2026-11-07'), owed('c-2', '2026-12-07', { state: 'open' })],
      others: [owed('c-3', '2026-11-01')],
    })
    renderOverview()

    const shown = within(await strip())
    expect(shown.getByText('Compromiso c-1')).toBeInTheDocument()
    expect(
      shown.getByText(t('overview.overdue.since', { date: '07/11/2026' })),
    ).toBeInTheDocument()
    expect(shown.getByRole('link', { name: t('overview.overdue.open') })).toHaveAttribute(
      'href',
      '/commitments/c-1',
    )
  })

  it('shows the oldest and says how many more there are, and opens the list', async () => {
    mockApi('get', '/overview', [])
    mockApi('get', '/notifications', {
      mine: [owed('c-1', '2026-11-07'), owed('c-2', '2026-10-07'), owed('c-4', '2026-11-01')],
      others: [],
    })
    renderOverview()

    const shown = within(await strip())
    expect(shown.getByText('Compromiso c-2')).toBeInTheDocument()
    expect(
      shown.getByText(new RegExp(t('overview.overdue.more', { count: 2 }))),
    ).toBeInTheDocument()
    expect(shown.getByRole('link', { name: t('overview.overdue.openAll') })).toHaveAttribute(
      'href',
      '/commitments',
    )
  })

  it('is not there when nothing is late', async () => {
    mockApi('get', '/overview', [])
    const asked = mockApi('get', '/notifications', {
      mine: [owed('c-2', '2026-12-07', { state: 'open' })],
      others: [],
    })
    renderOverview()

    await waitFor(() => expect(asked).toHaveLength(1))
    expect(await screen.findByText(t('overview.emptyTitle'))).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: t('overview.overdue.title') })).toBeNull()
  })
})
