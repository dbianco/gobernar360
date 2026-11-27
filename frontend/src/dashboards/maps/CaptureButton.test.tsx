import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { Map as LeafletMap } from 'leaflet'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { CaptureBlockedError } from './capture'
import { CaptureButton } from './CaptureButton'

const capture = vi.hoisted(() => vi.fn())
vi.mock('./capture', async (original) => ({
  ...(await original<typeof import('./capture')>()),
  capture,
}))

const map = {} as LeafletMap
const downloads: { name: string; href: string }[] = []

beforeEach(() => {
  capture.mockReset()
  downloads.length = 0
  URL.createObjectURL = vi.fn(() => 'blob:capture')
  URL.revokeObjectURL = vi.fn()
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    downloads.push({ name: this.download, href: this.href })
  })
})

afterEach(() => vi.restoreAllMocks())

function renderButton(title = 'Escuelas') {
  renderApp(
    <CaptureButton map={map} title={title} municipality="Municipalidad de Noetinger" />,
    { me: makeMe() },
  )
  return userEvent.setup()
}

it('downloads the picture with the municipality and the date in its name', async () => {
  capture.mockResolvedValue(new Blob(['png'], { type: 'image/png' }))
  const user = renderButton()

  await user.click(screen.getByRole('button', { name: t('maps.capture.button') }))

  await waitFor(() => expect(downloads).toHaveLength(1))
  expect(downloads[0]).toEqual({
    name: 'mapa-municipalidad-de-noetinger-2026-11-23.png',
    href: 'blob:capture',
  })
  expect(capture).toHaveBeenCalledWith(map, {
    title: 'Escuelas',
    municipality: 'Municipalidad de Noetinger',
    date: expect.any(Date),
    withBackground: true,
  })
})

it('a tainted canvas offers the capture without background', async () => {
  capture.mockRejectedValueOnce(new CaptureBlockedError())
  const user = renderButton()

  await user.click(screen.getByRole('button', { name: t('maps.capture.button') }))

  expect(await screen.findByText(t('maps.capture.blocked'))).toBeInTheDocument()
  expect(downloads).toHaveLength(0)

  capture.mockResolvedValue(new Blob(['png'], { type: 'image/png' }))
  await user.click(screen.getByRole('button', { name: t('maps.capture.withoutBackground') }))

  await waitFor(() => expect(downloads).toHaveLength(1))
  expect(capture).toHaveBeenLastCalledWith(
    map,
    expect.objectContaining({ withBackground: false }),
  )
  expect(screen.queryByText(t('maps.capture.blocked'))).not.toBeInTheDocument()
})

it('another failure is told as such, without the offer', async () => {
  capture.mockRejectedValue(new Error('boom'))
  const user = renderButton()

  await user.click(screen.getByRole('button', { name: t('maps.capture.button') }))

  expect(await screen.findByText(t('maps.capture.failed'))).toBeInTheDocument()
  expect(
    screen.queryByRole('button', { name: t('maps.capture.withoutBackground') }),
  ).not.toBeInTheDocument()
})
