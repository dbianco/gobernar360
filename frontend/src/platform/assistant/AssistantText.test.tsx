import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp } from '../../test/render'
import { AssistantText } from './AssistantText'

it('shows paragraphs, and the lines that start with a dash as a list', () => {
  renderApp(<AssistantText text={'La situación mejora.\n\n- Primero\n- Segundo\nCierre.'} />, {
    me: makeMe(),
  })

  expect(screen.getByText('La situación mejora.')).toBeInTheDocument()
  const items = screen.getAllByRole('listitem')
  expect(items.map((item) => item.textContent)).toEqual(['Primero', 'Segundo'])
  expect(screen.getByText('Cierre.')).toBeInTheDocument()
})

it('never reads the text as HTML', () => {
  const { container } = renderApp(
    <AssistantText text={'<b>x</b> <img src=x onerror=alert(1)>'} />,
    { me: makeMe() },
  )

  expect(screen.getByText('<b>x</b> <img src=x onerror=alert(1)>')).toBeInTheDocument()
  expect(container.querySelector('b, img')).toBeNull()
})
