import type {
  Indicator,
  Milestone,
  ObjectiveDetail,
  Plan,
  Project,
  Summary,
  Term,
} from './types'

export const TERM: Term = { id: 't-1', name: 'Gestión 2023-2027', start_year: 2023, end_year: 2027 }
export const OLD_TERM: Term = {
  id: 't-0',
  name: 'Gestión 2019-2023',
  start_year: 2019,
  end_year: 2023,
}
export const AXES = [
  { id: 'a-1', term_id: 't-1', name: 'Ciudad inclusiva' },
  { id: 'a-2', term_id: 't-1', name: 'Ciudad segura' },
]
export const OBJECTIVES = [
  { id: 'o-1', axis_id: 'a-1', name: 'Reducir el déficit habitacional', description: '' },
  { id: 'o-2', axis_id: 'a-2', name: 'Más iluminación', description: '' },
]
export const DEPARTMENTS = [
  { id: 'd-1', name: 'Obras Públicas' },
  { id: 'd-2', name: 'Salud' },
]
export const PROGRAMS = [{ id: 'p-1', name: 'Plan de bacheo' }]
export const OWNERS = [{ id: 'w-1', full_name: 'María Pérez' }]

export function makeMilestone(overrides: Partial<Milestone> = {}): Milestone {
  return {
    id: 'ms-1',
    name: 'Licitación',
    due_date: '2025-06-01',
    completed_on: null,
    in_alert: false,
    ...overrides,
  }
}

export function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: 'pr-1',
    term_id: TERM.id,
    name: 'Pavimentación',
    description: '',
    axis: AXES[0],
    objective: null,
    department: DEPARTMENTS[0],
    owner: null,
    program: null,
    priority: 'A',
    year: 2024,
    start_date: null,
    end_date: null,
    planned_budget: '0.00',
    budget_line: null,
  executed_budget: '0.00',
    status: 'in_progress',
    effective_status: 'in_progress',
    progress: 0,
    manual_progress: null,
    sdgs: [],
    milestones: [],
    zones: [],
    ...overrides,
  }
}

export function makeSummary(overrides: Partial<Summary> = {}): Summary {
  return {
    status_counts: { not_started: 2, in_progress: 5, delayed: 3, finished: 4 },
    active_count: 10,
    finished_count: 4,
    average_progress: 48,
    budget: {
      total: '1000000.00',
      planned: '400000.00',
      executed: '100000.00',
      planned_ratio: 0.4,
      executed_ratio: 0.25,
    },
    milestones: { total: 20, completed: 12, in_alert: 2 },
    by_department: [{ id: 'd-1', name: 'Obras Públicas', count: 9 }],
    by_owner: [],
    by_program: [],
    by_sdg: [{ sdg: 11, count: 6 }],
    ...overrides,
  }
}

export function makeIndicator(overrides: Partial<Indicator> = {}): Indicator {
  return {
    id: 'i-1',
    name: 'Cuadras pavimentadas',
    unit: 'cuadras',
    baseline: 120,
    target: 200,
    current_value: 150,
    progress: 75,
    objective: OBJECTIVES[0],
    axis: AXES[0],
    ...overrides,
  }
}

export const PLAN: Plan = {
  term: TERM,
  progress: 52,
  unmeasured: 1,
  axes: [
    {
      ...AXES[0],
      progress: 52,
      objectives: [
        {
          ...OBJECTIVES[0],
          description: '120 casas.',
          progress: 52,
          projects: 3,
          finished: 1,
          delayed: 1,
          indicators: 2,
        },
        {
          id: 'o-3',
          name: 'Zanjas',
          description: '',
          progress: null,
          projects: 0,
          finished: 0,
          delayed: 0,
          indicators: 0,
        },
      ],
    },
    { ...AXES[1], progress: null, objectives: [] },
  ],
}

export const OBJECTIVE: ObjectiveDetail = {
  id: 'o-1',
  name: 'Reducir el déficit habitacional',
  description: '120 casas.',
  axis: AXES[0],
  term_id: TERM.id,
  progress: 52,
  projects: [
    { id: 'pr-1', name: 'Lotes', effective_status: 'delayed', progress: 50, by_hand: false },
    { id: 'pr-2', name: 'Mejoras', effective_status: 'in_progress', progress: 30, by_hand: true },
  ],
  indicators: [
    {
      id: 'i-1',
      name: 'Familias',
      unit: 'familias',
      baseline: 0,
      current_value: 40,
      target: 120,
      progress: 33,
    },
    {
      id: 'i-2',
      name: 'Escrituras',
      unit: '',
      baseline: null,
      current_value: null,
      target: 10,
      progress: null,
    },
  ],
  measures: [
    {
      id: 'me-1',
      access: 'visible',
      indicator_key: 'procedures.online_ratio',
      dashboard_key: 'procedures',
      unit: 'ratio',
      higher_is_better: true,
      value: 0.24,
      target: 0.3,
      progress: 80,
    },
    {
      id: 'me-2',
      access: 'restricted',
      indicator_key: null,
      dashboard_key: null,
      unit: null,
      higher_is_better: null,
      value: null,
      target: null,
      progress: null,
    },
  ],
}
