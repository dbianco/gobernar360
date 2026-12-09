import type { QuestionKind, Survey, Topic } from './types'

/** A question being written. It has no id until it is saved: the key is only for the screen. */
export interface DraftQuestion {
  key: number
  kind: QuestionKind
  text: string
  topic: Topic | ''
  options: string[]
}

let lastKey = 0

export const newQuestion = (): DraftQuestion => ({
  key: ++lastKey,
  kind: 'rating',
  text: '',
  topic: '',
  options: ['', ''],
})

export const draftOf = (survey: Survey): DraftQuestion[] =>
  survey.questions.map((question) => ({
    key: ++lastKey,
    kind: question.kind,
    text: question.text,
    topic: question.topic ?? '',
    options: question.options.length > 0 ? question.options.map(({ text }) => text) : ['', ''],
  }))

/** As the API takes it: only what goes with its kind. */
export const questionBody = ({ kind, text, topic, options }: DraftQuestion) =>
  kind === 'rating' ? { kind, text, topic: topic || null } : { kind, text, options }

/** The list with one thing in another place. */
export function moved<T>(items: T[], from: number, to: number): T[] {
  const next = [...items]
  next.splice(to, 0, ...next.splice(from, 1))
  return next
}
