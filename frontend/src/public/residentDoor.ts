import { useQuery } from '@tanstack/react-query'

import { api, ApiError } from '../api/client'

export interface Door {
  slug: string
  name: string
}

export interface ResidentSession extends Door {
  level: number
  /** As CiDi has it; empty unless it verified their identity. */
  full_name: string
}

/** Whether residents can sign in with CiDi at a public page: it is not found when they cannot. */
export const useResidentDoor = (slug: string) =>
  useQuery({
    queryKey: ['resident-door', slug],
    queryFn: () => api<Door>(`/cidi/residents/${encodeURIComponent(slug)}`),
    retry: false,
  })

export const residentKey = (slug: string) => ['resident', slug]

/** The resident signed in at a public page; null when nobody is, which is not a failure. */
export const useResidentSession = (slug: string, enabled: boolean) =>
  useQuery({
    queryKey: residentKey(slug),
    queryFn: () =>
      api<ResidentSession>(`/resident/${encodeURIComponent(slug)}/session`).catch(
        (error: unknown) => {
          if (error instanceof ApiError && error.status === 401) return null
          throw error
        },
      ),
    enabled,
    retry: false,
  })

/** Where signing in begins, and what they go back to: their own page, or the complaint form. */
export const signInPath = (slug: string, backTo = '') =>
  `/api/cidi/residents/${encodeURIComponent(slug)}/start${backTo && `?back_to=${backTo}`}`
