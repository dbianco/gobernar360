import type { MapBackground } from '../../platform/geo/types'

export type LayerStatus = 'not_loaded' | 'loading' | 'ready' | 'failed'
export type LayerErrorCode = 'source_unavailable' | 'too_large' | 'area_unknown' | 'unknown'

/** A layer of the catalogue and where the municipality's copy of it stands. */
export interface LayerState {
  key: string
  /** Spanish, from the API's catalogue. */
  title: string
  group: string
  kind: 'point' | 'line' | 'polygon'
  status: LayerStatus
  /** The copy is past its expiry, or the last fetch failed and what is kept is older. */
  stale: boolean
  fetched_at: string | null
  error_code: LayerErrorCode | null
  feature_count: number
}

export interface LayerFeature {
  id: string
  /** Only those the catalogue keeps for the layer, as text. */
  properties: Record<string, string>
  geometry: GeoJSON.Geometry
}

export interface LayerFeatures {
  features: LayerFeature[]
  /** There are more inside the area than were sent. */
  truncated: boolean
}

/** A background the municipality can use. */
export type UsableBackground = MapBackground

/** What the map shows. `background` null: the municipality's own choice. */
export interface MapSelection {
  background: string | null
  zoneIds: string[]
  layers: string[]
}

/** What a saved view keeps of the screen; `center` is latitude then longitude. */
export interface ViewState {
  version: 1
  background: string | null
  zone_ids: string[]
  layers: string[]
  center: [number, number]
  zoom: number
}

export interface ViewSummary {
  id: string
  name: string
  shared: boolean
  owner_id: string
  owner_name: string
  /** Whoever asks saved it. */
  mine: boolean
  created_at: string
  updated_at: string
}

/** What the view pointed at that no longer exists, left out when it was opened. */
export interface Skipped {
  zones: number
  layers: number
  background: boolean
}

export interface ViewOut extends ViewSummary {
  state: ViewState
  skipped: Skipped
}
