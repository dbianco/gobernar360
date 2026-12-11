import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import { renderApp, t } from '../../test/render'
import { DisplayTools } from './DisplayTools'
import { readTextSize } from './textSize'

afterEach(() => {
  delete document.documentElement.dataset.textSize
  document.documentElement.removeAttribute('data-mantine-color-scheme')
})

const render = () => renderApp(<DisplayTools />, { me: null })
const openSizes = () =>
  userEvent.click(screen.getByRole('button', { name: t('display.textSize') }))
const size = (key: string) => screen.findByRole('menuitemradio', { name: t(`display.sizes.${key}`) })

it('changes the size of the letters, keeps it and stays open to compare', async () => {
  render()
  await openSizes()
  expect(await size('normal')).toHaveAttribute('aria-checked', 'true')

  await userEvent.click(await size('larger'))

  expect(document.documentElement.dataset.textSize).toBe('larger')
  expect(window.localStorage.getItem('g360-text-size')).toBe('larger')
  expect(await size('larger')).toHaveAttribute('aria-checked', 'true')
  expect(await size('normal')).toHaveAttribute('aria-checked', 'false')
})

it('names the button on hover, as the theme one does', async () => {
  render()

  await userEvent.hover(screen.getByRole('button', { name: t('display.textSize') }))

  expect(await screen.findByRole('tooltip', { name: t('display.textSize') })).toBeVisible()
})

it('starts from the size the page already has', async () => {
  document.documentElement.dataset.textSize = 'large'
  render()
  await openSizes()

  expect(await size('large')).toHaveAttribute('aria-checked', 'true')
})

it('takes a size it does not know as the normal one', () => {
  document.documentElement.dataset.textSize = 'huge'
  expect(readTextSize()).toBe('normal')
})

it('changes the size even if the browser refuses to keep it', async () => {
  render()
  await openSizes()
  const set = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('storage is blocked')
  })

  await userEvent.click(await size('small'))
  set.mockRestore()

  expect(document.documentElement.dataset.textSize).toBe('small')
})

it('goes from the light theme to the dark one and back, with the lamp lit only in the light', async () => {
  const { container } = render()
  expect(container.querySelector('[data-lit]')).toHaveAttribute('data-lit', 'true')

  await userEvent.click(screen.getByRole('button', { name: t('display.darkTheme') }))

  expect(document.documentElement).toHaveAttribute('data-mantine-color-scheme', 'dark')
  expect(container.querySelector('[data-lit]')).toHaveAttribute('data-lit', 'false')

  await userEvent.click(screen.getByRole('button', { name: t('display.lightTheme') }))

  expect(document.documentElement).toHaveAttribute('data-mantine-color-scheme', 'light')
})
