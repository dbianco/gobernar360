import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '../../api/client'
import type {
  LayerFeatures,
  LayerState,
  UsableBackground,
  ViewOut,
  ViewState,
  ViewSummary,
} from './types'

export const BASE = '/dashboards/maps'
export const BASE_PATH = '/d/maps'
export const KEY = 'maps'

/** How often the states are asked for again while a chosen layer is being fetched. */
export const POLL_MS = 2000

const STATES = [KEY, 'layers']

/** Every layer of the catalogue; asked again every 2 s while one of `chosen` is loading. */
export function useLayerStates(chosen: string[] = []) {
  return useQuery({
    queryKey: STATES,
    queryFn: () => api<LayerState[]>(`${BASE}/layers`),
    refetchInterval: (query) =>
      (query.state.data ?? []).some(
        (layer) => layer.status === 'loading' && chosen.includes(layer.key),
      )
        ? POLL_MS
        : false,
  })
}

/** Asks the server for a layer; its answer replaces the layer's state in the list. */
export function useLoadLayer() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (key: string) =>
      api<LayerState>(`${BASE}/layers/${key}/load`, { method: 'POST' }),
    onSuccess: (state) =>
      queryClient.setQueryData<LayerState[]>(STATES, (layers) =>
        layers?.map((layer) => (layer.key === state.key ? state : layer)),
      ),
  })
}

/**
 * What a layer has inside the visible area. `copy` is when its copy was fetched (null: there
 * is none, and nothing is asked), so a new copy is asked for again.
 */
export function useLayerFeatures(key: string, bbox: string | null, copy: string | null) {
  return useQuery({
    queryKey: [KEY, 'features', key, copy, bbox],
    queryFn: ({ signal }) =>
      api<LayerFeatures>(`${BASE}/layers/${key}/features`, { query: { bbox }, signal }),
    enabled: copy !== null && bbox !== null,
    // A copy does not change: a new one has another date.
    staleTime: Infinity,
    // What was on the map stays while the next area loads.
    placeholderData: keepPreviousData,
  })
}

/** The backgrounds the municipality can use. */
export function useBackgrounds() {
  return useQuery({
    queryKey: [KEY, 'backgrounds'],
    queryFn: () => api<UsableBackground[]>(`${BASE}/backgrounds`),
    staleTime: Infinity,
  })
}

const VIEWS = [KEY, 'views']

/** The member's own views and the shared ones; asked for only once somebody opens the list. */
export function useViews(enabled: boolean) {
  return useQuery({
    queryKey: VIEWS,
    queryFn: () => api<ViewSummary[]>(`${BASE}/views`),
    enabled,
  })
}

/** One view with what no longer exists left out. */
export function useView(id: string) {
  return useQuery({
    queryKey: [KEY, 'view', id],
    queryFn: () => api<ViewOut>(`${BASE}/views/${id}`),
    // What was opened is a record of that moment.
    staleTime: Infinity,
    retry: false,
  })
}

export function useSaveView() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { name: string; shared: boolean; state: ViewState }) =>
      api<ViewOut>(`${BASE}/views`, { method: 'POST', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: VIEWS }),
  })
}

export function useUpdateView() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; name?: string; shared?: boolean }) =>
      api<ViewSummary>(`${BASE}/views/${id}`, { method: 'PATCH', body }),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: VIEWS }),
        queryClient.invalidateQueries({ queryKey: [KEY, 'view'] }),
      ]),
  })
}

export function useDeleteView() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${BASE}/views/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: VIEWS }),
  })
}
