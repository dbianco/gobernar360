import { render, screen } from '@testing-library/react'
import { MantineProvider } from '@mantine/core'
import { expect, it } from 'vitest'

import { PageHead } from './PageHead'

const show = (node: React.ReactNode) => render(<MantineProvider>{node}</MantineProvider>)

it('shows the title as the page heading, with its sections beside it', () => {
  show(
    <PageHead title="Gabinete">
      <nav aria-label="Secciones">tabs</nav>
    </PageHead>,
  )

  expect(screen.getByRole('heading', { level: 2, name: 'Gabinete' })).toBeInTheDocument()
  const head = screen.getByRole('heading', { name: 'Gabinete' }).closest('[data-page-head]')
  expect(head).toContainElement(screen.getByRole('navigation', { name: 'Secciones' }))
})

it('is only a title when the page has no sections', () => {
  show(<PageHead title="Mapas" />)

  expect(screen.getByRole('heading', { name: 'Mapas' })).toBeInTheDocument()
})
