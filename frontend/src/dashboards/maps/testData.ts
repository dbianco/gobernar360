import { makeZone, NORTE, square, boundary } from '../../platform/geo/testData'
import type { MapBackground } from '../../platform/geo/types'
import { STANDARD_MAP } from '../../test/server'
import type { LayerState } from './types'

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
