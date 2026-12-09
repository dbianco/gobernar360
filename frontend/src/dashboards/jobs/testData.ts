import type { Party } from '../../platform/parties/types'
import type { Applicant, ApplicantRow, Application, Offer, Summary } from './types'

export const BAKERY: Party = {
  access: 'visible',
  dashboard_key: 'economic',
  kind: 'actor',
  ref: 'ac-1',
  name: 'Panadería La Espiga',
  tax_id: '30711111118',
  is_organisation: true,
  path: null,
}
export const FACTORY: Party = { ...BAKERY, ref: 'ac-2', name: 'Metalúrgica Noetinger SRL' }
/** Somebody this member may not know. */
export const HIDDEN: Party = {
  ...BAKERY,
  access: 'restricted',
  ref: null,
  name: null,
  tax_id: null,
  is_organisation: null,
}

export const NOBODY = { total: 0, called: 0, hired: 0, discarded: 0 }

export const makeOffer = (overrides: Partial<Offer> = {}): Offer => ({
  id: 'of-1',
  employer: BAKERY,
  title: 'Ayudante de panadería',
  description: '',
  requirements: 'Madrugar.',
  openings: 2,
  opened_on: '2026-11-10',
  closes_on: '2026-12-20',
  state: 'open',
  ended_on: null,
  applications: { total: 3, called: 1, hired: 1, discarded: 0 },
  ...overrides,
})

export const JUANA: Applicant = {
  id: 'ap-1',
  person: {
    id: 'pe-1',
    first_name: 'Juana',
    last_name: 'Pérez',
    full_name: 'Pérez, Juana',
    dni: '30222111',
    cuil: null,
    birth_date: '1990-03-02',
    phone: '3537 400100',
    email: '',
    address: '',
    neighborhood: 'Norte',
  },
  profile: 'Panadera.',
}
export const HUGO: Applicant = {
  id: 'ap-2',
  person: { ...JUANA.person, id: 'pe-2', full_name: 'Arias, Hugo', dni: null, phone: '' },
  profile: '',
}
export const ROWS: ApplicantRow[] = [
  { ...HUGO, applications: NOBODY },
  { ...JUANA, applications: { total: 2, called: 0, hired: 1, discarded: 1 } },
]

export const makeApplication = (overrides: Partial<Application> = {}): Application => ({
  id: 'pl-1',
  offer: { id: 'of-1', title: 'Ayudante de panadería' },
  applicant: JUANA,
  applied_on: '2026-11-12',
  state: 'applied',
  state_on: '2026-11-12',
  ...overrides,
})

export const SUMMARY: Summary = {
  year: 2026,
  open_offers: 2,
  openings: 3,
  expired: 1,
  offers: 9,
  applications: 31,
  applicants: 12,
  hired: 8,
  monthly: Array.from({ length: 12 }, (_, index) => ({
    month: index + 1,
    offers: index === 0 ? 9 : 0,
    applications: index === 0 ? 31 : 0,
    hired: index === 1 ? 8 : 0,
  })),
  employers: [
    { employer: BAKERY, offers: 2, openings: 3, hired: 1 },
    { employer: HIDDEN, offers: 1, openings: 1, hired: 0 },
  ],
}
