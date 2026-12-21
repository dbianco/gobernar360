import type { Account, Achievement, Post, Summary } from './types'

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
  monthly: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 7, 0],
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

export const makePost = (overrides: Partial<Post> = {}): Post => ({
  id: 'po-1',
  account_id: 'ac-1',
  account_label: MUNICIPALITY.label,
  published_on: '2026-11-20',
  url: 'https://instagram.com/p/uno',
  format: 'photo',
  summary: 'Se inauguró la plaza',
  reach: 1500,
  impressions: null,
  likes: 100,
  comments: 8,
  shares: 2,
  saves: 0,
  link_clicks: null,
  metrics_as_of: '2026-11-22',
  interactions: 110,
  achievement_ids: [],
  ...overrides,
})

export const makeAchievement = (overrides: Partial<Achievement> = {}): Achievement => ({
  id: 'an-1',
  source_kind: 'project_finished',
  ref: 'pr-1',
  title: 'Plaza terminada',
  occurred_on: '2026-11-10',
  dashboard_key: 'projects',
  state: 'untold',
  dismissed_reason: null,
  posts: [],
  ...overrides,
})
