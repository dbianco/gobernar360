import { useQuery } from '@tanstack/react-query'

import { api } from '../../api/client'

export interface ListedSurvey {
  code: string
  title: string
  /** YYYY-MM-DD. */
  closes_on: string | null
}

export interface PublicQuestion {
  id: string
  kind: 'rating' | 'choice'
  text: string
  options: { id: string; text: string }[]
}

export interface PublicSurvey {
  slug: string
  /** Of the municipality. */
  name: string
  title: string
  intro: string
  closes_on: string | null
  questions: PublicQuestion[]
  /** Empty when it does not ask where they live. */
  zones: { id: string; name: string }[]
}

/** What was chosen of each question, by its id: a rating from 1 to 5 or an option. */
export type Answers = Record<string, string>

const base = (slug: string) => `/public/${encodeURIComponent(slug)}/surveys`

export const surveyPath = (slug: string, code: string) => `/p/${slug}/encuestas/${code}`

/** Those the municipality shows on its page. */
export function useListedSurveys(slug: string) {
  return useQuery({
    queryKey: ['public', slug, 'surveys'],
    queryFn: () => api<ListedSurvey[]>(base(slug)),
    retry: false,
  })
}

export function usePublicSurvey(slug: string, code: string) {
  return useQuery({
    queryKey: ['public', slug, 'surveys', code],
    queryFn: () => api<PublicSurvey>(`${base(slug)}/${encodeURIComponent(code)}`),
    retry: false,
    // What is being answered does not change under the finger.
    staleTime: Infinity,
  })
}

export const sendAnswers = (
  survey: PublicSurvey,
  code: string,
  body: { answers: Answers; zone_id: string; website: string; device: string },
) =>
  api(`${base(survey.slug)}/${encodeURIComponent(code)}/responses`, {
    method: 'POST',
    body: {
      device: body.device,
      website: body.website,
      zone_id: body.zone_id || null,
      answers: survey.questions.flatMap(({ id, kind }) => {
        const given = body.answers[id]
        if (!given) return []
        return [
          kind === 'rating'
            ? { question_id: id, rating: Number(given) }
            : { question_id: id, option_id: given },
        ]
      }),
    },
  })
