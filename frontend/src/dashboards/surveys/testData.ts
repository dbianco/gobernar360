import type { Results, Summary, Survey, SurveyRow } from './types'

export const ROW: SurveyRow = {
  id: 'su-1',
  title: '¿Cómo está tu barrio?',
  state: 'open',
  opened_at: '2026-11-02T12:00:00Z',
  closed_at: null,
  closes_on: '2026-12-15',
  is_listed: true,
  responses: 12,
}

export const makeSurvey = (overrides: Partial<Survey> = {}): Survey => ({
  ...ROW,
  intro: 'Son dos minutos.',
  asks_zone: true,
  questions: [
    { id: 'qu-1', kind: 'rating', text: '¿Y la limpieza?', topic: 'cleaning', options: [] },
    {
      id: 'qu-2',
      kind: 'choice',
      text: '¿Qué falta?',
      topic: null,
      options: [
        { id: 'op-1', text: 'Árboles' },
        { id: 'op-2', text: 'Luces' },
      ],
    },
    { id: 'qu-3', kind: 'rating', text: '¿Y el club?', topic: null, options: [] },
  ],
  path: '/p/noetinger/encuestas/barrio24',
  ...overrides,
})

export const DRAFT: Partial<Survey> = {
  state: 'draft',
  opened_at: null,
  closes_on: null,
  responses: 0,
}

export const RESULTS: Results = {
  responses: 12,
  threshold: 5,
  enough: true,
  questions: [
    {
      id: 'qu-1',
      kind: 'rating',
      text: '¿Y la limpieza?',
      topic: 'cleaning',
      answers: 10,
      bars: [5, 4, 3, 2, 1].map((rating) => ({ rating, text: null, count: rating, share: 0.2 })),
      average: 3.67,
      satisfied: 0.6,
    },
    {
      id: 'qu-2',
      kind: 'choice',
      text: '¿Qué falta?',
      topic: null,
      answers: 9,
      bars: [
        { rating: null, text: 'Árboles', count: 7, share: 0.7778 },
        { rating: null, text: 'Luces', count: 2, share: 0.2222 },
      ],
      average: null,
      satisfied: null,
    },
    {
      id: 'qu-3',
      kind: 'rating',
      text: '¿Y el club?',
      topic: null,
      answers: 0,
      bars: [5, 4, 3, 2, 1].map((rating) => ({ rating, text: null, count: 0, share: null })),
      average: null,
      satisfied: null,
    },
  ],
  zones: [
    {
      zone: 'Centro',
      responses: 7,
      ratings: [
        { question_id: 'qu-1', answers: 6, satisfied: 0.5 },
        { question_id: 'qu-3', answers: null, satisfied: null },
      ],
    },
    {
      zone: null,
      responses: null,
      ratings: [
        { question_id: 'qu-1', answers: null, satisfied: null },
        { question_id: 'qu-3', answers: null, satisfied: null },
      ],
    },
  ],
}

export const SUMMARY: Summary = {
  from: '2025-11-24',
  to: '2026-11-23',
  responses: 40,
  threshold: 5,
  topics: [
    { topic: 'cleaning', answers: 36, satisfied: 0.625, average: 3.71 },
    { topic: 'health', answers: 3, satisfied: null, average: null },
  ],
  open: [ROW],
}
