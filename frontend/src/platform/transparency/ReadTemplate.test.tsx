import { fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { ReadTemplate } from './ReadTemplate'

const URL = '/transparency/staff/read'

function renderButton() {
  const onRead = vi.fn()
  renderApp(<ReadTemplate url={URL} onRead={onRead} />, { me: makeMe() })
  const upload = async (content: BlobPart) => {
    await screen.findByRole('button', { name: t('transparency.read') })
    const input = document.querySelector('input[type=file]') as HTMLInputElement
    await userEvent.upload(input, new File([content], 'nomina.csv', { type: 'text/csv' }))
  }
  return { onRead, upload }
}

it('brings the rows of the file, whichever way it was encoded', async () => {
  const { onRead, upload } = renderButton()
  const reads = mockApi('post', URL, [{ post: 'Intendente' }])

  // As Excel saves it: ñ is 0xF1.
  await upload(new Uint8Array([0x61, 0xf1, 0x6f]))

  await waitFor(() => expect(onRead).toHaveBeenCalledWith([{ post: 'Intendente' }]))
  expect(reads.map((request) => request.body)).toEqual([{ csv: 'año' }])
})

it('says on which lines the file has something wrong, until the next one', async () => {
  const { onRead, upload } = renderButton()
  const details = [
    { line: 3, code: 'not_date', column: 'fecha_inicio', value: 'ayer' },
    { line: 4, code: 'not_date', column: 'fecha_fin', value: 'hoy' },
  ]
  mockApi('post', URL, { error: { code: 'dataset_file_invalid', details } }, 422)
  await upload('x')

  expect(await screen.findByText(t('openData.upload.hasErrors', { count: 2 }))).toBeVisible()
  expect(screen.getAllByRole('listitem')).toHaveLength(2)
  expect(screen.getAllByRole('listitem')[0]).toHaveTextContent('ayer')
  expect(onRead).not.toHaveBeenCalled()

  mockApi('post', URL, [])
  await upload('y')
  await waitFor(() => expect(onRead).toHaveBeenCalledWith([]))
  expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
})

it('does nothing when no file is chosen', async () => {
  const { onRead } = renderButton()
  const reads = mockApi('post', URL, [])
  await screen.findByRole('button', { name: t('transparency.read') })

  fireEvent.change(document.querySelector('input[type=file]') as HTMLInputElement)
  await new Promise((resolve) => setTimeout(resolve, 20))

  expect(reads).toHaveLength(0)
  expect(onRead).not.toHaveBeenCalled()
})

it('says why else it could not be read', async () => {
  const { upload } = renderButton()
  mockApiError('post', URL, 403, 'forbidden')
  await upload('x')
  expect(await screen.findByText(t('errors.forbidden'))).toBeVisible()

  vi.spyOn(FileReader.prototype, 'readAsArrayBuffer').mockImplementation(function (
    this: FileReader,
  ) {
    this.onerror?.(new ProgressEvent('error') as ProgressEvent<FileReader>)
  })
  await upload('x')
  expect(await screen.findByText(t('openData.upload.unreadable'))).toBeVisible()
  vi.restoreAllMocks()
})
