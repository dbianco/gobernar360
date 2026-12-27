import type { MantineTheme } from '@mantine/core'
import { expect, it } from 'vitest'

import { THEME_NAMES, themes } from './theme'

const variablesOf = (name: (typeof THEME_NAMES)[number]) =>
  themes[name].cssVariables(themes[name].theme as MantineTheme) as unknown as Record<
    'light' | 'dark',
    Record<string, string>
  >

it.each(THEME_NAMES)('%s has every color of its own in both themes, and a different one in each', (name) => {
  const { light, dark } = variablesOf(name)
  const own = (variables: Record<string, string>) =>
    Object.keys(variables).filter((variable) => variable.startsWith('--g360-'))
  // The menu is dark in both color schemes, so what is written on it does not change.
  const changes = (variable: string) => !variable.startsWith('--g360-nav-')

  expect(own(dark).sort()).toEqual(own(light).sort())
  expect(own(light).length).toBeGreaterThan(4)
  for (const variable of own(light).filter(changes)) expect(dark[variable]).not.toBe(light[variable])
})

it('gives every look the same names of colors, so a component works in any of them', () => {
  const names = (name: (typeof THEME_NAMES)[number]) => Object.keys(variablesOf(name).light).filter((variable) => variable.startsWith('--g360-')).sort()

  expect(names('forest')).toEqual(names('classic'))
})
