import {
  createTheme,
  type CSSVariablesResolver,
  type MantineColorsTuple,
  virtualColor,
} from '@mantine/core'

// The forest green of the header and the menu, and the gold of what is selected.
const forest: MantineColorsTuple = [
  '#eef4ec', '#dce8d8', '#bcd2b4', '#9bbb90', '#7ca56e',
  '#5f8c51', '#4a7440', '#375e2d', '#2a4a22', '#1e3718',
]
const gold: MantineColorsTuple = [
  '#fffbe6', '#fcf4c4', '#f9e98c', '#f5dc55', '#f2d22f',
  '#efcb16', '#d1b00f', '#a88c0a', '#7e6a07', '#564904',
]
// What Mantine paints the dark theme with, from text (0) to the page (8).
const dark: MantineColorsTuple = [
  '#f0ebe0', '#d3ccbc', '#b5ad9b', '#8f8878', '#3d4636',
  '#333b2d', '#293124', '#202719', '#161c11', '#0f130b',
]

// Large enough to touch and to read without effort, in every form.
const FIELDS = [
  'Autocomplete', 'DateInput', 'FileInput', 'MultiSelect', 'NativeSelect', 'NumberInput',
  'PasswordInput', 'Select', 'TagsInput', 'Textarea', 'TextInput',
]

export const theme = createTheme({
  fontFamily: '"Nunito Variable", system-ui, -apple-system, "Segoe UI", sans-serif',
  headings: {
    fontFamily: '"Nunito Variable", system-ui, -apple-system, "Segoe UI", sans-serif',
    fontWeight: '600',
    sizes: {
      h1: { fontSize: '2.25rem', lineHeight: '1.2' },
      h2: { fontSize: '1.875rem', lineHeight: '1.2' },
      h3: { fontSize: '1.3125rem', lineHeight: '1.3', fontWeight: '500' },
      h4: { fontSize: '1.125rem', lineHeight: '1.35', fontWeight: '500' },
    },
  },
  black: '#2c2416',
  colors: {
    forest,
    gold,
    dark,
    primary: virtualColor({ name: 'primary', light: 'forest', dark: 'gold' }),
  },
  primaryColor: 'primary',
  primaryShade: { light: 7, dark: 5 },
  autoContrast: true,
  defaultRadius: 'md',
  radius: { xs: '0.25rem', sm: '0.375rem', md: '0.5rem', lg: '0.625rem', xl: '1rem' },
  components: {
    Button: { defaultProps: { radius: 'md' } },
    Menu: { defaultProps: { shadow: 'md' } },
    Paper: { defaultProps: { radius: 'lg' } },
    Tabs: { defaultProps: { variant: 'pills', radius: 'md' } },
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
    '--g360-page': '#faf7f0',
    '--g360-nav': forest[7],
    // The band of figures and the headers of tables.
    '--g360-band': '#f0ebe0',
    '--g360-zebra': '#faf7f0',
    '--g360-heading': forest[7],
    // The one series of a chart.
    '--g360-series': '#6b9a5e',
    // Good and bad news, as text.
    '--g360-better': '#23713a',
    '--g360-worse': '#b42323',
    '--mantine-color-dimmed': '#6b6454',
    '--mantine-color-default-border': '#ddd5c5',
    '--mantine-color-anchor': forest[7],
  },
  dark: {
    '--g360-page': dark[8],
    '--g360-nav': dark[9],
    '--g360-band': dark[7],
    '--g360-zebra': dark[6],
    '--g360-heading': gold[3],
    '--g360-series': '#8fbf80',
    '--g360-better': '#7ed196',
    '--g360-worse': '#ff9a94',
    '--mantine-color-anchor': gold[3],
  },
})
