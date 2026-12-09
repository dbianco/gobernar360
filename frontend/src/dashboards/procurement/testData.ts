import type { Party } from '../../platform/parties/types'
import type {
  Award,
  Contract,
  Offer,
  Summary,
  Tender,
  TenderEvent,
  TenderRow,
} from './types'

export const BUILDER: Party = {
  access: 'visible',
  dashboard_key: 'economic',
  kind: 'actor',
  ref: 'p-1',
  name: 'Constructora Tres Ríos SRL',
  tax_id: '30700000016',
  is_organisation: true,
  path: '/d/economic/actors/p-1',
}
/** A company, for somebody who may not open the registry. */
export const CONCRETE: Party = {
  ...BUILDER,
  ref: 'p-2',
  name: 'Hormigones del Sudeste SA',
  tax_id: '30700000024',
  path: null,
}
/** A person, for somebody who may not know who. */
export const HIDDEN: Party = {
  access: 'restricted',
  dashboard_key: 'economic',
  kind: 'actor',
  ref: null,
  name: null,
  tax_id: null,
  is_organisation: null,
  path: null,
}

export function makeRow(overrides: Partial<TenderRow> = {}): TenderRow {
  return {
    id: 't-1',
    number: 7,
    year: 2026,
    reference: 'Licitación 3/2026',
    title: 'Pavimento',
    status: 'active',
    method: 'open',
    method_details: '',
    category: 'works',
    currency: 'ARS',
    value: '1000000.00',
    closes_on: '2026-11-10',
    closes_at: '10:00',
    receiving: false,
    awarded: null,
    suppliers: [],
    ...overrides,
  }
}

export function makeOffer(overrides: Partial<Offer> = {}): Offer {
  return {
    id: 'o-1',
    tenderer: BUILDER,
    received_on: '2026-11-09',
    amount: '900000.00',
    status: 'valid',
    notes: '',
    ...overrides,
  }
}

export function makeContract(overrides: Partial<Contract> = {}): Contract {
  return {
    id: 'c-1',
    reference: 'Contrato 8/2026',
    description: '',
    status: 'active',
    signed_on: '2026-11-15',
    starts_on: '2026-11-16',
    ends_on: '2027-03-31',
    ended_on: null,
    value: '900000.00',
    paid: '0.00',
    payments: [],
    milestones: [],
    ...overrides,
  }
}

export function makeAward(overrides: Partial<Award> = {}): Award {
  return {
    id: 'a-1',
    supplier: BUILDER,
    description: '',
    status: 'active',
    date: '2026-11-12',
    ended_on: null,
    value: '900000.00',
    contracts: [],
    ...overrides,
  }
}

export function makeTender(overrides: Partial<Tender> = {}): Tender {
  return {
    ...makeRow(),
    ocid: 'ocds-000000-noetinger-7',
    description: '',
    method_rationale: '',
    rationale: '',
    opens_on: '2026-11-01',
    budget_line: null,
    project: null,
    moves: ['complete', 'unsuccessful', 'cancelled', 'withdrawn'],
    status_since: '2026-11-01',
    internal_notes: '',
    offers: [],
    awards: [],
    ...overrides,
  }
}

export function makeEvent(overrides: Partial<TenderEvent> = {}): TenderEvent {
  return {
    id: 'e-1',
    happened_at: '2026-11-20T15:30:00Z',
    author: 'Ana Pérez',
    target: 'tender',
    action: 'created',
    label: '',
    party: null,
    status: 'planning',
    date: '2026-10-20',
    reason: '',
    changes: [],
    ...overrides,
  }
}

export function makeSummary(overrides: Partial<Summary> = {}): Summary {
  return {
    year: 2026,
    years: [2026, 2025],
    currency: 'ARS',
    currencies: ['ARS'],
    statuses: { active: 2, complete: 3 },
    closing: [
      {
        id: 't-2',
        number: 8,
        title: 'Luminarias',
        method: 'open',
        closes_on: '2026-11-25',
        closes_at: '10:00',
      },
      {
        id: 't-3',
        number: 9,
        title: 'Residuos',
        method: 'selective',
        closes_on: '2026-12-11',
        closes_at: null,
      },
    ],
    awarded: '1000000.00',
    awards: 3,
    contracted: '900000.00',
    paid: '300000.00',
    overdue_milestones: 1,
    by_method: [
      { key: 'open', awards: 1, awarded: '900000.00', share: 0.9 },
      { key: 'direct', awards: 2, awarded: '100000.00', share: 0.1 },
    ],
    by_category: [{ key: 'works', awards: 3, awarded: '1000000.00', share: 1 }],
    by_supplier: [
      { supplier: BUILDER, awards: 2, awarded: '950000.00', share: 0.95 },
      { supplier: HIDDEN, awards: 1, awarded: '50000.00', share: 0.05 },
    ],
    ...overrides,
  }
}
