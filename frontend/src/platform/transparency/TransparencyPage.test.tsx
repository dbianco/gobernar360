import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import App from '../../App'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { makeOverview, ORDINANCES, SCALES } from './testData'
import type { Overview } from './types'

const label = (key: string, options = {}) => t(`transparency.overview.${key}`, options)
const STAFF = 'Nómina de funcionarios'

function renderPage(overview: Partial<Overview> = {}, route = '/open-data/transparency') {
  const loads = mockApi('get', '/transparency', makeOverview(overview))
  mockApi('get', '/transparency/salary-scales', SCALES)
  mockApi('get', '/transparency/ordinances', ORDINANCES)
  renderApp(<App />, { me: makeMe({ managesOpenData: true }), route })
  return loads
}

async function dataset(title: string) {
  const heading = await screen.findByRole('heading', { name: title })
  return within(heading.closest('[data-dataset]') as HTMLElement)
}

/** The four, with what the tests need of the first. */
const withFirst = (values: Partial<Overview['datasets'][number]>): Partial<Overview> => {
  const [first, ...others] = makeOverview().datasets
  return { datasets: [{ ...first, ...values }, ...others] }
}

it('says of each of the four what is missing and where to keep it', async () => {
  renderPage(
    withFirst({
      pending: [
        { code: 'without_salary', params: { count: 2 } },
        { code: 'ended', params: { count: 1 } },
      ],
    }),
  )

  const staff = await dataset(STAFF)
  expect(staff.getByText(label('pending'))).toBeVisible()
  expect(staff.getByText(label('codes.without_salary', { count: 2 }))).toBeVisible()
  expect(staff.getByText(label('codes.ended', { count: 1 }))).toBeVisible()
  expect(staff.getByRole('link', { name: label('keepNamed', { title: STAFF }) })).toHaveAttribute(
    'href',
    '/open-data/transparency/staff',
  )
  expect(staff.getByRole('link', { name: label('details') })).toHaveAttribute(
    'href',
    '/open-data/nomina-de-funcionarios',
  )
  expect(staff.queryByRole('link', { name: t('openData.seePublic') })).not.toBeInTheDocument()
  const tariff = await dataset('Ordenanza tarifaria')
  expect(tariff.getByText(label('upToDate'))).toBeVisible()
  // With nothing shown there is nothing to hand over.
  expect(screen.getByText(label('nothingToHandOver'))).toBeVisible()
  expect(screen.queryByRole('link', { name: label('download') })).not.toBeInTheDocument()
})

it('shows a dataset to the public, and says why it could not', async () => {
  const loads = renderPage()
  const shown = mockApi('put', '/publication/open-data/datasets/escala-salarial', {})
  const path = '/publication/open-data/datasets/ordenanza-tarifaria'
  mockApiError('put', path, 403, 'forbidden')
  const user = userEvent.setup()

  await user.click((await dataset('Escala salarial')).getByRole('switch'))
  await waitFor(() => expect(loads).toHaveLength(2))
  expect(shown.map((request) => request.body)).toEqual([{ published: true }])
  await user.click((await dataset('Ordenanza tarifaria')).getByRole('switch'))

  const alert = (await screen.findByText(t('errors.forbidden'))).closest('[role=alert]')
  await user.click(within(alert as HTMLElement).getByRole('button'))
  expect(screen.queryByText(t('errors.forbidden'))).not.toBeInTheDocument()
})

it('offers the package for the Province and the public page once something is shown', async () => {
  renderPage(withFirst({ published: true, version: 2 }))

  const staff = await dataset(STAFF)
  expect(staff.getByRole('switch')).toBeChecked()
  expect(staff.getByRole('link', { name: t('openData.seePublic') })).toHaveAttribute(
    'href',
    '/p/noetinger/datos#nomina-de-funcionarios',
  )
  expect(screen.getByRole('link', { name: label('download') })).toHaveAttribute(
    'href',
    '/api/transparency/package.zip',
  )
})

it('offers neither while the public page is off', async () => {
  renderPage({ ...withFirst({ published: true, version: 2 }), page_enabled: false })

  expect(await screen.findByText(t('openData.needsPage'))).toBeVisible()
  expect(screen.queryByRole('link', { name: t('openData.seePublic') })).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: label('download') })).not.toBeInTheDocument()
})

it('asks to present the catalogue before anything is shown', async () => {
  renderPage({ ready: false, page_enabled: false })

  expect(await screen.findByText(label('needsCatalog'), { exact: false })).toBeVisible()
  expect(screen.queryByText(t('openData.needsPage'))).not.toBeInTheDocument()
  for (const control of screen.getAllByRole('switch')) expect(control).toBeDisabled()
})

it('has a tab for each thing that is kept, with an address of its own', async () => {
  renderPage({}, '/open-data/transparency/salary')
  const user = userEvent.setup()
  const tab = (key: string) => screen.getByRole('tab', { name: t(`transparency.tabs.${key}`) })

  expect(await screen.findByRole('heading', { name: 'Escala de sept-26' })).toBeVisible()
  expect(tab('salary')).toHaveAttribute('aria-selected', 'true')
  await user.click(tab('ordinances'))
  expect(await screen.findByText(t('transparency.ordinances.intro'))).toBeVisible()
  await user.click(tab('overview'))

  expect(await screen.findByRole('heading', { name: STAFF })).toBeVisible()
})

it('goes to the overview from an address that is not of any tab', async () => {
  renderPage({}, '/open-data/transparency/otra')

  expect(await screen.findByRole('heading', { name: STAFF })).toBeVisible()
})

it('says why the overview cannot be shown', async () => {
  mockApiError('get', '/transparency', 403, 'forbidden')
  renderApp(<App />, { me: makeMe({ managesOpenData: true }), route: '/open-data/transparency' })

  expect(await screen.findByText(t('errors.forbidden'))).toBeVisible()
})
