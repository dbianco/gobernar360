import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../App'
import { renderApp, t } from '../test/render'
import { mockApi, mockApiError } from '../test/server'
import type { PublicBudget, PublicIndicator, PublicSite } from './types'

const point = (month: number, value: number | null, below: number | null = null) => ({
  year: 2026,
  month,
  value,
  below,
  target: 4,
})

const DELAYED: PublicIndicator = {
  key: 'projects.delayed',
  name: 'Proyectos retrasados',
  dashboard_key: 'projects',
  unit: null,
  higher_is_better: false,
  value: null,
  value_below: 5,
  previous_value: 6,
  previous_below: null,
  change_previous_month: null,
  last_year_value: null,
  last_year_below: null,
  change_last_year: null,
  target: 4,
  on_track: null,
  series: [point(10, 6), point(11, null, 5)],
}

const RATIO: PublicIndicator = {
  ...DELAYED,
  key: 'projects.budget_executed_ratio',
  name: 'Presupuesto ejecutado',
  unit: 'ratio',
  higher_is_better: true,
  value: 0.465,
  value_below: null,
  change_previous_month: -0.008,
  target: 0.5,
  on_track: false,
  series: [point(10, 0.47), point(11, 0.465)],
}

const SITE: PublicSite = {
  slug: 'noetinger',
  name: 'Noetinger',
  kind: 'municipality',
  small_count_threshold: 5,
  dashboards: [
    {
      key: 'projects',
      name: 'Proyectos',
      lights: [
        { year: 2026, month: 10, color: 'green' },
        { year: 2026, month: 11, color: 'yellow' },
      ],
    },
  ],
  indicators: [DELAYED, RATIO],
  contents: {},
  datasets: [],
  reports: [{ year: 2026, month: 10, version: 2, closed_at: '2026-11-03T12:00:00Z' }],
  catalog_datasets: 0,
}

function renderPublic(slug = 'noetinger') {
  // Nobody is signed in.
  renderApp(<App />, { me: null, route: `/p/${slug}` })
}

it('shows what the municipality published to anyone', async () => {
  const requests = mockApi('get', '/public/noetinger', SITE)
  renderPublic()

  expect(await screen.findByRole('heading', { name: 'Noetinger', level: 1 })).toBeInTheDocument()
  const lights = screen.getByRole('region', { name: t('public.lights') })
  expect(within(lights).getByRole('group', { name: t('projects.title') })).toHaveTextContent(
    t('status.states.yellow'),
  )
  const cards = [...document.querySelectorAll('[data-indicator]')]
  expect(cards.map((card) => card.getAttribute('data-indicator'))).toEqual([
    'projects.delayed',
    'projects.budget_executed_ratio',
  ])
  expect(requests).toHaveLength(1)
})

it('shows a small count as fewer than the threshold, never the number', async () => {
  mockApi('get', '/public/noetinger', SITE)
  renderPublic()

  const card = within(
    (await screen.findByText(t('overview.indicators.projects.delayed'))).closest(
      '[data-indicator]',
    ) as HTMLElement,
  )

  expect(card.getByText(t('public.below', { count: 5 }))).toBeInTheDocument()
  expect(card.queryByText(/respecto del mes anterior/)).not.toBeInTheDocument()
  expect(card.queryByText(t('indicators.onTrack'))).not.toBeInTheDocument()
  expect(
    screen.getByText(t('public.note', { count: 5, last: 4 })),
  ).toBeInTheDocument()
})

it('shows ratios with their change and target', async () => {
  mockApi('get', '/public/noetinger', SITE)
  renderPublic()

  const card = within(
    (await screen.findByText(t('overview.indicators.projects.budget_executed_ratio'))).closest(
      '[data-indicator]',
    ) as HTMLElement,
  )

  expect(card.getByText('46,5 %')).toBeInTheDocument()
  expect(
    card.getByText(t('indicators.vsPreviousMonth', { change: '\u22120,8 p.p.' })),
  ).toBeInTheDocument()
  expect(card.getByText(t('indicators.offTrack'))).toBeInTheDocument()
})

it('lists the published reports to download', async () => {
  mockApi('get', '/public/noetinger', SITE)
  renderPublic()

  const reports = await screen.findByRole('region', { name: t('public.reports') })

  expect(reports).toHaveTextContent(t('public.report', { month: 'octubre 2026' }))
  expect(within(reports).getByRole('link', { name: t('public.download') })).toHaveAttribute(
    'href',
    '/api/public/noetinger/reports/2026/10',
  )
})

it('says the page does not exist for an unknown or unpublished address', async () => {
  mockApiError('get', '/public/comuna-demo', 404, 'not_found')
  renderPublic('comuna-demo')

  expect(
    await screen.findByRole('heading', { name: t('public.notFoundTitle') }),
  ).toBeInTheDocument()
})

it('says when a target is met', async () => {
  mockApi('get', '/public/noetinger', {
    ...SITE,
    indicators: [{ ...RATIO, value: 0.6, on_track: true }],
  })
  renderPublic()

  expect(await screen.findByText(t('indicators.onTrack'))).toBeInTheDocument()
  expect(screen.queryByText(t('indicators.offTrack'))).not.toBeInTheDocument()
})

it('shows by its published name a dashboard this version does not have', async () => {
  const lights = SITE.dashboards[0].lights
  mockApi('get', '/public/noetinger', {
    ...SITE,
    dashboards: [{ key: 'retired', name: 'Tablero retirado', lights }],
  })
  renderPublic()

  expect(await screen.findByRole('group', { name: 'Tablero retirado' })).toHaveTextContent(
    t('status.states.yellow'),
  )
})

it('says so while no report has been published, and shows no empty section', async () => {
  mockApi('get', '/public/noetinger', {
    ...SITE,
    small_count_threshold: 1,
    dashboards: [],
    indicators: [],
    reports: [],
  })
  renderPublic()

  expect(await screen.findByText(t('public.noReports'))).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: t('public.lights') })).not.toBeInTheDocument()
  expect(screen.queryByRole('region', { name: t('public.indicators') })).not.toBeInTheDocument()
  // Nothing is hidden, so there is nothing to explain.
  expect(screen.queryByText(t('public.note', { count: 1, last: 0 }))).not.toBeInTheDocument()
})

it('says why the page cannot be shown when it fails', async () => {
  mockApiError('get', '/public/noetinger', 403, 'forbidden')
  renderPublic()

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  expect(
    screen.queryByRole('heading', { name: t('public.notFoundTitle') }),
  ).not.toBeInTheDocument()
})

const execution = (committed: string, paid: string, ratio: number) => ({
  current: '1000.00',
  committed,
  paid,
  committed_ratio: ratio,
  paid_ratio: ratio / 2,
})

const BUDGET: PublicBudget = {
  year: 2026,
  currency: 'ARS',
  ordinance: 'Ordenanza 45/2025',
  complete: true,
  citizen: [
    { name: 'Obras', description: 'Calles y plazas.', share: 62 },
    { name: 'Salud', description: '', share: 37 },
    { name: 'Archivo', description: '', share: 1 },
    { name: 'Museo', description: '', share: 0 },
  ],
  approved: {
    total: '1000.49',
    areas: [
      { name: 'Obras', approved: '620.49' },
      { name: 'Salud', approved: '380.00' },
    ],
  },
  execution: {
    through: 5,
    quarters: [
      { quarter: 1, through: 3, committed: '200.00', paid: '100.00', to_date: execution('200.00', '100.00', 0.2) },
      { quarter: 2, through: 5, committed: '100.00', paid: '50.00', to_date: execution('300.00', '150.00', 0.3) },
    ],
    areas: [{ name: 'Obras', ...execution('300.00', '150.00', 0.3) }],
  },
}

const copy = (key: string, options = {}) => t(`public.contents.budget.${key}`, options)

async function budgetSection(...budgets: PublicBudget[]) {
  mockApi('get', '/public/noetinger', { ...SITE, contents: { budget: { budgets } } })
  renderPublic()
  return within(await screen.findByRole('region', { name: copy('title') }))
}

it('says in plain words where the money goes', async () => {
  const section = await budgetSection(BUDGET)

  expect(section.getByRole('heading', { name: 'Presupuesto 2026' })).toBeInTheDocument()
  expect(section.getByText(copy('ordinance', { ordinance: 'Ordenanza 45/2025' }))).toBeVisible()
  const citizen = within(section.getByRole('region', { name: copy('citizen') }))
  expect(citizen.getByText(/^De cada \$\s100 del presupuesto aprobado para 2026:$/)).toBeVisible()
  expect(citizen.getByText(/^\$\s62 van a Obras$/)).toBeVisible()
  expect(citizen.getByText('Calles y plazas.')).toBeVisible()
  expect(citizen.getByText(/^\$\s1 va a Archivo$/)).toBeVisible()
  expect(citizen.getByText(/^menos de \$\s1 va a Museo$/)).toBeVisible()
  expect(section.queryByText(copy('partial'))).not.toBeInTheDocument()
})

it('shows the approved budget and its execution by quarter and by area', async () => {
  const section = await budgetSection(BUDGET)

  const approved = within(section.getByRole('region', { name: copy('approved') }))
  expect(approved.getByRole('row', { name: /^Obras \$\s620 62 %$/ })).toBeInTheDocument()
  expect(approved.getByRole('row', { name: /^Total \$\s1\.000/ })).toBeInTheDocument()
  const spent = within(section.getByRole('region', { name: copy('execution') }))
  expect(spent.getByText(copy('executionIntro', { month: 'mayo' }))).toBeVisible()
  expect(
    spent.getByRole('row', { name: /^Enero a marzo \$\s200 \$\s100 20 % 10 %$/ }),
  ).toBeInTheDocument()
  // The quarter still being loaded says so.
  expect(spent.getByRole('row', { name: /^Abril a junio \(cargado hasta mayo\)/ })).toBeVisible()
  expect(spent.getByRole('row', { name: /^Obras \$\s1\.000 \$\s300 30 %/ })).toBeInTheDocument()
})

it('says when some areas are missing, and does not pretend to be the whole', async () => {
  const section = await budgetSection({
    ...BUDGET,
    ordinance: '',
    complete: false,
    execution: undefined,
    approved: { total: '0.00', areas: [{ name: 'Obras', approved: '0.00' }] },
  })

  expect(section.getByText(copy('partial'))).toBeVisible()
  expect(section.getByText(/aprobados para las áreas publicadas en 2026/)).toBeVisible()
  expect(section.getByRole('row', { name: new RegExp(copy('totalPartial')) })).toBeVisible()
  expect(section.queryByRole('region', { name: copy('execution') })).not.toBeInTheDocument()
  // Nothing to be a share of.
  expect(section.getByRole('row', { name: /^Obras \$\s0 —$/ })).toBeVisible()
})

it('lets a reader choose among the published years', async () => {
  const older: PublicBudget = {
    ...BUDGET,
    year: 2025,
    citizen: undefined,
    execution: undefined,
  }
  const section = await budgetSection(BUDGET, older)

  await userEvent.setup().selectOptions(section.getByLabelText(copy('year')), '2025')

  expect(section.getByRole('heading', { name: 'Presupuesto 2025' })).toBeInTheDocument()
  expect(section.queryByRole('region', { name: copy('citizen') })).not.toBeInTheDocument()
})

it('shows the purchases that were published and the files of open data', async () => {
  mockApi('get', '/public/noetinger', {
    ...SITE,
    contents: {
      procurement: {
        tenders: [
          {
            number: 1,
            year: 2026,
            reference: '',
            title: 'Pavimento',
            status: 'active',
            method: 'open',
            method_details: '',
            category: 'works',
            currency: 'ARS',
            opens_on: null,
            closes_on: '2026-12-15',
            closes_at: null,
            awards: [],
          },
        ],
      },
    },
    datasets: [
      {
        key: 'procurement-ocds',
        dashboard_key: 'procurement',
        title: 'Compras en el formato OCDS',
        updated_at: '2026-11-20T15:00:00Z',
      },
    ],
  } satisfies PublicSite)
  renderPublic()

  expect(await screen.findByRole('article', { name: 'Pavimento' })).toBeInTheDocument()
  const files = within(screen.getByRole('region', { name: t('public.datasets') }))
  expect(files.getByText('Compras en el formato OCDS')).toBeInTheDocument()
  expect(files.getByText(t('public.datasetUpdated', { date: '20/11/2026' }))).toBeInTheDocument()
  expect(files.getByRole('link', { name: t('public.datasetDownload') })).toHaveAttribute(
    'href',
    '/api/public/noetinger/datasets/procurement-ocds',
  )
})

it('leads to the open-data catalogue when it has something', async () => {
  mockApi('get', '/public/noetinger', { ...SITE, catalog_datasets: 2 })
  renderPublic()

  const section = await screen.findByRole('region', { name: t('public.openData') })

  expect(section).toHaveTextContent(t('public.openDataBody', { count: 2 }))
  expect(within(section).getByRole('link', { name: t('public.openDataLink') })).toHaveAttribute(
    'href',
    '/p/noetinger/datos',
  )
})

it('does not mention a catalogue without datasets', async () => {
  mockApi('get', '/public/noetinger', SITE)
  renderPublic()

  expect(await screen.findByRole('region', { name: t('public.reports') })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: t('public.openData') })).not.toBeInTheDocument()
})

it('says that an indicator is as it was the month before', async () => {
  mockApi('get', '/public/noetinger', {
    ...SITE,
    indicators: [{ ...RATIO, change_previous_month: 0 }],
  } as never)
  renderApp(<App />, { me: null, route: '/p/noetinger' })

  expect(await screen.findByText(t('indicators.samePreviousMonth'))).toBeInTheDocument()
})

it('lets residents sign in with CiDi where the municipality does', async () => {
  mockApi('get', '/public/noetinger', SITE)
  mockApi('get', '/cidi/residents/noetinger', { slug: 'noetinger', name: 'Noetinger' })
  renderApp(<App />, { me: null, route: '/p/noetinger' })
  expect(await screen.findByRole('link', { name: t('public.cidi.link') })).toHaveAttribute(
    'href',
    '/p/noetinger/cidi',
  )
})

it('shows the jobs that are offered', async () => {
  mockApi('get', '/public/noetinger', {
    ...SITE,
    contents: {
      jobs: {
        how_to_apply: '',
        offers: [
          {
            title: 'Panadero',
            employer: 'La Espiga',
            description: '',
            requirements: '',
            openings: 1,
            closes_on: null,
          },
        ],
      },
    },
  })
  renderApp(<App />, { me: null, route: '/p/noetinger' })
  expect(await screen.findByRole('article', { name: 'Panadero' })).toBeInTheDocument()
})
