import { useQuery } from '@tanstack/react-query'

import { api } from '../../api/client'
import type { Subject, SubjectKind } from './types'

/** What the signed-in person may link to. */
export function useSubjectKinds() {
  return useQuery({
    queryKey: ['subjects', 'kinds'],
    queryFn: () => api<SubjectKind[]>('/subjects/kinds'),
  })
}

/** The kind of record money comes from (budget lines), when the person may see any. */
export function useFundsKind(): SubjectKind | null {
  return useSubjectKinds().data?.find((kind) => kind.funds) ?? null
}

/** The kind of record that is a project, when the person may see any. */
export function useProjectKind(): SubjectKind | null {
  return useSubjectKinds().data?.find((kind) => kind.project) ?? null
}

/** Subjects of one kind that match a search. */
export function useSubjectSearch(kind: SubjectKind, q: string) {
  return useQuery({
    queryKey: ['subjects', 'search', kind, q],
    queryFn: () =>
      api<Subject[]>('/subjects/search', {
        query: { dashboard_key: kind.dashboard_key, kind: kind.kind, q, limit: 24 },
      }),
    // Keep the options on screen while the next search loads.
    placeholderData: (previous) => previous,
  })
}
