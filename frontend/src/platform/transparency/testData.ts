import type { Official, Ordinance, Overview, Scale, Staff } from './types'

const state = (key: string, title: string): Overview['datasets'][number] => ({
  key,
  title,
  published: false,
  rows: 3,
  version: null,
  pending: [],
})

/** The catalogue is presented and nothing is shown yet. */
export function makeOverview(changes: Partial<Overview> = {}): Overview {
  return {
    page_enabled: true,
    slug: 'noetinger',
    ready: true,
    datasets: [
      state('nomina-de-funcionarios', 'Nómina de funcionarios'),
      state('escala-salarial', 'Escala salarial'),
      state('ordenanza-presupuestaria', 'Ordenanza presupuestaria'),
      state('ordenanza-tarifaria', 'Ordenanza tarifaria'),
    ],
    ...changes,
  }
}

/** Two posts, in force since September of 2026; the one before has half the salaries. */
export const SCALES: Scale[] = [
  {
    month: '2026-09',
    label: 'sept-26',
    in_force: true,
    items: [
      { post: 'Intendente', category: 'A', basic_salary: 3000000 },
      { post: 'Secretario', category: 'B', basic_salary: 2520977.5 },
    ],
    revision: 'r2',
  },
  {
    month: '2025-07',
    label: 'jul-25',
    in_force: false,
    items: [{ post: 'Intendente', category: 'A', basic_salary: 1500000 }],
    revision: 'r1',
  },
]

export const MAYOR: Official = {
  last_name: 'Quiroga',
  first_name: 'Mirta',
  level: '1',
  post: 'Intendente',
  category: 'A',
  duties: 'Gobierno.',
  reports_to: '',
  start_date: '2023-12-10',
  end_date: null,
}

/** The mayor and a director whose post is not in the scale. The names do not go out. */
export function makeStaff(changes: Partial<Staff> = {}): Staff {
  return {
    rows: [
      { ...MAYOR, basic_salary: 3000000, in_office: true },
      {
        ...MAYOR,
        last_name: 'Villalba',
        first_name: 'Noelia',
        post: 'Director',
        category: '',
        basic_salary: null,
        in_office: true,
      },
    ],
    revision: 's1',
    publishes_names: false,
    can_decide: true,
    decisions: [],
    ...changes,
  }
}

export const ORDINANCES: Ordinance[] = [
  {
    kind: 'budget',
    year: 2025,
    number: '1175/2024',
    approved_on: '2024-12-12',
    link: '',
    bytes: 1100,
  },
  {
    kind: 'tariff',
    year: 2025,
    number: '',
    approved_on: null,
    link: 'https://www.noetinger.gob.ar/tarifaria-2025.pdf',
    bytes: null,
  },
]
