import type { OpenData } from './OpenDataSection'

/** The open-data catalogue of Noetinger: presented, with the schools published. */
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
    datasets: [
      {
        key: 'indicadores-mensuales',
        title: 'Indicadores de gestión por mes',
        description: 'Valor de cada indicador publicado.',
        dashboard: null,
        periodicity: 'Mensualmente',
        columns: [],
        rows: 0,
        withheld: 0,
        modified_at: null,
        published: false,
      },
      {
        key: 'establecimientos-educativos',
        title: 'Establecimientos educativos',
        description: 'Escuelas, jardines e institutos.',
        dashboard: null,
        periodicity: 'Eventual',
        columns: [
          { name: 'nombre', description: 'Nombre del establecimiento.' },
          { name: 'domicilio', description: 'Domicilio.' },
        ],
        rows: 11,
        withheld: 1,
        modified_at: '2026-11-02T12:00:00Z',
        published: true,
      },
      {
        key: 'presupuesto-por-area',
        title: 'Presupuesto por área',
        description: 'Gasto de cada área.',
        dashboard: 'Presupuesto',
        periodicity: 'Trimestralmente',
        columns: [{ name: 'area', description: 'Área.' }],
        rows: 1,
        withheld: 0,
        modified_at: null,
        published: false,
      },
    ],
    ...changes,
  }
}
