import type { MantineTheme } from '@mantine/core'
import { expect, it } from 'vitest'

import { cssVariables, theme } from './theme'

it('has every color of its own in both themes, and a different one in each', () => {
  const { light, dark } = cssVariables(theme as MantineTheme) as unknown as Record<
    'light' | 'dark',
    Record<string, string>
  >
  const own = (variables: Record<string, string>) =>
    Object.keys(variables).filter((name) => name.startsWith('--g360-'))

  expect(own(dark).sort()).toEqual(own(light).sort())
  expect(own(light).length).toBeGreaterThan(4)
  for (const name of own(light)) expect(dark[name]).not.toBe(light[name])
})
