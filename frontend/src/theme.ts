import {
  createTheme,
  type CSSVariablesResolver,
  type MantineColorsTuple,
  type MantinePrimaryShade,
  type MantineThemeOverride,
  virtualColor,
} from '@mantine/core'

/** The looks a municipality can choose for the web app; the first is what it has until then. */
export const THEME_NAMES = ['classic', 'forest'] as const
export type ThemeName = (typeof THEME_NAMES)[number]
export const DEFAULT_THEME: ThemeName = 'classic'

export const isThemeName = (value: unknown): value is ThemeName =>
  (THEME_NAMES as readonly unknown[]).includes(value)

// ---- classic: the navy of the logo's name and the orange of its ring ----
const navy: MantineColorsTuple = [
  '#eef3f8', '#d8e3ee', '#b0c6dc', '#86a8c9', '#5f8bb6',
  '#3f6f9d', '#2a5680', '#1c4267', '#12304d', '#0b2136',
]
const amber: MantineColorsTuple = [
  '#fff3e8', '#fde3cd', '#fac79b', '#f7ae72', '#f59a52',
  '#f08433', '#e0701a', '#b9570d', '#8f430a', '#6b3208',
]
// What Mantine paints the dark theme with, from text (0) to the page (8).
const navyDark: MantineColorsTuple = [
  '#eaf1f8', '#c6d5e4', '#a6bbd0', '#7b94ad', '#304a65',
  '#274059', '#1c3147', '#15273a', '#0c1825', '#08111b',
]

// ---- forest: the green of the header and the menu, and the gold of what is selected ----
const forest: MantineColorsTuple = [
  '#eef4ec', '#dce8d8', '#bcd2b4', '#9bbb90', '#7ca56e',
  '#5f8c51', '#4a7440', '#375e2d', '#2a4a22', '#1e3718',
]
const gold: MantineColorsTuple = [
  '#fffbe6', '#fcf4c4', '#f9e98c', '#f5dc55', '#f2d22f',
  '#efcb16', '#d1b00f', '#a88c0a', '#7e6a07', '#564904',
]
const forestDark: MantineColorsTuple = [
  '#f0ebe0', '#d3ccbc', '#b5ad9b', '#8f8878', '#3d4636',
  '#333b2d', '#293124', '#202719', '#161c11', '#0f130b',
]

// Large enough to touch and to read without effort, in every form.
const FIELDS = [
  'Autocomplete', 'DateInput', 'FileInput', 'MultiSelect', 'NativeSelect', 'NumberInput',
  'PasswordInput', 'Select', 'TagsInput', 'Textarea', 'TextInput',
]

interface Look {
  font: string
  black: string
  primary: { light: string; dark: string }
  shade: MantinePrimaryShade
  palettes: Record<string, MantineColorsTuple>
  radius: MantineThemeOverride['radius']
  buttonRadius: string
  tabsRadius: string
  variables: CSSVariablesResolver
}

function build(look: Look): MantineThemeOverride {
  return createTheme({
    fontFamily: look.font,
    headings: {
      fontFamily: look.font,
      fontWeight: '600',
      sizes: {
        h1: { fontSize: '2.25rem', lineHeight: '1.2' },
        h2: { fontSize: '1.875rem', lineHeight: '1.2' },
        h3: { fontSize: '1.3125rem', lineHeight: '1.3', fontWeight: '500' },
        h4: { fontSize: '1.125rem', lineHeight: '1.35', fontWeight: '500' },
      },
    },
    black: look.black,
    colors: {
      ...look.palettes,
      primary: virtualColor({
        name: 'primary',
        light: look.primary.light,
        dark: look.primary.dark,
      }),
    },
    primaryColor: 'primary',
    primaryShade: look.shade,
    autoContrast: true,
    defaultRadius: 'md',
    radius: look.radius,
    components: {
      Button: { defaultProps: { radius: look.buttonRadius } },
      Menu: { defaultProps: { shadow: 'md' } },
      Paper: { defaultProps: { radius: 'lg' } },
      Tabs: { defaultProps: { variant: 'pills', radius: look.tabsRadius } },
      // Square: round ones are for choosing one among several.
      Checkbox: { defaultProps: { radius: 'xs' } },
      // Their texts are states, read whole and as they are written.
      Badge: { defaultProps: { size: 'lg', tt: 'none', fw: 500 } },
      Anchor: { defaultProps: { underline: 'always' } },
      ...Object.fromEntries(FIELDS.map((name) => [name, { defaultProps: { size: 'md' } }])),
    },
  })
}

const SANS = 'system-ui, -apple-system, "Segoe UI", sans-serif'

/*
 * What is common to the colors of every look: `--g360-page` behind the cards (which are
 * `--mantine-color-body`), `--g360-nav` the menu, `--g360-series` the one series of a chart,
 * `--g360-better`/`--g360-worse` good and bad news as text, `--g360-band` and `--g360-zebra`
 * the figures' band and the stripes of tables, `--g360-heading` the titles, and the
 * `--g360-nav-*` ones what is written on the menu (it is dark in both color schemes).
 */
const classic: Look = {
  font: `"Lexend Variable", ${SANS}`,
  black: navy[8],
  primary: { light: 'navy', dark: 'amber' },
  shade: { light: 8, dark: 4 } as MantinePrimaryShade,
  palettes: { navy, amber, dark: navyDark },
  radius: { xs: '0.25rem', sm: '0.5rem', md: '0.75rem', lg: '1.25rem', xl: '2rem' },
  buttonRadius: 'xl',
  tabsRadius: 'xl',
  variables: () => ({
    variables: {},
    light: {
      '--g360-page': '#e9eef4',
      '--g360-nav': navy[8],
      '--g360-band': '#e9eef4',
      '--g360-zebra': '#f4f7fa',
      '--g360-heading': navy[8],
      '--g360-series': amber[6],
      '--g360-better': '#23713a',
      '--g360-worse': '#b42323',
      '--mantine-color-dimmed': '#4d6680',
      '--mantine-color-default-border': '#cbd6e2',
      '--mantine-color-anchor': navy[6],
    },
    dark: {
      '--g360-page': navyDark[8],
      '--g360-nav': navyDark[9],
      '--g360-band': navyDark[7],
      '--g360-zebra': navyDark[6],
      '--g360-heading': navyDark[0],
      '--g360-series': amber[4],
      '--g360-better': '#7ed196',
      '--g360-worse': '#ff9a94',
      '--mantine-color-anchor': amber[3],
    },
  }),
}

const forestLook: Look = {
  font: `"Nunito Variable", ${SANS}`,
  black: '#2c2416',
  primary: { light: 'forest', dark: 'gold' },
  shade: { light: 7, dark: 5 } as MantinePrimaryShade,
  palettes: { forest, gold, dark: forestDark },
  radius: { xs: '0.25rem', sm: '0.375rem', md: '0.5rem', lg: '0.625rem', xl: '1rem' },
  buttonRadius: 'md',
  tabsRadius: 'md',
  variables: () => ({
    variables: {},
    light: {
      '--g360-page': '#faf7f0',
      '--g360-nav': forest[7],
      '--g360-band': '#f0ebe0',
      '--g360-zebra': '#faf7f0',
      '--g360-heading': forest[7],
      '--g360-series': '#6b9a5e',
      '--g360-better': '#23713a',
      '--g360-worse': '#b42323',
      '--mantine-color-dimmed': '#6b6454',
      '--mantine-color-default-border': '#ddd5c5',
      '--mantine-color-anchor': forest[7],
    },
    dark: {
      '--g360-page': forestDark[8],
      '--g360-nav': forestDark[9],
      '--g360-band': forestDark[7],
      '--g360-zebra': forestDark[6],
      '--g360-heading': gold[3],
      '--g360-series': '#8fbf80',
      '--g360-better': '#7ed196',
      '--g360-worse': '#ff9a94',
      '--mantine-color-anchor': gold[3],
    },
  }),
}

/** The menu's own colors, the same in light and dark. */
const menu = (select: string, ink: string, hover: string, muted: string, focus: string, weight: string, radius: string) => ({
  '--g360-nav-select': select,
  '--g360-nav-select-ink': ink,
  '--g360-nav-select-hover': hover,
  '--g360-nav-muted': muted,
  '--g360-nav-focus': focus,
  '--g360-nav-weight': weight,
  '--g360-nav-radius': radius,
})

function withMenu(look: Look, variables: Record<string, string>): CSSVariablesResolver {
  return (theme) => {
    const base = look.variables(theme)
    return {
      ...base,
      light: { ...base.light, ...variables },
      dark: { ...base.dark, ...variables },
    }
  }
}

const classicMenu = menu('#ffffff', navy[8], navy[1], '#b5c7d9', amber[2], '600', '2rem')
const forestMenu = menu(gold[5], '#1e2a1a', gold[4], '#c9d8c3', gold[5], '700', '0.5rem')

export const themes: Record<
  ThemeName,
  { theme: MantineThemeOverride; cssVariables: CSSVariablesResolver }
> = {
  classic: { theme: build(classic), cssVariables: withMenu(classic, classicMenu) },
  forest: { theme: build(forestLook), cssVariables: withMenu(forestLook, forestMenu) },
}

/** The look every test renders with. */
export const theme = themes.classic.theme
export const cssVariables = themes.classic.cssVariables
