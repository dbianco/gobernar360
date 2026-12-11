import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { ReportsPage } from './ReportsPage'
import type { ReportPreview, ReportSummary } from './types'

const report = (month: number, fields: Partial<ReportSummary> = {}): ReportSummary => ({
  id: `r-${month}-${fields.version ?? 1}`,
  year: 2026,
  month,
  version: 1,
  status: 'closed',
  closed_at: '2026-11-03T12:00:00Z',
  reopened_at: null,
  published: false,
  ...fields,
})

const PREVIEW: ReportPreview = {
  year: 2026,
  month: 10,
  version: null,
  comments: {},
  note: '',
  content: {
    dashboards: [
      {
        key: 'projects',
        name: 'Proyectos',
        light: 'yellow',
        indicators: [
          { key: 'projects.delayed', name: 'x', unit: null, value: 3, target: 4, on_track: true },
          { key: 'projects.active', name: 'x', unit: null, value: 9, target: null, on_track: null },
        ],
      },
      { key: 'social', name: 'Social', light: null, indicators: [] },
    ],
  },
}

const monthName = (month: number) =>
  t('status.monthYear', { month: t(`status.months.${month}`), year: 2026 })
const row = (month: number) =>
  within(screen.getByRole('rowheader', { name: monthName(month) }).closest('tr') as HTMLElement)

function renderReports(reports: ReportSummary[]) {
  // Only Date is faked so user events and queries keep their real timers.
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 10, 20) })
  const requests = mockApi('get', '/reports', reports)
  renderApp(<ReportsPage />, { me: makeMe({ isAdmin: true }) })
  return requests
}

afterEach(() => vi.useRealTimers())

it('lists the months that ended, last first, with each report version', async () => {
  renderReports([
    report(9, { published: true }),
    report(8, { version: 2 }),
    report(8, { status: 'superseded', reopened_at: '2026-11-02T10:00:00Z' }),
  ])

  await screen.findByRole('rowheader', { name: monthName(10) })
  const months = screen.getAllByRole('rowheader').map((header) => header.textContent)
  expect(months.slice(0, 3)).toEqual([monthName(10), monthName(9), monthName(8)])
  expect(months).toHaveLength(12)
  expect(row(10).getByText(t('reports.states.open'))).toBeInTheDocument()
  expect(row(9).getByText(t('reports.published'))).toBeInTheDocument()
  expect(row(9).getByText('03/11/2026')).toBeInTheDocument()
  expect(row(8).getByText(/versión 2/)).toBeInTheDocument()
  expect(row(8).getByRole('link', { name: t('reports.downloadVersion', { version: 1 }) }))
    .toHaveAttribute('href', '/api/reports/r-8-1/pdf')
  expect(
    row(9).getByRole('link', { name: t('reports.downloadNamed', { month: monthName(9) }) }),
  ).toHaveAttribute('href', '/api/reports/r-9-1/pdf')
})

it('closes a month with a note and a comment per dashboard', async () => {
  renderReports([])
  mockApi('get', '/reports/preview/2026/10', PREVIEW)
  const closes = mockApi('post', '/reports/2026/10/close', report(10), 201)
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.closeNamed', { month: monthName(10) }) }),
  )
  const dialog = await screen.findByRole('dialog')
  expect(
    within(dialog).getByText(t('reports.indicatorsOnTrack', { met: 1, total: 1 }), {
      exact: false,
    }),
  ).toBeInTheDocument()
  await user.type(
    within(dialog).getByLabelText(t('reports.comment', { dashboard: 'Proyectos' })),
    'Un mes con lluvias.',
  )
  await user.type(within(dialog).getByLabelText(t('reports.note')), 'Un mes de obras.')
  await user.click(within(dialog).getByRole('button', { name: t('reports.confirmClose') }))

  await waitFor(() => expect(closes).toHaveLength(1))
  expect(closes[0].body).toEqual({
    comments: { projects: 'Un mes con lluvias.' },
    note: 'Un mes de obras.',
  })
  expect(
    await screen.findByText(t('reports.closed', { month: monthName(10) })),
  ).toBeInTheDocument()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

it('starts a reopened month from its note and its comments', async () => {
  renderReports([report(10, { version: 2, status: 'draft', closed_at: null })])
  mockApi('get', '/reports/preview/2026/10', {
    ...PREVIEW,
    version: 2,
    comments: { social: 'Ya escrito.' },
    note: 'Nota anterior.',
  })
  const user = userEvent.setup()

  expect(await screen.findByText(t('reports.states.draft'), { exact: false })).toBeInTheDocument()
  await user.click(
    screen.getByRole('button', { name: t('reports.closeNamed', { month: monthName(10) }) }),
  )

  expect(
    await screen.findByLabelText(t('reports.comment', { dashboard: 'Social' })),
  ).toHaveValue('Ya escrito.')
  expect(screen.getByLabelText(t('reports.note'))).toHaveValue('Nota anterior.')
})

/** A tab the document opens in, and what the browser needs to make an address for it. */
function stubTab() {
  const tab = { location: { href: '' }, close: vi.fn() }
  vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window)
  URL.createObjectURL = vi.fn(() => 'blob:documento')
  URL.revokeObjectURL = vi.fn()
  return tab
}

it('shows the document with what is typed before closing, without closing', async () => {
  renderReports([])
  mockApi('get', '/reports/preview/2026/10', PREVIEW)
  const documents = mockApi('post', '/reports/preview/2026/10/pdf', {})
  const closes = mockApi('post', '/reports/2026/10/close', report(10), 201)
  const tab = stubTab()
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.closeNamed', { month: monthName(10) }) }),
  )
  const dialog = await screen.findByRole('dialog')
  await user.type(within(dialog).getByLabelText(t('reports.note')), 'Borrador.')
  await user.click(within(dialog).getByRole('button', { name: t('reports.viewPdf') }))

  await waitFor(() => expect(documents).toHaveLength(1))
  expect(documents[0].body).toEqual({ comments: {}, note: 'Borrador.' })
  await waitFor(() => expect(tab.location.href).toBe('blob:documento'))
  expect(closes).toHaveLength(0)
  expect(screen.getByRole('dialog')).toBeInTheDocument()
})

it('says why the document cannot be shown and closes the tab it opened', async () => {
  renderReports([])
  mockApi('get', '/reports/preview/2026/10', PREVIEW)
  mockApiError('post', '/reports/preview/2026/10/pdf', 409, 'conflict')
  const tab = stubTab()
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.closeNamed', { month: monthName(10) }) }),
  )
  await user.click(await screen.findByRole('button', { name: t('reports.viewPdf') }))

  expect(await screen.findByText(t('errors.conflict'))).toBeInTheDocument()
  expect(tab.close).toHaveBeenCalled()
})

it('keeps the dialog open and says why when closing fails', async () => {
  renderReports([])
  mockApi('get', '/reports/preview/2026/10', PREVIEW)
  mockApiError('post', '/reports/2026/10/close', 422, 'month_not_over')
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.closeNamed', { month: monthName(10) }) }),
  )
  await user.click(await screen.findByRole('button', { name: t('reports.confirmClose') }))

  expect(
    await within(screen.getByRole('dialog')).findByText(t('errors.month_not_over')),
  ).toBeInTheDocument()
})

it('reopens a month after asking', async () => {
  renderReports([report(9)])
  const reopens = mockApi('post', '/reports/r-9-1/reopen', report(9, { version: 2 }), 201)
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.reopenNamed', { month: monthName(9) }) }),
  )
  const dialog = await screen.findByRole('dialog')
  expect(dialog).toHaveTextContent(t('reports.reopenBody', { version: 1, next: 2 }))
  await user.click(within(dialog).getByRole('button', { name: t('reports.reopen') }))

  await waitFor(() => expect(reopens).toHaveLength(1))
})

const CHECK = { names_a_person: false, page_on: true }

it('publishes after the dialog, and unpublishes straight away', async () => {
  renderReports([report(9), report(8, { published: true })])
  mockApi('get', '/reports/r-9-1/publication-check', CHECK)
  const publish = mockApi('put', '/reports/r-9-1/publication', null, 204)
  const unpublish = mockApi('put', '/reports/r-8-1/publication', null, 204)
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.publishNamed', { month: monthName(9) }) }),
  )
  const dialog = await screen.findByRole('dialog')
  // Seeing the report is not publishing it.
  expect(publish).toHaveLength(0)
  await waitFor(() => expect(within(dialog).getByRole('button', { name: t('reports.publish') })).toBeEnabled())
  await user.click(within(dialog).getByRole('button', { name: t('reports.publish') }))
  await waitFor(() => expect(publish).toHaveLength(1))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  await user.click(
    screen.getByRole('button', { name: t('reports.unpublishNamed', { month: monthName(8) }) }),
  )

  await waitFor(() => expect(unpublish).toHaveLength(1))
  expect(publish[0].body).toEqual({ published: true })
  expect(unpublish[0].body).toEqual({ published: false })
})

it('shows the document the public will get before publishing', async () => {
  renderReports([report(9)])
  mockApi('get', '/reports/r-9-1/publication-check', CHECK)
  const documents = mockApi('get', '/reports/r-9-1/public-preview.pdf', {})
  const tab = stubTab()
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.publishNamed', { month: monthName(9) }) }),
  )
  await user.click(await screen.findByRole('button', { name: t('reports.viewPublicPdf') }))

  await waitFor(() => expect(documents).toHaveLength(1))
  await waitFor(() => expect(tab.location.href).toBe('blob:documento'))
})

it('does not let a report that names a person be published, and says what to do', async () => {
  renderReports([report(9)])
  mockApi('get', '/reports/r-9-1/publication-check', { names_a_person: true, page_on: true })
  const publish = mockApi('put', '/reports/r-9-1/publication', null, 204)

  await userEvent.click(
    await screen.findByRole('button', { name: t('reports.publishNamed', { month: monthName(9) }) }),
  )

  expect(await screen.findByText(t('reports.namesAPerson'))).toBeInTheDocument()
  const dialog = within(screen.getByRole('dialog'))
  expect(dialog.getByRole('button', { name: t('reports.publish') })).toBeDisabled()
  expect(publish).toHaveLength(0)
})

it('warns that nobody can read a report while the public page is off', async () => {
  renderReports([report(9)])
  mockApi('get', '/reports/r-9-1/publication-check', { names_a_person: false, page_on: false })

  await userEvent.click(
    await screen.findByRole('button', { name: t('reports.publishNamed', { month: monthName(9) }) }),
  )

  expect(await screen.findByText(t('reports.pageOff'))).toBeInTheDocument()
})

it('explains why a report is refused when the server finds a person in it', async () => {
  renderReports([report(9)])
  mockApi('get', '/reports/r-9-1/publication-check', CHECK)
  mockApiError('put', '/reports/r-9-1/publication', 422, 'personal_data')
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.publishNamed', { month: monthName(9) }) }),
  )
  const dialog = await screen.findByRole('dialog')
  await waitFor(() => expect(within(dialog).getByRole('button', { name: t('reports.publish') })).toBeEnabled())
  await user.click(within(dialog).getByRole('button', { name: t('reports.publish') }))

  expect(await screen.findByText(t('errors.personal_data'))).toBeInTheDocument()
})

it('dismisses what it says after closing a month', async () => {
  renderReports([])
  mockApi('get', '/reports/preview/2026/10', PREVIEW)
  mockApi('post', '/reports/2026/10/close', report(10), 201)
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.closeNamed', { month: monthName(10) }) }),
  )
  await user.click(await screen.findByRole('button', { name: t('reports.confirmClose') }))
  const closed = t('reports.closed', { month: monthName(10) })
  const notice = (await screen.findByText(closed)).closest('[role="alert"]') as HTMLElement
  await user.click(within(notice).getByRole('button'))

  await waitFor(() => expect(screen.queryByText(closed)).not.toBeInTheDocument())
})

it('leaves a month open when the dialog is cancelled', async () => {
  renderReports([])
  mockApi('get', '/reports/preview/2026/10', PREVIEW)
  const closes = mockApi('post', '/reports/2026/10/close', report(10), 201)
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('button', { name: t('reports.closeNamed', { month: monthName(10) }) }),
  )
  await user.click(await screen.findByRole('button', { name: t('app.cancel') }))

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(closes).toHaveLength(0)
})

it('says why the preview of a month cannot be read', async () => {
  renderReports([])
  mockApiError('get', '/reports/preview/2026/10', 403, 'forbidden')

  await userEvent.click(
    await screen.findByRole('button', { name: t('reports.closeNamed', { month: monthName(10) }) }),
  )

  const dialog = await screen.findByRole('dialog')
  expect(await within(dialog).findByText(t('errors.forbidden'))).toBeInTheDocument()
  expect(
    within(dialog).queryByRole('button', { name: t('reports.confirmClose') }),
  ).not.toBeInTheDocument()
})

it('says why the reports cannot be listed', async () => {
  mockApiError('get', '/reports', 403, 'forbidden')
  renderApp(<ReportsPage />, { me: makeMe({ isAdmin: true }) })

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})
