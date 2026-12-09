import type { ImportDraft, ImportKind, ImportRecord, ImportRow } from './types'

export const LINES: ImportKind = {
  kind: 'lines',
  name: 'Partidas',
  description: 'Una fila por partida.',
  fields: [{ key: 'code', label: 'Código', required: true }],
  templates: [{ id: 't-1', name: 'De contaduría' }],
}
export const EXECUTION: ImportKind = {
  ...LINES,
  kind: 'execution',
  name: 'Ejecución',
  templates: [],
}

export function makeRecord(overrides: Partial<ImportRecord> = {}): ImportRecord {
  return {
    id: 'i-1',
    kind: 'lines',
    kind_name: 'Partidas',
    file_name: 'partidas.csv',
    status: 'applied',
    created_at: '2026-11-20T13:00:00Z',
    applied_at: '2026-11-20T13:05:00Z',
    undone_at: null,
    author: 'Carla Carga',
    preview: {
      counts: { created: 5, updated: 2, skipped: 1, rejected: 0 },
      totals: [],
      notes: [],
      conflicts: 0,
    },
    job: null,
    ...overrides,
  }
}

export function makeDraft(overrides: Partial<ImportDraft> = {}): ImportDraft {
  return {
    ...makeRecord({ status: 'draft', applied_at: null }),
    preview: {
      counts: { created: 5, updated: 2, skipped: 1, rejected: 3 },
      totals: [{ label: 'Gastos aprobados', amount: '1234.50', currency: 'ARS' }],
      notes: ['Se crea el presupuesto 2026.'],
      conflicts: 0,
    },
    sheets: ['Hoja 1', 'Anexo'],
    columns: [
      { index: 0, header: 'Cta.', sample: ['1.01', '1.02'] },
      { index: 1, header: 'Detalle', sample: ['Pavimento', ''] },
      { index: 2, header: 'Columna C', sample: [] },
    ],
    fields: [
      { key: 'code', label: 'Código', required: true },
      { key: 'name', label: 'Nombre', required: false },
    ],
    options: [
      { key: 'year', label: 'Año', kind: 'integer', hint: 'Si no hay, se crea.', choices: [] },
      {
        key: 'kind',
        label: 'Las filas son',
        kind: 'choice',
        hint: '',
        choices: [
          { value: 'expense', label: 'Gastos' },
          { value: 'resource', label: 'Recursos' },
        ],
      },
      { key: 'create', label: 'Agregar las que falten', kind: 'switch', hint: '', choices: [] },
    ],
    settings: {
      sheet: 0,
      header_row: 3,
      columns: { code: 0 },
      options: { year: 2026, kind: 'expense', create: true },
    },
    missing: [],
    better_kind: null,
    ...overrides,
  }
}

export const REJECTED: ImportRow = {
  line: 7,
  action: 'rejected',
  label: '1.02 · Luces',
  problems: [
    { field: 'Aprobado', message: '«x» no es un importe.' },
    { field: null, message: 'Falta el dato.' },
  ],
  conflicts: [],
  decision: null,
}
export const CREATED: ImportRow = {
  line: 8,
  action: 'created',
  label: '1.03',
  problems: [],
  conflicts: [],
  decision: null,
}
