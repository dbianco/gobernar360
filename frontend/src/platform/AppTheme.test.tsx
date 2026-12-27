import { screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'

import { makeMe } from '../test/fixtures'
import { renderApp } from '../test/render'
import { AppTheme } from './AppTheme'

const root = () => document.documentElement.dataset.g360Theme

afterEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.g360Theme
})

it('paints with the look the active municipality chose', async () => {
  renderApp(
    <AppTheme>
      <p>contenido</p>
    </AppTheme>,
    { me: makeMe({ theme: 'forest' }) },
  )

  await screen.findByText('contenido')
  await expect.poll(root).toBe('forest')
  expect(localStorage.getItem('g360.theme')).toBe('forest')
})

it('falls back to the classic look for one it does not know', async () => {
  renderApp(
    <AppTheme>
      <p>contenido</p>
    </AppTheme>,
    { me: makeMe({ theme: 'neon' }) },
  )

  await screen.findByText('contenido')
  await expect.poll(root).toBe('classic')
})

it('keeps the look of the last visit while nobody is signed in', async () => {
  localStorage.setItem('g360.theme', 'forest')

  renderApp(
    <AppTheme>
      <p>contenido</p>
    </AppTheme>,
    { me: null },
  )

  await screen.findByText('contenido')
  await expect.poll(root).toBe('forest')
})
