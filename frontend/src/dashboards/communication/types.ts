export interface Page<T> {
  items: T[]
  total: number
}

export const NETWORKS = ['instagram', 'facebook', 'x', 'tiktok', 'youtube', 'other'] as const
export type Network = (typeof NETWORKS)[number]
export const ACCOUNT_KINDS = ['municipality', 'mayor'] as const
export type AccountKind = (typeof ACCOUNT_KINDS)[number]
export const FORMATS = ['text', 'photo', 'video', 'reel', 'story', 'other'] as const
export type PostFormat = (typeof FORMATS)[number]
export const FIGURES = [
  'reach',
  'impressions',
  'likes',
  'comments',
  'shares',
  'saves',
  'link_clicks',
] as const
export type Figure = (typeof FIGURES)[number]

export interface Account {
  id: string
  network: Network
  kind: AccountKind
  label: string
  active: boolean
  /** How many posts use it: one in use cannot be removed. */
  uses: number
}

export interface AccountBody {
  network: Network
  kind: AccountKind
  label: string
  active: boolean
}

export type Post = {
  id: string
  account_id: string
  account_label: string
  /** YYYY-MM-DD, like every date here. */
  published_on: string
  url: string
  format: PostFormat
  summary: string
  metrics_as_of: string | null
  /** Likes, comments, shares and saves; null when none was copied. */
  interactions: number | null
  achievement_ids: string[]
} & Record<Figure, number | null>

export type ShownState = 'told' | 'untold' | 'dismissed'
export type SourceKind = 'project_finished' | 'target_met' | 'manual'

export interface PostRef {
  id: string
  url: string
  account_label: string
  published_on: string
}

export interface Achievement {
  /** null while it is only a candidate: nobody has acted on it. */
  id: string | null
  source_kind: SourceKind
  ref: string
  title: string
  occurred_on: string
  dashboard_key: string | null
  state: ShownState
  dismissed_reason: string | null
  posts: PostRef[]
}

export interface AccountPulse {
  account_id: string
  label: string
  kind: AccountKind
  network: Network
  last_post_on: string | null
  days_since: number | null
}

export interface Summary {
  year: number
  /** The Monday each week starts on; only weeks with posts. */
  weekly: { week_start: string; account_id: string; posts: number }[]
  /** Posts of each calendar month, January first. */
  monthly: number[]
  accounts: AccountPulse[]
}
