import { MantineProvider } from '@mantine/core'
import { type ReactNode, useEffect } from 'react'

import { DEFAULT_THEME, isThemeName, type ThemeName, themes } from '../theme'
import { useAuth } from './authContext'

const STORAGE_KEY = 'g360.theme'

/** The look of the last visit, so that a page does not start in another one. */
function remembered(): ThemeName {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    return isThemeName(stored) ? stored : DEFAULT_THEME
  } catch {
    return DEFAULT_THEME
  }
}

/**
 * Paints the app with the look the active municipality chose (never a member's own choice).
 * Signed out, or before the answer of `/auth/me`, it keeps the look of the last visit.
 */
export function AppTheme({ children }: { children: ReactNode }) {
  const { me, isLoading } = useAuth()
  const name = me ? (isThemeName(me.theme) ? me.theme : DEFAULT_THEME) : remembered()

  useEffect(() => {
    document.documentElement.dataset.g360Theme = name
    // Only a signed-in answer is worth remembering.
    if (me && !isLoading) {
      try {
        localStorage.setItem(STORAGE_KEY, name)
      } catch {
        // A browser that keeps nothing starts with the default look.
      }
    }
  }, [name, me, isLoading])

  const look = themes[name]
  return (
    <MantineProvider
      theme={look.theme}
      cssVariablesResolver={look.cssVariables}
      defaultColorScheme="auto"
    >
      {children}
    </MantineProvider>
  )
}
