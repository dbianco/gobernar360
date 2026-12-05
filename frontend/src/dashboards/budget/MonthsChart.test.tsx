import { fireEvent, waitFor } from '@testing-library/react'
import type { ReactElement } from 'react'
import { expect, it, vi } from 'vitest'

import { renderApp } from '../../test/render'
import { MonthsChart } from './MonthsChart'

// jsdom lays nothing out: give the chart a size so that it draws.
vi.mock('recharts', async (importOriginal) => {
  const recharts = await importOriginal<typeof import('recharts')>()
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement }) => (
      <recharts.ResponsiveContainer width={600} height={300}>
        {children}
      </recharts.ResponsiveContainer>
    ),
  }
})

const SERIES = [
  { key: 'paid', label: 'Pagado', color: 'red' },
  { key: 'committed', label: 'Comprometido', color: 'blue' },
]
const MONTHS = Array.from({ length: 12 }, (_, index) => ({
  month: index + 1,
  committed: index === 0 ? '45000000.25' : '30000000.00',
  paid: '15000000.00',
}))

it('draws both phases of each month, with their names and their amounts', async () => {
  const { container } = renderApp(
    <MonthsChart title="Gastos por mes" currency="ARS" series={SERIES} months={MONTHS} />,
    { me: null },
  )

  await waitFor(() => expect(container.querySelectorAll('.recharts-bar-rectangle')).toHaveLength(24))
  // In the order of the bars, not by name.
  expect(container.querySelector('.recharts-legend-wrapper')).toHaveTextContent(
    'PagadoComprometido',
  )
  // The axis has no room for the zeros.
  await waitFor(() => expect(container.textContent).toMatch(/\$\s?60\sM/))
  fireEvent.mouseMove(container.querySelector('.recharts-wrapper')!, { clientX: 110, clientY: 20 })
  const tooltip = container.querySelector('.recharts-tooltip-wrapper')!
  await waitFor(() => expect(tooltip).toHaveTextContent('Enero'))
  expect(tooltip.textContent).toMatch(/Comprometido : \$\s45\.000\.000/)
})
