import type { Map as LeafletMap } from 'leaflet'

const BAND_PADDING = 10
const LINE = 16
const SMALL_LINE = 13

/** The browser refuses to export a map whose background was loaded without CORS. */
export class CaptureBlockedError extends Error {
  constructor() {
    super('The map cannot be exported: its background does not allow it')
    this.name = 'CaptureBlockedError'
  }
}

export interface CaptureOptions {
  /** The saved view's name; empty when the map is not a saved view. */
  title: string
  municipality: string
  date: Date
  /** False draws the zones and layers over a plain background. */
  withBackground: boolean
}

const pad = (value: number) => String(value).padStart(2, '0')

/** Local time, as the dates on screen are. */
function isoDay(date: Date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function shownDay(date: Date) {
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()}`
}

/** `mapa-<municipality>-<yyyy-mm-dd>.png`. */
export function fileName(municipality: string, date: Date) {
  const slug = municipality
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
  return `mapa-${slug}-${isoDay(date)}.png`
}

/** Breaks a text into lines no wider than `width`. */
function wrap(context: CanvasRenderingContext2D, text: string, width: number) {
  const lines: string[] = []
  let line = ''
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${word}` : word
    if (line && context.measureText(next).width > width) {
      lines.push(line)
      line = word
    } else line = next
  }
  return line ? [...lines, line] : lines
}

const blocked = (error: unknown) => error instanceof DOMException && error.name === 'SecurityError'

/**
 * A PNG of what the map shows: its tiles, zones and layers, with a band below that says
 * what and whose it is (municipality, view, date) and the attributions its backgrounds ask for.
 */
export async function capture(map: LeafletMap, options: CaptureOptions): Promise<Blob> {
  const container = map.getContainer()
  const tiles = [...container.querySelectorAll<HTMLImageElement>('.leaflet-tile-pane img')]
  // A tile that came without CORS would taint the canvas (or be left out of it, blank).
  if (options.withBackground && tiles.some((tile) => tile.crossOrigin !== 'anonymous'))
    throw new CaptureBlockedError()

  // Loaded only when someone asks for a picture.
  const { domToCanvas } = await import('modern-screenshot')
  const picture = await domToCanvas(container, {
    backgroundColor: '#ffffff',
    font: false,
    filter: (node) =>
      !(
        node instanceof Element &&
        (node.classList.contains('leaflet-control-container') ||
          (!options.withBackground && node.classList.contains('leaflet-tile-pane')))
      ),
  })

  const credit = (
    container.querySelector('.leaflet-control-attribution')?.textContent ?? ''
  ).trim()
  const output = document.createElement('canvas')
  output.width = picture.width
  output.height = picture.height
  const context = output.getContext('2d')
  if (!context) throw new Error('The browser gave no canvas to draw on')

  // The band's height depends on how the attribution wraps, which is known only when drawing.
  context.font = `${SMALL_LINE - 3}px sans-serif`
  const credits = wrap(context, credit, picture.width - 2 * BAND_PADDING)
  const band = 2 * BAND_PADDING + LINE + credits.length * SMALL_LINE
  output.height = picture.height + band

  context.fillStyle = '#ffffff'
  context.fillRect(0, 0, output.width, output.height)
  context.drawImage(picture, 0, 0)

  context.textBaseline = 'top'
  context.fillStyle = '#212529'
  context.font = `bold ${LINE - 3}px sans-serif`
  context.textAlign = 'left'
  const top = picture.height + BAND_PADDING
  context.fillText(options.municipality, BAND_PADDING, top)
  if (options.title) {
    const x = BAND_PADDING + context.measureText(options.municipality).width + BAND_PADDING
    context.font = `${LINE - 3}px sans-serif`
    context.fillText(options.title, x, top)
  }
  context.font = `${LINE - 3}px sans-serif`
  context.textAlign = 'right'
  context.fillText(shownDay(options.date), output.width - BAND_PADDING, top)
  context.textAlign = 'left'
  context.fillStyle = '#495057'
  context.font = `${SMALL_LINE - 3}px sans-serif`
  credits.forEach((line, index) =>
    context.fillText(line, BAND_PADDING, top + LINE + index * SMALL_LINE),
  )

  return new Promise<Blob>((resolve, reject) => {
    try {
      output.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('No picture came out'))), 'image/png')
    } catch (error) {
      reject(blocked(error) ? new CaptureBlockedError() : error)
    }
  })
}
