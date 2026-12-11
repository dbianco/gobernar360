import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { expect, it } from 'vitest'

import { renderApp } from '../../test/render'
import { ParameterTabs } from './ParameterTabs'

function Draft() {
  const [text, setText] = useState('')
  return <input aria-label="Borrador" value={text} onChange={(event) => setText(event.target.value)} />
}

const TABS = [
  { value: 'lists', label: 'Listas', content: <p>Contenido de listas</p> },
  { value: 'tools', label: 'Herramientas', count: 6, content: <Draft /> },
]

it('shows the first tab, with the count beside the name of the others', async () => {
  renderApp(<ParameterTabs tabs={TABS} />, { me: null })

  expect(await screen.findByRole('tab', { name: 'Listas', selected: true })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Herramientas 6' })).toBeInTheDocument()
  expect(screen.getByText('Contenido de listas')).toBeVisible()
  // Not built until opened.
  expect(screen.queryByRole('textbox', { name: 'Borrador' })).toBeNull()
})

it('builds a tab when it is opened and keeps what was typed in it when leaving', async () => {
  renderApp(<ParameterTabs tabs={TABS} />, { me: null })
  const user = userEvent.setup()

  await user.click(await screen.findByRole('tab', { name: 'Herramientas 6' }))
  await user.type(screen.getByRole('textbox', { name: 'Borrador' }), 'a medias')
  await user.click(screen.getByRole('tab', { name: 'Listas' }))
  await user.click(screen.getByRole('tab', { name: 'Herramientas 6' }))

  expect(screen.getByRole('textbox', { name: 'Borrador' })).toHaveValue('a medias')
})

it('opens the tab asked for', async () => {
  renderApp(<ParameterTabs tabs={TABS} defaultValue="tools" />, { me: null })

  expect(await screen.findByRole('tab', { name: 'Herramientas 6', selected: true })).toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: 'Borrador' })).toBeVisible()
})
