import type {
  Budget,
  Category,
  Classification,
  Figures,
  Group,
  Line,
  LineDetail,
  Summary,
} from './types'

export const BUDGET: Budget = {
  id: 'b-26',
  year: 2026,
  currency: 'ARS',
  ordinance: 'Ordenanza 45/2025',
}
export const LAST_YEAR: Budget = { id: 'b-25', year: 2025, currency: 'ARS', ordinance: '' }
export const NEXT_YEAR: Budget = { id: 'b-27', year: 2027, currency: 'ARS', ordinance: '' }

export const AREAS: Classification = {
  id: 'c-area',
  name: 'Área',
  concept: 'administrative',
  level: 1,
  applies_to: 'expense',
}
export const FUNCTIONS: Classification = {
  id: 'c-function',
  name: 'Función',
  concept: 'functional',
  level: 2,
  applies_to: 'expense',
}
export const SOURCES: Classification = {
  id: 'c-source',
  name: 'Fuente',
  concept: 'funding',
  level: 1,
  applies_to: 'both',
}
export const REVENUES: Classification = {
  id: 'c-revenue',
  name: 'Rubro',
  concept: 'revenue',
  level: 1,
  applies_to: 'resource',
}

export const WORKS: Category = {
  id: 'a-1',
  classification_id: AREAS.id,
  code: '01',
  name: 'Obras',
  description: 'Calles y plazas.',
  cofog: null,
}
export const HEALTH: Category = { ...WORKS, id: 'a-2', code: '', name: 'Salud', description: '' }
export const URBAN: Category = {
  id: 'f-1',
  classification_id: FUNCTIONS.id,
  code: '3.9',
  name: 'Servicios urbanos',
  description: '',
  cofog: '06',
}
export const DEBT: Category = { ...URBAN, id: 'f-2', code: '5.1', name: 'Deuda', cofog: null }
export const OWN: Category = {
  id: 's-1',
  classification_id: SOURCES.id,
  code: '1',
  name: 'Propios',
  description: '',
  cofog: null,
}
export const TAXES: Category = { ...OWN, id: 'r-1', classification_id: REVENUES.id, name: 'Tasas' }

export const FIGURES: Figures = {
  approved: '1000.00',
  modifications: '200.00',
  current: '1200.00',
  executed: '600.00',
  paid: '300.00',
  available: '600.00',
  executed_ratio: 0.5,
  paid_ratio: 0.25,
}
export const RESOURCE_FIGURES: Figures = {
  ...FIGURES,
  modifications: '0.00',
  current: '1000.00',
  executed: '400.00',
  paid: null,
  available: '600.00',
  executed_ratio: 0.4,
  paid_ratio: null,
}

const entry = ({ id, classification_id, code, name }: Category) => ({
  id,
  classification_id,
  code,
  name,
})

export function makeLine(overrides: Partial<Line> = {}): Line {
  return {
    id: 'l-1',
    budget_id: BUDGET.id,
    year: BUDGET.year,
    currency: 'ARS',
    kind: 'expense',
    code: '1.01',
    name: 'Pavimento',
    categories: [entry(WORKS), entry(URBAN)],
    figures: FIGURES,
    ...overrides,
  }
}

const MONTHS = Array.from({ length: 12 }, (_, index) => ({
  month: index + 1,
  committed: null,
  paid: null,
  estimated: null,
  collected: null,
}))

export function makeDetail(overrides: Partial<LineDetail> = {}): LineDetail {
  return {
    ...makeLine(),
    modifications: [
      { id: 'm-1', date: '2026-04-15', amount: '200.00', reference: 'Decreto 31' },
      { id: 'm-2', date: '2026-05-02', amount: '-20.50', reference: '' },
    ],
    months: MONTHS.map((month) =>
      month.month === 1 ? { ...month, committed: '600.25', paid: '300.00' } : month,
    ),
    ...overrides,
  }
}

export function makeGroup(overrides: Partial<Group> = {}): Group {
  return { id: WORKS.id, code: '01', name: 'Obras', lines: 2, figures: FIGURES, ...overrides }
}

export function makeSummary(overrides: Partial<Summary> = {}): Summary {
  return {
    budget: BUDGET,
    month: 9,
    last_loaded_month: 9,
    expenses: FIGURES,
    resources: RESOURCE_FIGURES,
    exceeded_lines: 1,
    months: MONTHS.map(({ month }) => ({
      month,
      committed: month === 1 ? '600.00' : '0.00',
      paid: month === 1 ? '300.00' : '0.00',
      estimated: '80.00',
      collected: month === 1 ? '400.00' : '0.00',
    })),
    by_area: [
      makeGroup(),
      makeGroup({
        id: null,
        code: '',
        name: '',
        lines: 1,
        figures: { ...FIGURES, executed: '1300.00', executed_ratio: 1.0833, available: '-100.00' },
      }),
    ],
    ...overrides,
  }
}
