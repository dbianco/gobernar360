import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../App'
import { renderApp, t } from '../test/render'
import { mockApi } from '../test/server'
import type { PublicObjective, PublicPlan } from './types'

const label = (key: string, options = {}) => t(`public.contents.plan.${key}`, options)

const OBJECTIVE: PublicObjective = {
  name: 'Más viviendas',
  description: '120 casas.',
  progress: 54,
  projects_total: 2,
  projects_finished: 1,
  projects: [{ name: 'Lotes', status: 'delayed', progress: 50 }],
  indicators: [
    { name: 'Familias', unit: 'familias', baseline: 0, current: 40, target: 120, progress: 33 },
    { name: 'Escrituras', unit: '', baseline: null, current: 3, target: null, progress: null },
  ],
  measures: [
    { name: 'Trámites en línea', progress: 80 },
    { name: 'Vecinos conformes', progress: null },
  ],
}
const EMPTY: PublicObjective = {
  name: 'Zanjas',
  description: '',
  progress: null,
  projects_total: 0,
  projects_finished: 0,
  projects: [],
  indicators: [],
  measures: [],
}
const PLAN: PublicPlan = {
  name: 'Gestión 2025-2029',
  start_year: 2025,
  end_year: 2029,
  progress: 52,
  axes: [{ name: 'Ciudad inclusiva', progress: 54, objectives: [OBJECTIVE, EMPTY] }],
}

function show(plans: PublicPlan[]) {
  mockApi('get', '/public/noetinger', {
    slug: 'noetinger',
    name: 'Noetinger',
    kind: 'municipality',
    small_count_threshold: 0,
    dashboards: [],
    indicators: [],
    contents: plans.length > 0 ? { projects: { plans } } : {},
    datasets: [],
    reports: [],
    catalog_datasets: 0,
  })
  renderApp(<App />, { me: null, route: '/p/noetinger' })
}

it('says what was committed, how it is going and what it is measured with', async () => {
  show([PLAN])
  const section = within(await screen.findByRole('region', { name: label('title') }))
  expect(section.getByText(label('intro', { from: 2025, to: 2029 }))).toBeInTheDocument()
  expect(section.getByText('52 %')).toBeInTheDocument()
  const houses = within(section.getByRole('article', { name: 'Más viviendas' }))
  expect(houses.getByText('120 casas.')).toBeInTheDocument()
  expect(houses.getByText('2 proyectos, 1 finalizado')).toBeInTheDocument()
  const items = houses.getAllByRole('listitem', { hidden: true }).map((item) => item.textContent)
  expect(items).toEqual([
    'Lotes: retrasado, 50 %',
    'Familias: 40 de 120 familias',
    'Escrituras: 3 ',
    'Trámites en línea: alcanza el 80 % de la meta',
    'Vecinos conformes: sin medir todavía',
  ])
  const ditches = within(section.getByRole('article', { name: 'Zanjas' }))
  expect(ditches.getByText(label('unmeasured'))).toBeInTheDocument()
  expect(ditches.queryByText(label('detail'))).not.toBeInTheDocument()
  expect(section.queryByRole('combobox')).not.toBeInTheDocument()
})

it('goes from one term to another when both are published', async () => {
  show([PLAN, { ...PLAN, name: 'Gestión 2021-2025', start_year: 2021, end_year: 2025, progress: 91 }])
  const term = await screen.findByRole('combobox', { name: label('term') })
  await userEvent.selectOptions(term, 'Gestión 2021-2025')
  expect(screen.getByText('91 %')).toBeInTheDocument()
  expect(screen.getByText(label('intro', { from: 2021, to: 2025 }))).toBeInTheDocument()
})

it('a page that does not publish it does not mention it', async () => {
  show([])
  await screen.findByRole('heading', { name: 'Noetinger', level: 1 })
  expect(screen.queryByRole('region', { name: label('title') })).not.toBeInTheDocument()
})
