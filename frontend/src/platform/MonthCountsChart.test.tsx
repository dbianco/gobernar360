import { fireEvent, waitFor } from '@testing-library/react'
import type { ReactElement } from 'react'
import { expect, it, vi } from 'vitest'

import { renderApp } from '../test/render'
import { MonthCountsChart } from './MonthCountsChart'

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

const months = (...counts: number[]) =>
  Array.from({ length: 12 }, (_, index) => ({ month: index + 1, counts }))

it('draws a year after the one it is compared with, and says which is which', async () => {
  const { container } = renderApp(
    <MonthCountsChart
      title="Siniestros por mes"
      monthHelp="Mes"
      series={[
        { label: '2026', help: 'Este año' },
        { label: '2025', help: 'El anterior' },
      ]}
      months={months(1200, 900)}
    />,
    { me: null },
  )
  await waitFor(() => expect(container.querySelectorAll('.recharts-bar-rectangle')).toHaveLength(24))
  expect(container.querySelector('.recharts-legend-wrapper')).toHaveTextContent('20252026')
  fireEvent.mouseMove(container.querySelector('.recharts-wrapper')!, { clientX: 110, clientY: 20 })
  const tooltip = container.querySelector('.recharts-tooltip-wrapper')!
  await waitFor(() => expect(tooltip).toHaveTextContent(/Enero|Febrero/))
  expect(tooltip).toHaveTextContent('2026 : 1.200')
})

it('one alone is named by the title', async () => {
  const { container } = renderApp(
    <MonthCountsChart
      title="Multas por mes"
      monthHelp="Mes"
      series={[{ label: 'Multas', help: 'Del mes' }]}
      months={months(5)}
    />,
    { me: null },
  )
  await waitFor(() => expect(container.querySelectorAll('.recharts-bar-rectangle')).toHaveLength(12))
  expect(container.querySelector('.recharts-legend-wrapper')).toBeNull()
})
