import type { Party } from '../../platform/parties/types'
import type { Person } from '../../platform/people/types'

export type { Lookup } from '../../platform/people/types'

export interface Page<T> {
  items: T[]
  total: number
}

/** `expired`: nobody closed it, and its last day has passed. */
export const OFFER_STATES = ['open', 'expired', 'filled', 'closed'] as const
export type OfferState = (typeof OFFER_STATES)[number]
export const APPLICATION_STATES = ['applied', 'called', 'hired', 'discarded'] as const
export type ApplicationState = (typeof APPLICATION_STATES)[number]

export interface ApplicationCounts {
  total: number
  called: number
  hired: number
  discarded: number
}

export interface Offer {
  id: string
  employer: Party
  title: string
  description: string
  requirements: string
  openings: number
  /** YYYY-MM-DD, like the other two. */
  opened_on: string
  closes_on: string | null
  state: OfferState
  ended_on: string | null
  applications: ApplicationCounts
}

export interface Applicant {
  id: string
  person: Person
  profile: string
}

export interface ApplicantRow extends Applicant {
  applications: ApplicationCounts
}

export interface Application {
  id: string
  offer: { id: string; title: string }
  applicant: Applicant
  applied_on: string
  state: ApplicationState
  state_on: string
}

export interface Settings {
  how_to_apply: string
}

export interface Summary {
  year: number
  /** Today, whatever the year. */
  open_offers: number
  openings: number
  expired: number
  offers: number
  applications: number
  applicants: number
  hired: number
  monthly: { month: number; offers: number; applications: number; hired: number }[]
  employers: { employer: Party; offers: number; openings: number; hired: number }[]
}
