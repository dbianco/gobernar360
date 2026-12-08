export const STATES = ['draft', 'open', 'closed'] as const
export type State = (typeof STATES)[number]

export type QuestionKind = 'rating' | 'choice'

/** What a rating can be about: each is an indicator followed from one survey to the next. */
export const TOPICS = [
  'general',
  'cleaning',
  'lighting',
  'streets',
  'parks',
  'safety',
  'health',
  'attention',
] as const
export type Topic = (typeof TOPICS)[number]

export const MAX_QUESTIONS = 10
export const MIN_OPTIONS = 2
export const MAX_OPTIONS = 10

export interface SurveyRow {
  id: string
  title: string
  state: State
  /** ISO date-times. */
  opened_at: string | null
  closed_at: string | null
  /** Last day it can be answered, YYYY-MM-DD. */
  closes_on: string | null
  /** The public page shows it, besides the link. */
  is_listed: boolean
  responses: number
}

export interface Question {
  id: string
  kind: QuestionKind
  text: string
  topic: Topic | null
  options: { id: string; text: string }[]
}

export interface Survey extends SurveyRow {
  intro: string
  asks_zone: boolean
  questions: Question[]
  /** Where it is answered. Null while the municipality has no public page. */
  path: string | null
}

export interface QuestionResults {
  id: string
  kind: QuestionKind
  text: string
  topic: Topic | null
  /** Who answered this one: none is compulsory. */
  answers: number
  bars: { rating: number | null; text: string | null; count: number; share: number | null }[]
  /** Of a rating. */
  average: number | null
  satisfied: number | null
}

export interface Results {
  responses: number
  /** With fewer answers than these nothing is shown, nor of a zone. */
  threshold: number
  enough: boolean
  questions: QuestionResults[]
  zones: {
    /** Null: those who did not say it. */
    zone: string | null
    /** Null: hidden, because they are few. */
    responses: number | null
    ratings: { question_id: string; answers: number | null; satisfied: number | null }[]
  }[]
}

export interface Summary {
  from: string
  to: string
  responses: number
  threshold: number
  topics: { topic: Topic; answers: number; satisfied: number | null; average: number | null }[]
  open: SurveyRow[]
}

export interface Page<T> {
  items: T[]
  total: number
}
