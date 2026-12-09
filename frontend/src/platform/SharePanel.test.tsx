import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import { renderApp, t } from '../test/render'
import { SharePanel } from './SharePanel'

afterEach(() => vi.restoreAllMocks())

const show = () => renderApp(<SharePanel path="/p/noetinger/reclamos" name="qr-reclamos" />, { me: null })
const LINK = `${location.origin}/p/noetinger/reclamos`

it('shows a public address as a link and as a code, and copies it', async () => {
  const user = userEvent.setup()
  show()
  expect(screen.getByRole('link', { name: LINK })).toHaveAttribute('href', '/p/noetinger/reclamos')
  const code = screen.getByRole('img', { name: t('share.qr') })
  expect(code.querySelector('path')!.getAttribute('d')!.length).toBeGreaterThan(1000)

  await user.click(screen.getByRole('button', { name: t('share.copy') }))

  expect(await screen.findByRole('button', { name: t('share.copied') })).toBeInTheDocument()
  expect(await navigator.clipboard.readText()).toBe(LINK)
})

it('does not say that it copied what it could not', async () => {
  const user = userEvent.setup()
  show()
  vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('denied'))
  await user.click(screen.getByRole('button', { name: t('share.copy') }))
  expect(screen.getByRole('button', { name: t('share.copy') })).toBeInTheDocument()
})

it('downloads the code as a picture to print', async () => {
  const drawn: number[][] = []
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
    fillRect: (...square: number[]) => drawn.push(square),
  } as unknown as null)
  vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue('data:image/png;base64,AA==')
  const files: [string, string][] = []
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    files.push([this.download, this.href])
  })
  show()

  await userEvent.click(screen.getByRole('button', { name: t('share.downloadQr') }))

  expect(files).toEqual([['qr-reclamos.png', 'data:image/png;base64,AA==']])
  // First the white page; then each dark module, in whole pixels and inside the white border.
  const [[, , side], ...modules] = drawn
  const size = modules[0][2]
  expect(Number.isInteger(size)).toBe(true)
  expect(side).toBeGreaterThan(1000)
  expect(Math.min(...modules.map(([x]) => x))).toBe(4 * size)
  expect(Math.max(...modules.map(([x]) => x))).toBe(side - 5 * size)
})
