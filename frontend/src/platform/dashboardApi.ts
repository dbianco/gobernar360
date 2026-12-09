import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, type Query } from '../api/client'
import { useAction as usePlatformAction } from './useAction'

/**
 * What stands on screen while the next query of the same hook loads:
 * `always` the previous answer, `query` only when the query has parameters (a page or a
 * search; a record by its id never shows another one), `never` nothing.
 */
export type Placeholder = 'always' | 'query' | 'never'

export interface DashboardApiOptions {
  /** The query keys a change refreshes. Defaults to the dashboard's own and the overview. */
  refresh?: string[]
  placeholder?: Placeholder
  /** A change that answers nothing gives `true`, so that a success can be told from a failure. */
  answerless?: boolean
}

export interface GetOptions {
  enabled?: boolean
  /** Overrides the dashboard's placeholder: `false` shows nothing while loading. */
  keepPrevious?: boolean
}

type Method = 'POST' | 'PUT' | 'PATCH' | 'DELETE'

/**
 * What every dashboard's `api.ts` has in common: the addresses, a cached `GET`, a change and the
 * hook that runs a change and refreshes what depends on it. Each dashboard keeps only its own
 * hooks, written with `useGet`.
 */
export function dashboardApi(key: string, options: DashboardApiOptions = {}) {
  const { refresh = [key, 'overview'], placeholder = 'always', answerless = false } = options
  const BASE = `/dashboards/${key}`

  function useGet<T>(
    name: string,
    path: string,
    query?: Query,
    settings: boolean | GetOptions = {},
  ) {
    const { enabled = true, keepPrevious } = typeof settings === 'boolean' ? { enabled: settings } : settings
    const keeps = keepPrevious === false ? 'never' : placeholder
    return useQuery({
      queryKey: [key, name, path, query ?? null],
      queryFn: () => api<T>(`${BASE}${path}`, { query }),
      enabled,
      placeholderData: keeps === 'always' || (keeps === 'query' && query) ? keepPreviousData : undefined,
    })
  }

  function send<T = unknown>(method: Method, path: string, body?: unknown) {
    const request = api<T>(`${BASE}${path}`, { method, body })
    return answerless ? request.then((answer) => answer ?? (true as T)) : request
  }

  const useAction = () => usePlatformAction(refresh)

  return { KEY: key, BASE, BASE_PATH: `/d/${key}`, useGet, send, useAction }
}
