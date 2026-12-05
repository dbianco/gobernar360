import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { HistoryPanel } from './HistoryPanel'
import { makeLine } from './testData'
import { BASE, renderBudget } from './testRender'
import type { Line, LineChange, LineEvent } from './types'

const label = (key: string, options = {}) => t(`budget.history.${key}`, options)
const change = (
  field: LineChange['field'],
  before: string | null,
  after: string | null,
  detail = '',
): LineChange => ({ field, detail, before, after })

function makeEvent(overrides: Partial<LineEvent> = {}): LineEvent {
  return {
    id: 'e-1',
    happened_at: '2026-11-20T15:30:00Z',
    author: 'Ana Pérez',
    source: 'manual',
    file_name: '',
    reason: '',
    created: false,
    changes: [change('approved', '1000.00', '1200.50')],
    ...overrides,
  }
}

function renderHistory(items: LineEvent[], line: Line = makeLine(), total = items.length) {
  const requests = mockApi('get', `${BASE}/lines/l-1/history`, { items, total } as never)
  renderBudget(<HistoryPanel line={line} />, { level: 'viewer' })
  return requests
}

const rows = async () => {
  await screen.findByRole('table')
  return screen.getAllByRole('row').slice(1)
}

it('says who changed what, when and how', async () => {
  renderHistory([
    makeEvent({
      reason: 'Error de coma',
      changes: [
        change('approved', '1000.00', '1200.50'),
        change('paid', '300.00', null, '1'),
        change('name', 'Pavimento', 'Pavimento urbano'),
      ],
    }),
    makeEvent({
      id: 'e-2',
      source: 'import',
      file_name: 'ejecucion.xlsx',
      changes: [change('committed', null, '-5.10', '9')],
    }),
    makeEvent({
      id: 'e-3',
      source: 'undo',
      file_name: 'partidas.csv',
      author: '',
      changes: [change('category', '07 Cultura', null, 'Área')],
    }),
  ])

  const [manual, file, undone] = await rows()
  expect(manual).toHaveTextContent(/20\/11\/2026/)
  expect(manual).toHaveTextContent('Ana Pérez')
  expect(within(manual).getByText(label('sources.manual'))).toBeInTheDocument()
  expect(within(manual).getByText(/^Aprobado: \$\s1\.000,00 → \$\s1\.200,50$/)).toBeInTheDocument()
  // Emptied is not zero.
  expect(within(manual).getByText(/^Pagado de enero: \$\s300,00 → sin dato$/)).toBeInTheDocument()
  expect(within(manual).getByText('Nombre: Pavimento → Pavimento urbano')).toBeInTheDocument()
  expect(within(manual).getByText(label('reason', { reason: 'Error de coma' }))).toBeVisible()
  expect(file).not.toHaveTextContent('Motivo')
  expect(file).toHaveTextContent(label('sources.import', { file: 'ejecucion.xlsx' }))
  expect(
    within(file).getByText(/^Comprometido de septiembre: sin dato → -\$\s5,10$/),
  ).toBeInTheDocument()
  expect(undone).toHaveTextContent(label('sources.undo', { file: 'partidas.csv' }))
  expect(undone).toHaveTextContent(t('app.none'))
  expect(within(undone).getByText('Área: 07 Cultura → sin dato')).toBeInTheDocument()
})

it('tells how a line began from how it changed, and names its modifications', async () => {
  renderHistory(
    [
      makeEvent({
        changes: [
          change('modification', '2026-04-15 | 200.00 | Decreto 31', '2026-04-15 | -20.00 | '),
        ],
      }),
      makeEvent({
        id: 'e-2',
        created: true,
        changes: [change('code', null, '11'), change('approved', null, '5.00')],
      }),
    ],
    makeLine({ kind: 'resource' }),
  )

  const [modified, created] = await rows()
  expect(
    within(modified).getByText(
      /^Modificación: 15\/04\/2026, \$\s200,00, Decreto 31 → 15\/04\/2026, -\$\s20,00$/,
    ),
  ).toBeInTheDocument()
  expect(within(created).getByText(label('created'))).toBeInTheDocument()
  expect(within(created).getByText('Código: 11')).toBeInTheDocument()
  expect(within(created).getByText(/^Estimado para el año: \$\s5,00$/)).toBeInTheDocument()
})

it('shows a whole year loaded at once a few values at a time', async () => {
  const months = (count: number) =>
    Array.from({ length: count }, (_, index) => change('paid', null, '1.00', String(index + 1)))
  renderHistory([
    makeEvent({ changes: months(12) }),
    // One more is shown: a button would take its place.
    makeEvent({ id: 'e-2', changes: months(5) }),
  ])
  const user = userEvent.setup()
  const [long, short] = await rows()

  expect(within(long).getAllByText(/^Pagado de/)).toHaveLength(4)
  expect(within(short).getAllByText(/^Pagado de/)).toHaveLength(5)
  expect(within(short).queryByRole('button')).not.toBeInTheDocument()
  await user.click(within(long).getByRole('button', { name: label('more', { count: 8 }) }))
  expect(within(long).getAllByText(/^Pagado de/)).toHaveLength(12)
  await user.click(within(long).getByRole('button', { name: label('less') }))
  expect(within(long).getAllByText(/^Pagado de/)).toHaveLength(4)
})

it('goes back as far as there are changes', async () => {
  const requests = renderHistory([makeEvent()], makeLine(), 25)
  await rows()

  await userEvent.click(screen.getByRole('button', { name: t('app.pager.next') }))

  await waitFor(() =>
    expect(Object.fromEntries(requests.at(-1)!.url.searchParams)).toEqual({
      limit: '10',
      offset: '10',
    }),
  )
})

it('says when there are no changes yet', async () => {
  renderHistory([])
  expect(await screen.findByText(label('empty'))).toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})

it('says why the history cannot be shown', async () => {
  mockApiError('get', `${BASE}/lines/l-1/history`, 403, 'forbidden')
  renderBudget(<HistoryPanel line={makeLine()} />)

  expect(await screen.findByText(t('errors.forbidden'))).toBeInTheDocument()
})
