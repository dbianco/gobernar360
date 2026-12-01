import type { Map as LeafletMap } from 'leaflet'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const toCanvas = vi.hoisted(() => vi.fn())
vi.mock('modern-screenshot', () => ({ domToCanvas: toCanvas }))

import { capture, CaptureBlockedError, fileName } from './capture'

const drawn: string[] = []
let tainted = false

function fakeContext() {
  return {
    fillText: (text: string) => drawn.push(text),
    measureText: (text: string) => ({ width: text.length * 6 }),
    fillRect: vi.fn(),
    drawImage: vi.fn(),
    set fillStyle(_value: string) {},
    set font(_value: string) {},
    set textAlign(_value: string) {},
    set textBaseline(_value: string) {},
  }
}

beforeEach(() => {
  drawn.length = 0
  tainted = false
  toCanvas.mockReset()
  toCanvas.mockResolvedValue(Object.assign(document.createElement('canvas'), { width: 800, height: 600 }))
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(
    () => fakeContext() as unknown as CanvasRenderingContext2D,
  )
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (callback) {
    if (tainted) throw new DOMException('The canvas has been tainted', 'SecurityError')
    callback(new Blob(['png'], { type: 'image/png' }))
  })
})

afterEach(() => vi.restoreAllMocks())

/** A map with the elements Leaflet keeps: tiles with or without CORS, controls, attribution. */
function makeMap(options: { cors: boolean } = { cors: true }) {
  const container = document.createElement('div')
  container.innerHTML =
    '<div class="leaflet-tile-pane"><img class="leaflet-tile"></div>' +
    '<div class="leaflet-overlay-pane"></div>' +
    '<div class="leaflet-control-container"><div class="leaflet-control-attribution">' +
    '<a>Leaflet</a> | &copy; OpenStreetMap contributors</div></div>'
  if (options.cors) container.querySelector('img')?.setAttribute('crossorigin', 'anonymous')
  Object.defineProperty(container, 'clientWidth', { value: 400 })
  Object.defineProperty(container, 'clientHeight', { value: 300 })
  return { getContainer: () => container } as unknown as LeafletMap
}

const options = {
  title: 'Escuelas y zonas',
  municipality: 'Noetinger',
  date: new Date(2026, 10, 3, 23, 30),
  withBackground: true,
}

it('capture draws title municipality date and attribution', async () => {
  const blob = await capture(makeMap(), options)

  expect(blob.type).toBe('image/png')
  expect(drawn).toContain('Noetinger')
  expect(drawn).toContain('Escuelas y zonas')
  expect(drawn).toContain('03/11/2026')
  expect(drawn.join(' ')).toContain('© OpenStreetMap contributors')
})

it('the view name is left out when there is none', async () => {
  await capture(makeMap(), { ...options, title: '' })

  expect(drawn).toContain('Noetinger')
  expect(drawn.join('|')).not.toContain('||')
})

it('the controls are not photographed and the background goes only when asked to', async () => {
  const map = makeMap()
  await capture(map, options)
  await capture(map, { ...options, withBackground: false })

  const [withTiles, withoutTiles] = toCanvas.mock.calls.map(
    ([element, settings]) => [element, settings.filter] as [HTMLElement, (node: Node) => boolean],
  )
  const tiles = withTiles[0].querySelector('.leaflet-tile-pane') as Node
  const controls = withTiles[0].querySelector('.leaflet-control-container') as Node
  expect(withTiles[1](tiles)).toBe(true)
  expect(withTiles[1](controls)).toBe(false)
  expect(withoutTiles[1](tiles)).toBe(false)
  expect(withoutTiles[1](withoutTiles[0].querySelector('.leaflet-overlay-pane') as Node)).toBe(true)
})

it('a tile loaded without CORS blocks the capture before drawing anything', async () => {
  await expect(capture(makeMap({ cors: false }), options)).rejects.toBeInstanceOf(
    CaptureBlockedError,
  )
  expect(toCanvas).not.toHaveBeenCalled()
})

it('a tile without CORS does not matter when the background is left out', async () => {
  await expect(
    capture(makeMap({ cors: false }), { ...options, withBackground: false }),
  ).resolves.toBeInstanceOf(Blob)
})

it('a tainted canvas is reported as blocked', async () => {
  tainted = true

  await expect(capture(makeMap(), options)).rejects.toBeInstanceOf(CaptureBlockedError)
})

it('another failure is not reported as blocked', async () => {
  toCanvas.mockRejectedValue(new Error('boom'))

  await expect(capture(makeMap(), options)).rejects.toThrow('boom')
})

it('the file name has municipality and date', () => {
  expect(fileName('Municipalidad de Ñandú', new Date(2026, 0, 5, 23, 59))).toBe(
    'mapa-municipalidad-de-nandu-2026-01-05.png',
  )
})
