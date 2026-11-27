import { CENTRO, makeZone, NORTE, square, boundary } from '../../platform/geo/testData'
import type { MapBackground } from '../../platform/geo/types'
import { STANDARD_MAP } from '../../test/server'
import type { LayerState, ViewOut, ViewSummary } from './types'

export { CENTRO, NORTE } from '../../platform/geo/testData'
export const SAN_MARTIN = makeZone({
  id: 'z-3',
  name: 'San Martín',
  boundary: boundary(square(-61, -31)),
})
export const ZONES = [makeZone(), NORTE, SAN_MARTIN]

export const STANDARD: MapBackground = STANDARD_MAP.background
export const CYCLING: MapBackground = {
  ...STANDARD,
  key: 'cyclosm',
  url: 'https://{s}.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png',
  attribution: 'CyclOSM | Map data &copy; OpenStreetMap contributors',
  max_zoom: 20,
}

export function makeLayer(overrides: Partial<LayerState> = {}): LayerState {
  return {
    key: 'cursos_agua',
    title: 'Cursos de agua',
    group: 'Agua',
    kind: 'line',
    status: 'not_loaded',
    stale: false,
    fetched_at: null,
    error_code: null,
    feature_count: 0,
    ...overrides,
  }
}

export const WATER = makeLayer()
export const BURNT = makeLayer({
  key: 'area_quemada_2025',
  title: 'Áreas quemadas 2025',
  group: 'Ambiente',
  kind: 'polygon',
})
export const FIRE_STATIONS = makeLayer({
  key: 'cuartel_bomberos',
  title: 'Cuartel de bomberos voluntarios',
  group: 'Emergencias',
  kind: 'point',
})
export const LAYERS = [WATER, BURNT, FIRE_STATIONS]

export const FETCHED = '2026-11-20T15:00:00Z'

export const MINE: ViewSummary = {
  id: 'v-1',
  name: 'Mi recorrido',
  shared: false,
  owner_id: 'u-1',
  owner_name: 'Ana Gómez',
  mine: true,
  created_at: '2026-11-20T15:00:00Z',
  updated_at: '2026-11-20T15:00:00Z',
}
export const SHARED: ViewSummary = {
  ...MINE,
  id: 'v-2',
  name: 'Zonas de riesgo',
  shared: true,
  owner_id: 'u-2',
  owner_name: 'Luis Pérez',
  mine: false,
}

export function makeViewOut(overrides: Partial<ViewOut> = {}): ViewOut {
  return {
    ...MINE,
    state: {
      version: 1,
      background: 'cyclosm',
      zone_ids: [CENTRO.id],
      layers: ['cursos_agua'],
      center: [-31.5, -61.5],
      zoom: 11,
    },
    skipped: { zones: 0, layers: 0, background: false },
    ...overrides,
  }
}
