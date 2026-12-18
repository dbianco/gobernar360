import type { Account, Summary } from './types'

export const MUNICIPALITY: Account = {
  id: 'ac-1',
  network: 'instagram',
  kind: 'municipality',
  label: 'Municipalidad en Instagram',
  active: true,
  uses: 3,
}
export const MAYOR: Account = {
  id: 'ac-2',
  network: 'facebook',
  kind: 'mayor',
  label: 'Intendente en Facebook',
  active: true,
  uses: 0,
}

export const SUMMARY: Summary = {
  year: 2026,
  weekly: [
    { week_start: '2026-11-02', account_id: 'ac-1', posts: 4 },
    { week_start: '2026-11-16', account_id: 'ac-1', posts: 2 },
    { week_start: '2026-11-09', account_id: 'ac-2', posts: 1 },
  ],
  accounts: [
    {
      account_id: 'ac-1',
      label: MUNICIPALITY.label,
      kind: 'municipality',
      network: 'instagram',
      last_post_on: '2026-11-20',
      days_since: 3,
    },
    {
      account_id: 'ac-2',
      label: MAYOR.label,
      kind: 'mayor',
      network: 'facebook',
      last_post_on: '2026-11-10',
      days_since: 13,
    },
  ],
}
