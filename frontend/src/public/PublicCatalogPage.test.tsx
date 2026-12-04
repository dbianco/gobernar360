import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import App from '../App'
import { renderApp, t } from '../test/render'
import { mockApi, mockApiError } from '../test/server'
import type { PublicCatalog, PublicVersion } from './types'

const label = (key: string, options = {}) => t(`public.catalog.${key}`, options)

const CATALOG: PublicCatalog = {
  slug: 'noetinger',
  name: 'Noetinger',
  kind: 'municipality',
  title: 'Datos abiertos de Noetinger',
  description: 'Lo que publica el municipio.',
  publisher_name: 'Municipalidad de Noetinger',
  publisher_email: 'transparencia@noetinger.gob.ar',
  license: {
    name: 'Creative Commons Attribution 4.0',
    url: 'https://creativecommons.org/licenses/by/4.0/',
  },
  datasets: [
    {
      key: 'indicadores-mensuales',
      title: 'Indicadores de gestión por mes',
      description: 'Valor de cada indicador publicado.',
      themes: ['Gobierno y sector público'],
      periodicity: 'Mensualmente',
      source: '',
      temporal: ['2025-12-01', '2026-10-31'],
      modified_at: '2026-11-01T12:00:00Z',
      version: { number: 2, published_at: '2026-11-02T15:00:00Z', author: null },
      rows: 11,
      columns: [
        { name: 'indice_tiempo', type: 'date', description: 'Primer día del mes.', units: '' },
        {
          name: 'presupuesto_ejecutado',
          type: 'number',
          description: 'Presupuesto ejecutado.',
          units: 'Proporción de 0 a 1',
        },
      ],
      downloads: [
        { format: 'csv', path: '/datasets/indicadores-mensuales.csv', bytes: 440 },
        { format: 'json', path: '/datasets/indicadores-mensuales.json', bytes: 2069 },
        { format: 'api', path: '/datasets/indicadores-mensuales/openapi.json', bytes: null },
      ],
    },
    {
      key: 'establecimientos-educativos',
      title: 'Establecimientos educativos',
      description: 'Escuelas, jardines e institutos.',
      themes: ['Educación, cultura y deportes'],
      periodicity: 'Eventual',
      source: 'IDECOR',
      temporal: null,
      modified_at: '2026-10-15T12:00:00Z',
      version: { number: 3, published_at: '2026-11-20T15:00:00Z', author: 'Carla Carga' },
      rows: 1,
      columns: [
        { name: 'nombre', type: 'string', description: 'Nombre del establecimiento.', units: '' },
      ],
      downloads: [
        { format: 'csv', path: '/datasets/establecimientos-educativos.csv', bytes: 1200 },
        { format: 'json', path: '/datasets/establecimientos-educativos.json', bytes: 3000 },
      ],
    },
  ],
}

function renderCatalog(route = '/p/noetinger/datos') {
  // Nobody is signed in.
  renderApp(<App />, { me: null, route })
}

it('presents the catalogue, its licence and who to ask, to anyone', async () => {
  mockApi('get', '/public/noetinger/datasets', CATALOG)
  renderCatalog()

  expect(
    await screen.findByRole('heading', { name: CATALOG.title, level: 1 }),
  ).toBeInTheDocument()
  expect(screen.getByRole('link', { name: CATALOG.license.name })).toHaveAttribute(
    'href',
    CATALOG.license.url,
  )
  expect(screen.getByRole('link', { name: CATALOG.publisher_email })).toHaveAttribute(
    'href',
    'mailto:transparencia@noetinger.gob.ar',
  )
  expect(screen.getByRole('link', { name: label('back', { name: 'Noetinger' }) })).toHaveAttribute(
    'href',
    '/p/noetinger',
  )
  expect(screen.getByRole('link', { name: 'data.json' })).toHaveAttribute(
    'href',
    '/api/public/noetinger/data.json',
  )
})

it('shows of each dataset when it changed, what it has and its files', async () => {
  mockApi('get', '/public/noetinger/datasets', CATALOG)
  renderCatalog()

  const history = await screen.findByRole('article', { name: 'Indicadores de gestión por mes' })
  expect(history).toHaveTextContent(label('modified', { date: '01/11/2026' }))
  expect(history).toHaveTextContent(
    'Versión 2, publicada el 02/11/2026 (actualización automática)',
  )
  expect(history).toHaveTextContent(label('periodicity', { value: 'mensualmente' }))
  expect(history).toHaveTextContent(label('temporal', { from: '01/12/2025', to: '31/10/2026' }))
  expect(history).not.toHaveTextContent('Fuente')
  expect(history).toHaveTextContent('Qué tiene: 11 filas y 2 columnas')
  expect(history).toHaveTextContent(
    'presupuesto_ejecutado (proporción de 0 a 1) Presupuesto ejecutado.',
  )
  const links = within(history)
    .getAllByRole('link')
    .map((link) => [link.textContent, link.getAttribute('href'), link.getAttribute('target')])
  const files = '/api/public/noetinger/datasets/indicadores-mensuales'
  expect(links).toEqual([
    ['Descargar CSV (440 B)', `${files}.csv`, null],
    ['Descargar JSON (2,1 kB)', `${files}.json`, null],
    ['Descripción de la API', `${files}/openapi.json`, '_blank'],
  ])

  const schools = screen.getByRole('article', { name: 'Establecimientos educativos' })
  expect(schools).toHaveTextContent(label('source', { name: 'IDECOR' }))
  expect(schools).toHaveTextContent('Versión 3, publicada el 20/11/2026 por Carla Carga')
  expect(schools).not.toHaveTextContent('Período')
  expect(schools).toHaveTextContent('Qué tiene: 1 fila y 1 columna')
  expect(within(schools).getAllByRole('link')).toHaveLength(2)
  // Read aloud, each link says which dataset it is of.
  expect(
    screen.getByRole('link', { name: label('downloadOf.csv', { title: 'Establecimientos educativos' }) }),
  ).toBeInTheDocument()
})

it('goes to the dataset a portal links to', async () => {
  const scrolled = vi.spyOn(window.HTMLElement.prototype, 'scrollIntoView')
  mockApi('get', '/public/noetinger/datasets', CATALOG)
  renderCatalog('/p/noetinger/datos#establecimientos-educativos')

  const schools = await screen.findByRole('article', { name: 'Establecimientos educativos' })

  expect(scrolled.mock.contexts).toEqual([schools])
})

it('stays at the top for a dataset that is no longer there', async () => {
  const scrolled = vi.spyOn(window.HTMLElement.prototype, 'scrollIntoView')
  scrolled.mockClear()
  mockApi('get', '/public/noetinger/datasets', CATALOG)
  renderCatalog('/p/noetinger/datos#otro')

  expect(await screen.findAllByRole('article')).toHaveLength(2)
  expect(scrolled).not.toHaveBeenCalled()
})

it('says so while the catalogue has no datasets', async () => {
  mockApi('get', '/public/noetinger/datasets', { ...CATALOG, datasets: [] })
  renderCatalog()

  expect(await screen.findByText(label('empty'))).toBeInTheDocument()
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
})

it('says the page does not exist for a municipality without a catalogue', async () => {
  mockApiError('get', '/public/comuna-demo/datasets', 404, 'not_found')
  renderCatalog('/p/comuna-demo/datos')

  expect(
    await screen.findByRole('heading', { name: t('public.notFoundTitle') }),
  ).toBeInTheDocument()
})

it('says why the catalogue cannot be shown when it fails', async () => {
  mockApiError('get', '/public/noetinger/datasets', 429, 'rate_limited')
  renderCatalog()

  expect(await screen.findByText(t('errors.rate_limited'))).toBeInTheDocument()
  expect(
    screen.queryByRole('heading', { name: t('public.notFoundTitle') }),
  ).not.toBeInTheDocument()
})

const LOG: PublicVersion[] = [
  {
    number: 3,
    published_at: '2026-11-20T15:00:00Z',
    author: 'Carla Carga',
    note: 'Se corrigió un domicilio.',
    changes: { data: true, fields: [], rows_before: 1, columns_added: [], columns_removed: [] },
    data_modified_at: '2026-10-15T12:00:00Z',
    rows: 1,
    withdrawn: false,
    downloads: [
      { format: 'csv', path: '/datasets/establecimientos-educativos/versions/3.csv', bytes: 9 },
      { format: 'json', path: '/datasets/establecimientos-educativos/versions/3.json', bytes: 9 },
    ],
  },
  {
    number: 2,
    published_at: '2026-11-10T15:00:00Z',
    author: null,
    note: '',
    changes: {
      data: false,
      fields: ['source'],
      rows_before: 1,
      columns_added: [],
      columns_removed: [],
    },
    data_modified_at: '2026-10-15T12:00:00Z',
    rows: 1,
    withdrawn: true,
    downloads: [],
  },
]

/** jsdom opens a <details> when its summary is clicked. */
async function openHistory() {
  const schools = await screen.findByRole('article', { name: 'Establecimientos educativos' })
  await userEvent.click(within(schools).getByText(label('history')))
  return within(schools)
}

it('tells who changed a dataset, when and what, to whoever opens its history', async () => {
  mockApi('get', '/public/noetinger/datasets', CATALOG)
  const asked = mockApi(
    'get',
    '/public/noetinger/datasets/establecimientos-educativos/versions',
    LOG,
  )
  renderCatalog()
  await screen.findAllByRole('article')
  expect(asked).toHaveLength(0)

  const schools = await openHistory()

  const entries = (await schools.findByText('Versión 2')).closest('ol') as HTMLElement
  expect([...entries.children].map((entry) => entry.textContent)).toEqual([
    'Versión 320/11/2026 12:00, por Carla CargaSe corrigió un domicilio.' +
      'Datos nuevos en 1 fila. Datos del 15/10/2026.CSVJSON',
    'Versión 210/11/2026 12:00, actualización automática' +
      'Se corrigió: la fuente. Datos del 15/10/2026.Los archivos de esta versión se quitaron.',
  ])
  expect(
    schools.getByRole('link', {
      name: 'Descargar la versión 3 de Establecimientos educativos en CSV',
    }),
  ).toHaveAttribute(
    'href',
    '/api/public/noetinger/datasets/establecimientos-educativos/versions/3.csv',
  )
})

it('says why the history cannot be shown', async () => {
  mockApi('get', '/public/noetinger/datasets', CATALOG)
  mockApiError(
    'get',
    '/public/noetinger/datasets/establecimientos-educativos/versions',
    429,
    'rate_limited',
  )
  renderCatalog()

  const schools = await openHistory()

  expect(await schools.findByText(t('errors.rate_limited'))).toBeInTheDocument()
})
