import type { DatasetDetail, DatasetItem, DatasetVersion, OpenData } from './types'

const HISTORY: DatasetItem = {
  key: 'indicadores-mensuales',
  title: 'Indicadores de gestión por mes',
  description: 'Valor de cada indicador publicado.',
  source: '',
  dashboard: null,
  origin: 'platform',
  own: false,
  periodicity: 'Mensualmente',
  columns: [],
  rows: 0,
  withheld: 0,
  modified_at: null,
  published: false,
  version: null,
  kept_in: '',
}

const SCHOOLS: DatasetItem = {
  ...HISTORY,
  key: 'establecimientos-educativos',
  title: 'Establecimientos educativos',
  description: 'Escuelas, jardines e institutos.',
  source: 'IDECOR',
  periodicity: 'Eventual',
  columns: ['nombre', 'domicilio'],
  rows: 11,
  withheld: 1,
  modified_at: '2026-11-02T15:00:00Z',
  published: true,
  version: { number: 3, published_at: '2026-11-03T15:00:00Z', author: null },
}

const PURCHASES: DatasetItem = {
  ...HISTORY,
  key: 'compras-por-area',
  title: 'Compras por área',
  description: 'Lo que compró cada área.',
  source: 'Hacienda',
  origin: 'file',
  own: true,
  periodicity: 'Trimestralmente',
  columns: ['area', 'compras'],
  rows: 1,
  modified_at: '2026-10-31T15:00:00Z',
  version: { number: 1, published_at: '2026-11-01T15:00:00Z', author: 'Carla Carga' },
}

/** The open data of Noetinger: presented, with the schools shown. */
export function makeOpenData(changes: Partial<OpenData> = {}): OpenData {
  return {
    page_enabled: true,
    slug: 'noetinger',
    ready: true,
    catalog: {
      title: 'Datos abiertos de Noetinger',
      description: 'Lo que publica el municipio.',
      publisher_name: 'Municipalidad de Noetinger',
      publisher_email: 'transparencia@noetinger.gob.ar',
      license: 'CC-BY-4.0',
    },
    licenses: [
      {
        key: 'CC-BY-4.0',
        name: 'Creative Commons Attribution 4.0',
        url: 'https://creativecommons.org/licenses/by/4.0/',
      },
      {
        key: 'ODC-PDDL-1.0',
        name: 'Open Data Commons Public Domain Dedication and Licence 1.0',
        url: 'https://opendatacommons.org/licenses/pddl/1-0/',
      },
    ],
    themes: [
      { key: 'ECON', name: 'Economía y finanzas' },
      { key: 'EDUC', name: 'Educación, cultura y deportes' },
    ],
    periodicities: [
      { key: 'R/P3M', name: 'Trimestralmente' },
      { key: 'eventual', name: 'Eventual' },
    ],
    datasets: [HISTORY, SCHOOLS, PURCHASES],
    ...changes,
  }
}

const changed = (values: Partial<DatasetVersion['changes']>) => ({
  data: false,
  fields: [],
  rows_before: 1,
  columns_added: [],
  columns_removed: [],
  ...values,
})

/** Purchases by area, the municipality's own, shown and at its third version. */
export function makeDataset(changes: Partial<DatasetDetail> = {}): DatasetDetail {
  return {
    ...PURCHASES,
    published: true,
    version: { number: 3, published_at: '2026-11-20T15:00:00Z', author: 'Carla Carga' },
    themes: ['ECON'],
    keywords: ['compras'],
    periodicity_key: 'R/P3M',
    external: true,
    replaced: false,
    periodicity_fixed: false,
    column_details: [
      { name: 'area', type: 'string', description: 'Área.', units: '', count: false },
      { name: 'compras', type: 'integer', description: 'Compras.', units: 'Cantidad', count: true },
    ],
    versions: [
      {
        number: 3,
        published_at: '2026-11-20T15:00:00Z',
        author: 'Carla Carga',
        note: 'Nombre más claro.',
        changes: changed({ fields: ['title', 'updated'] }),
        data_modified_at: '2026-10-31T15:00:00Z',
        rows: 1,
        available: true,
        withdrawn: false,
      },
      {
        number: 2,
        published_at: '2026-11-10T15:00:00Z',
        author: null,
        note: '',
        changes: changed({
          data: true,
          rows_before: 4,
          columns_added: ['compras'],
          columns_removed: ['monto'],
        }),
        data_modified_at: '2026-10-31T15:00:00Z',
        rows: 1,
        available: true,
        withdrawn: false,
      },
      {
        number: 1,
        published_at: '2026-11-01T15:00:00Z',
        author: 'Ana Gómez',
        note: '',
        changes: changed({ data: true, rows_before: null }),
        data_modified_at: '2026-10-01T15:00:00Z',
        rows: 4,
        available: false,
        withdrawn: true,
      },
    ],
    signed_as: 'Ana Gómez',
    page_enabled: true,
    slug: 'noetinger',
    ...changes,
  }
}
