import type { Incident, Summary } from './types'

export const SPEED = { id: 'in-1', name: 'Exceso de velocidad' }
export const HELMET = { id: 'in-2', name: 'Falta de casco' }

export const makeIncident = (overrides: Partial<Incident> = {}): Incident => ({
  id: 'tr-1',
  date: '2026-11-14',
  time: '21:05',
  kind: 'collision',
  severity: 'injured',
  injured: 2,
  killed: 0,
  vehicles: ['car', 'motorcycle'],
  address: 'San Martín y Belgrano',
  zones: [{ id: 'z-1', name: 'Centro' }],
  circumstances: 'La moto circulaba por la derecha.',
  ...overrides,
})

/** The same as a viewer receives it. */
export const RESERVED: Partial<Incident> = { address: null, zones: null, circumstances: null }

export const SUMMARY: Summary = {
  year: 2026,
  compared_to: '2026-11-20',
  totals: { incidents: 21, injured: 14, killed: 1 },
  before: { incidents: 30, injured: 1, killed: 0 },
  by_kind: [
    { kind: 'collision', incidents: 15, injured: 9, killed: 1 },
    { kind: 'run_over', incidents: 6, injured: 5, killed: 0 },
    { kind: 'fall', incidents: 0, injured: 0, killed: 0 },
    { kind: 'other', incidents: 0, injured: 0, killed: 0 },
  ],
  by_vehicle: [
    { vehicle: 'car', incidents: 17 },
    { vehicle: 'motorcycle', incidents: 9 },
  ],
  by_band: [
    { band: 'dawn', incidents: 2 },
    { band: 'morning', incidents: 8 },
    { band: 'afternoon', incidents: 7 },
    { band: 'night', incidents: 3 },
    { band: 'unknown', incidents: 1 },
  ],
  monthly: Array.from({ length: 12 }, (_, index) => ({
    month: index + 1,
    incidents: index < 10 ? 2 : 0,
    incidents_before: 3,
    fines: index < 10 ? 120 + index : null,
  })),
  fines: 1245,
  by_infraction: [
    { infraction: HELMET.name, fines: 800 },
    { infraction: SPEED.name, fines: 445 },
  ],
}
