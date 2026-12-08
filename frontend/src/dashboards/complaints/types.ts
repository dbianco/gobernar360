
export const STATES = [
  'received',
  'assigned',
  'in_progress',
  'waiting',
  'resolved',
  'closed',
  'rejected',
  'reopened',
] as const
export type State = (typeof STATES)[number]
/** States someone still has to act on. */
export const OPEN_STATES: State[] = ['received', 'assigned', 'in_progress', 'waiting', 'reopened']
/** Moves the resident is told about. */
export const TOLD_TO_RESIDENT: State[] = ['resolved', 'rejected']
/** Moves that must say why. */
export const NOTE_REQUIRED: State[] = ['rejected', 'reopened']

/** Registered by an employee, or sent by a resident from the public page. */
export const ORIGINS = ['staff', 'web'] as const
export type Origin = (typeof ORIGINS)[number]

export const CLOCK_STATUSES = ['on_time', 'at_risk', 'overdue'] as const
export type ClockStatus = (typeof CLOCK_STATUSES)[number]

/** ISO weekdays, Monday = 1. */
export const WEEKDAYS = [1, 2, 3, 4, 5, 6, 7] as const

export interface Named {
  id: string
  name: string
}

export interface ComplaintType extends Named {
  area: Named
  /** Target resolution time in business days. */
  target_days: number
  is_active: boolean
  /** Residents can choose it in the public form, while it is in use. */
  is_public: boolean
}

export interface Holiday {
  id: string
  /** YYYY-MM-DD */
  date: string
  name: string
}

export interface Calendar {
  weekdays: number[]
  holidays: Holiday[]
}

/** The service clock of one complaint, in business days. */
export interface Clock {
  target_days: number
  used_days: number
  /** Negative once the target has been exceeded. */
  left_days: number
  /** YYYY-MM-DD. While waiting, where it falls if work resumes today. */
  deadline: string
  /** Null for a rejected complaint. */
  status: ClockStatus | null
  paused: boolean
  resolved_on: string | null
}

export interface Complaint {
  id: string
  number: number
  /** ISO date-time. */
  received_at: string
  type: Named
  area: Named
  /** Null while nobody has said it of one that came from the web. */
  zone: Named | null
  address: string
  state: State
  origin: Origin
  person: { id: string; full_name: string } | null
  clock: Clock
}

export type EventKind = 'created' | 'transition' | 'reassigned' | 'retyped' | 'comment'

export interface TimelineEvent {
  id: string
  kind: EventKind
  from_state: State | null
  to_state: State | null
  from_area: Named | null
  to_area: Named | null
  from_type: Named | null
  to_type: Named | null
  note: string
  /** What the resident reads with their code. */
  message: string
  at: string
  user: { id: string; full_name: string } | null
}

/** That the resident was told something, and how that went; never what it said. */
export interface ResidentNotice {
  id: string
  kind: string
  channel: 'cidi' | 'email'
  state: 'queued' | 'handed_over' | 'failed' | 'no_channel'
  /** ISO date-times. */
  created_at: string
  handed_over_at: string | null
}

export interface ComplaintDetail extends Omit<Complaint, 'person'> {
  description: string
  /** Who made the complaint and how to reach them; the registry holds the rest. */
  person: { id: string; full_name: string; dni: string | null; phone: string } | null
  /** What whoever sent it from the web wanted to say of themselves; nobody checked it. */
  contact: { name: string; name_verified: boolean; email: string; phone: string } | null
  /** Ids of its photos. */
  photos: string[]
  /** States this complaint may move to next. */
  moves: State[]
  timeline: TimelineEvent[]
  /** What the resident was told. Null for viewers. */
  notices: ResidentNotice[] | null
}

/** The residents' form of the public page. */
export interface Intake {
  is_open: boolean
  notice: string
  /** Days the contact they leave is kept after the complaint ends. */
  contact_days: number
  /** Null while the municipality has no public page. */
  path: string | null
}

export interface Queue {
  area: Named
  open: number
  at_risk: number
  overdue: number
  paused: number
}

export interface Page<T> {
  items: T[]
  total: number
}

export interface Resolution {
  received: number
  resolved: number
  on_time: number
  on_time_ratio: number | null
  median_days: number | null
  p90_days: number | null
}

export interface GroupResolution extends Resolution {
  id: string
  name: string
}

export interface Summary {
  period: { from: string; to: string }
  repeat_days: number
  backlog: {
    open: number
    overdue: number
    at_risk: number
    paused: number
    by_state: { state: State; count: number }[]
    by_status: { status: ClockStatus; count: number }[]
    ageing: { min_days: number; max_days: number | null; count: number }[]
  }
  totals: Resolution
  monthly: { month: string; received: number; resolved: number }[]
  by_type: GroupResolution[]
  by_area: GroupResolution[]
  repeated: {
    type: string
    address: string
    zone: string
    count: number
    first_received: string
    last_received: string
    numbers: number[]
  }[]
  top_zones: { name: string; count: number }[]
  top_types: { name: string; count: number }[]
}
