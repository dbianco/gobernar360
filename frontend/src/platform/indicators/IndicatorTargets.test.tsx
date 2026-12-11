import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { makeEvolution } from '../../test/fixtures'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { currentYear } from '../years'
import { IndicatorTargets } from './IndicatorTargets'
import type { IndicatorTarget } from './types'

const URL = '/dashboards/projects/targets'
const EVOLUTION = '/dashboards/projects/evolution'
const YEAR = currentYear()

const TARGETS: IndicatorTarget[] = [
  {
    key: 'projects.delayed',
    unit: null,
    higher_is_better: false,
    reconstructible: false,
    target: 4,
  },
  {
    key: 'projects.budget_executed_ratio',
    unit: 'ratio',
    higher_is_better: true,
    reconstructible: false,
    target: null,
  },
]

/** Six delayed projects today, and a fourth of the budget executed. */
const TODAY = [
  makeEvolution('projects.delayed', 6, null, { higher_is_better: false }),
  makeEvolution('projects.budget_executed_ratio', 0.25, 'ratio'),
]

const name = (key: string) => t(`overview.indicators.${key}`)
const input = (key: string, year = YEAR) =>
  screen.getByRole('spinbutton', {
    name: t('indicators.targets.inputLabel', { name: name(key), year }),
  })
const row = (key: string) => within(screen.getByRole('row', { name: new RegExp(name(key)) }))
const saveAll = () => screen.getByRole('button', { name: t('indicators.targets.saveAll') })

function renderTargets(targets = TARGETS) {
  mockApi('get', URL, targets)
  mockApi('get', EVOLUTION, TODAY)
  renderApp(<IndicatorTargets dashboardKey="projects" />, {
    me: makeMe({ dashboards: { projects: 'admin' } }),
  })
}

it("lists the indicators with their direction, today's value and this year's target", async () => {
  renderTargets()

  await screen.findByRole('table')
  expect(input('projects.delayed')).toHaveValue(4)
  expect(input('projects.budget_executed_ratio')).toHaveValue(null)
  expect(row('projects.delayed').getByText(t('indicators.detail.lowerIsBetter'))).toBeInTheDocument()
  // Today: six against a target of four, and nothing to measure where there is no target.
  await waitFor(() => expect(row('projects.delayed').getByText('6')).toBeInTheDocument())
  expect(row('projects.delayed').getByText(t('indicators.targets.missing', { amount: '2' }))).toBeInTheDocument()
  expect(row('projects.budget_executed_ratio').getByText('25 %')).toBeInTheDocument()
  expect(row('projects.budget_executed_ratio').getByText(t('indicators.targets.noTarget'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: t('indicators.targets.saveAll') })).toBeNull()
})

it('saves every changed target with one button', async () => {
  const puts = mockApi('put', `${URL}/${YEAR}/projects.delayed`, null, 204)
  const ratio = mockApi('put', `${URL}/${YEAR}/projects.budget_executed_ratio`, null, 204)
  renderTargets()
  const user = userEvent.setup()

  await screen.findByRole('table')
  await user.clear(input('projects.delayed'))
  await user.type(input('projects.delayed'), '2')
  // Ratios are typed as percentages.
  await user.type(input('projects.budget_executed_ratio'), '60')
  expect(await screen.findByText(t('indicators.targets.unsaved', { count: 2 }))).toBeInTheDocument()
  await user.click(saveAll())

  await waitFor(() => expect(puts).toHaveLength(1))
  expect(puts[0].body).toEqual({ value: 2 })
  await waitFor(() => expect(ratio).toHaveLength(1))
  expect(ratio[0].body).toEqual({ value: 0.6 })
})

it('removes a target left empty', async () => {
  const puts = mockApi('put', `${URL}/${YEAR}/projects.delayed`, null, 204)
  renderTargets()
  const user = userEvent.setup()

  await screen.findByRole('table')
  await user.clear(input('projects.delayed'))
  await user.click(saveAll())

  await waitFor(() => expect(puts).toHaveLength(1))
  expect(puts[0].body).toEqual({ value: null })
})

it('discards what was typed', async () => {
  renderTargets()
  const user = userEvent.setup()

  await screen.findByRole('table')
  await user.type(input('projects.delayed'), '9')
  await user.click(screen.getByRole('button', { name: t('indicators.targets.discard') }))

  expect(input('projects.delayed')).toHaveValue(4)
  expect(screen.queryByRole('button', { name: t('indicators.targets.saveAll') })).toBeNull()
})

it("shows another year's targets without today's value", async () => {
  const requests = mockApi('get', URL, TARGETS)
  mockApi('get', EVOLUTION, TODAY)
  renderApp(<IndicatorTargets dashboardKey="projects" />, {
    me: makeMe({ dashboards: { projects: 'admin' } }),
  })
  const user = userEvent.setup()

  await screen.findByRole('table')
  await waitFor(() => expect(row('projects.delayed').getByText('6')).toBeInTheDocument())
  await user.selectOptions(screen.getByLabelText(t('app.year')), String(YEAR - 1))

  await waitFor(() => expect(requests.at(-1)?.url.searchParams.get('year')).toBe(String(YEAR - 1)))
  expect(await screen.findByText(t('indicators.targets.target', { year: YEAR - 1 }))).toBeInTheDocument()
  expect(row('projects.delayed').queryByText('6')).toBeNull()
  expect(row('projects.delayed').getByText(t('indicators.targets.noToday'))).toBeInTheDocument()
})

it('says which target was refused and keeps what was typed for it', async () => {
  mockApiError('put', `${URL}/${YEAR}/projects.delayed`, 403, 'forbidden')
  const ratio = mockApi('put', `${URL}/${YEAR}/projects.budget_executed_ratio`, null, 204)
  renderTargets()
  const user = userEvent.setup()

  await screen.findByRole('table')
  await user.type(input('projects.delayed'), '0')
  await user.type(input('projects.budget_executed_ratio'), '50')
  await user.click(saveAll())

  expect(await screen.findByText(new RegExp(t('errors.forbidden')))).toHaveTextContent(
    t('indicators.targets.notSaved', { names: name('projects.delayed') }),
  )
  expect(input('projects.delayed')).toHaveValue(40)
  expect(ratio).toHaveLength(1)
})

it('shows a ratio already set as a percentage', async () => {
  renderTargets([{ ...TARGETS[1], target: 0.655 }])

  await screen.findByRole('table')
  expect(input('projects.budget_executed_ratio')).toHaveValue(65.5)
  expect(screen.queryByRole('button', { name: t('indicators.targets.saveAll') })).toBeNull()
})

it('says why the targets could not be read', async () => {
  mockApiError('get', URL, 403, 'forbidden')
  mockApi('get', EVOLUTION, TODAY)
  renderApp(<IndicatorTargets dashboardKey="projects" />, {
    me: makeMe({ dashboards: { projects: 'admin' } }),
  })

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})
