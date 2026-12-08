import {
  createTheme,
  type CSSVariablesResolver,
  type MantineColorsTuple,
  virtualColor,
} from '@mantine/core'

// The navy of the logo's name and the orange of its ring.
const navy: MantineColorsTuple = [
  '#eef3f8', '#d8e3ee', '#b0c6dc', '#86a8c9', '#5f8bb6',
  '#3f6f9d', '#2a5680', '#1c4267', '#12304d', '#0b2136',
]
const amber: MantineColorsTuple = [
  '#fff3e8', '#fde3cd', '#fac79b', '#f7ae72', '#f59a52',
  '#f08433', '#e0701a', '#b9570d', '#8f430a', '#6b3208',
]
// What Mantine paints the dark theme with, from text (0) to the page (8).
const dark: MantineColorsTuple = [
  '#eaf1f8', '#c6d5e4', '#a6bbd0', '#7b94ad', '#304a65',
  '#274059', '#1c3147', '#15273a', '#0c1825', '#08111b',
]

// Large enough to touch and to read without effort, in every form.
const FIELDS = [
  'Autocomplete', 'DateInput', 'FileInput', 'MultiSelect', 'NativeSelect', 'NumberInput',
  'PasswordInput', 'Select', 'TagsInput', 'Textarea', 'TextInput',
]

export const theme = createTheme({
  fontFamily: '"Lexend Variable", system-ui, -apple-system, "Segoe UI", sans-serif',
  headings: {
    fontFamily: '"Lexend Variable", system-ui, -apple-system, "Segoe UI", sans-serif',
    fontWeight: '600',
    sizes: {
      h1: { fontSize: '2.25rem', lineHeight: '1.2' },
      h2: { fontSize: '1.875rem', lineHeight: '1.2' },
      h3: { fontSize: '1.3125rem', lineHeight: '1.3', fontWeight: '500' },
      h4: { fontSize: '1.125rem', lineHeight: '1.35', fontWeight: '500' },
    },
  },
  black: navy[8],
  colors: {
    navy,
    amber,
    dark,
    primary: virtualColor({ name: 'primary', light: 'navy', dark: 'amber' }),
  },
  primaryColor: 'primary',
  primaryShade: { light: 8, dark: 4 },
  autoContrast: true,
  defaultRadius: 'md',
  radius: { xs: '0.25rem', sm: '0.5rem', md: '0.75rem', lg: '1.25rem', xl: '2rem' },
  components: {
    Button: { defaultProps: { radius: 'xl' } },
    Menu: { defaultProps: { shadow: 'md' } },
    Paper: { defaultProps: { radius: 'lg' } },
    Tabs: { defaultProps: { variant: 'pills', radius: 'xl' } },
    // Square: round ones are for choosing one among several.
    Checkbox: { defaultProps: { radius: 'xs' } },
    // Their texts are states, read whole and as they are written.
    Badge: { defaultProps: { size: 'lg', tt: 'none', fw: 500 } },
    Anchor: { defaultProps: { underline: 'always' } },
    ...Object.fromEntries(FIELDS.map((name) => [name, { defaultProps: { size: 'md' } }])),
  },
})

/** Colors Mantine has no name for; everything else uses its own variables. */
export const cssVariables: CSSVariablesResolver = () => ({
  variables: {},
  light: {
    // Behind the cards, which are the color of `--mantine-color-body`.
    '--g360-page': '#e9eef4',
    '--g360-nav': navy[8],
    // The one series of a chart.
    '--g360-series': amber[6],
    // Good and bad news, as text.
    '--g360-better': '#23713a',
    '--g360-worse': '#b42323',
    '--mantine-color-dimmed': '#4d6680',
    '--mantine-color-default-border': '#cbd6e2',
    '--mantine-color-anchor': navy[6],
  },
  dark: {
    '--g360-page': dark[8],
    '--g360-nav': dark[9],
    '--g360-series': amber[4],
    '--g360-better': '#7ed196',
    '--g360-worse': '#ff9a94',
    '--mantine-color-anchor': amber[3],
  },
})
