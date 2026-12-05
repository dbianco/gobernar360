import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { expect, it } from 'vitest'

import App from '../../App'
import type { AccessLevel } from '../../platform/types'
import { t } from '../../test/render'
import { mockApi } from '../../test/server'
import ProcurementRoutes from './routes'
import { makeRow, makeSummary, makeTender } from './testData'
import { BASE, renderProcurement } from './testRender'

function renderRoutes(level: AccessLevel, route = '/d/procurement') {
  mockApi('get', `${BASE}/summary`, makeSummary() as never)
  mockApi('get', `${BASE}/tenders`, { items: [makeRow()], total: 1 } as never)
  mockApi('get', `${BASE}/tenders/t-1`, makeTender() as never)
  mockApi('get', `${BASE}/tenders/t-1/history`, { items: [], total: 0 })
  mockApi('get', `${BASE}/settings`, { buyer_name: '', buyer_tax_id: '', closing_alert_days: 3 })
  mockApi('get', `${BASE}/targets`, [])
  return renderProcurement(
    <Routes>
      <Route path="/d/procurement/*" element={<ProcurementRoutes />} />
    </Routes>,
    { level, route },
  )
}

const tab = (key: string) => screen.queryByRole('tab', { name: t(`procurement.tabs.${key}`) })
const closing = () => screen.findByRole('region', { name: t('procurement.summary.closing') })

it.each([
  ['viewer', ['summary', 'tenders']],
  ['editor', ['summary', 'tenders']],
  ['admin', ['summary', 'tenders', 'parameters']],
] as const)('offers a %s the sections they can use', async (level, sections) => {
  renderRoutes(level)

  await closing()
  expect(screen.getAllByRole('tab').map((element) => element.textContent)).toEqual(
    sections.map((key) => t(`procurement.tabs.${key}`)),
  )
})

it('keeps an editor out of the parameters', async () => {
  renderRoutes('editor', '/d/procurement/parameters')

  expect(await screen.findByText(t('dashboards.forbiddenTitle'))).toBeInTheDocument()
})

it('moves between sections with the tabs', async () => {
  renderRoutes('admin')
  const user = userEvent.setup()
  await closing()

  await user.click(tab('tenders')!)
  await user.click(await screen.findByRole('link', { name: 'Pavimento' }))
  // A purchase is part of the purchases.
  expect(await screen.findByRole('heading', { name: 'Pavimento' })).toBeInTheDocument()
  expect(tab('tenders')).toHaveAttribute('aria-selected', 'true')
  await user.click(tab('parameters')!)
  expect(
    await screen.findByRole('region', { name: t('procurement.parameters.title') }),
  ).toBeInTheDocument()
  await user.click(tab('summary')!)

  await waitFor(() => expect(tab('summary')).toHaveAttribute('aria-selected', 'true'))
})

it('is one of the dashboards of the application', async () => {
  renderRoutes('viewer').unmount()

  renderProcurement(<App />, { level: 'viewer' })

  expect(
    await screen.findByRole('heading', { name: t('procurement.title'), level: 2 }),
  ).toBeVisible()
  expect(await closing()).toBeVisible()
})

it('goes to the summary from an address that does not exist', async () => {
  renderRoutes('viewer', '/d/procurement/nothing')

  expect(await closing()).toBeInTheDocument()
})
