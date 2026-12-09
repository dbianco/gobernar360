import type { ComplaintFormInfo, Tracked } from './api'

export const API = '/public/noetinger/complaints'
export const CODE = 'K7M4P2QX9R'

export const FORM: ComplaintFormInfo = {
  slug: 'noetinger',
  name: 'Noetinger',
  kind: 'municipality',
  is_open: true,
  notice: 'Atendemos de 7 a 13.\nLos cortes de luz, a la cooperativa.',
  types: [
    { id: 'ty-1', name: 'Bache' },
    { id: 'ty-2', name: 'Luminaria apagada' },
  ],
  bounds: [-62.32, -32.38, -62.3, -32.35],
  background: {
    key: 'standard',
    url: 'https://tiles.test/{z}/{x}/{y}.png',
    attribution: 'Mapa de prueba',
    max_zoom: 19,
    provider: null,
    tile_size: 256,
    zoom_offset: 0,
    cors: true,
  },
  max_photos: 3,
  contact_days: 365,
}

export const TRACKED: Tracked = {
  number: 12,
  type: 'Luminaria apagada',
  received_at: '2026-03-02T12:30:00Z',
  state: 'waiting',
  photos: 1,
  steps: [
    { state: 'received', at: '2026-03-02T12:30:00Z', message: '' },
    { state: 'assigned', at: '2026-03-03T12:30:00Z', message: '' },
    { state: 'waiting', at: '2026-03-04T12:30:00Z', message: '¿De qué lado de la calle está?' },
  ],
}
