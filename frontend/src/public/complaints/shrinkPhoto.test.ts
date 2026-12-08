import { afterEach, expect, it, vi } from 'vitest'

import { shrinkPhoto } from './shrinkPhoto'

const FILE = new Blob(['original'], { type: 'image/png' })
const MADE = new Blob(['made'], { type: 'image/jpeg' })

function withImage(width: number, height: number, made: Blob | null = MADE) {
  const drawn: unknown[][] = []
  vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width, height, close: vi.fn() })))
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
    drawImage: (...args: unknown[]) => drawn.push(args.slice(1)),
  } as unknown as null)
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done, type) => {
    expect(type).toBe('image/jpeg')
    done(made)
  })
  return drawn
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('draws a large photo again, as large as it will be kept', async () => {
  const drawn = withImage(3000, 4000)
  expect(await shrinkPhoto(FILE)).toBe(MADE)
  expect(drawn).toEqual([[0, 0, 1200, 1600]])
})

it('draws a small one as it is: it still leaves behind what the phone wrote in it', async () => {
  const drawn = withImage(800, 600)
  expect(await shrinkPhoto(FILE)).toBe(MADE)
  expect(drawn).toEqual([[0, 0, 800, 600]])
})

it('sends as it is what it cannot open or draw', async () => {
  withImage(800, 600, null)
  expect(await shrinkPhoto(FILE)).toBe(FILE)
  vi.stubGlobal('createImageBitmap', vi.fn().mockRejectedValue(new Error('not an image')))
  expect(await shrinkPhoto(FILE)).toBe(FILE)
})
