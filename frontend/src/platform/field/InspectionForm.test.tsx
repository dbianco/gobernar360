import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { server } from '../../test/server'
import { InspectionForm } from './InspectionForm'
import { SEEN } from './testData'

const SUBJECT = { dashboard_key: 'projects', kind: 'project', ref: 'pr-1' }
const photo = (name: string) => new File([name], name, { type: 'image/jpeg', lastModified: 1 })

function mockPosition(
  answer: (found: PositionCallback, failed: PositionErrorCallback) => void,
) {
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { getCurrentPosition: answer },
  })
}

/** Answer each photo in turn with the status given, and keep what went. */
function mockPhotos(...statuses: number[]) {
  const sent: { path: string; size: number }[] = []
  server.use(
    http.put('*/api/field/inspections/:id/photos/:photo', async ({ request, params }) => {
      const status = statuses[sent.length] ?? 201
      sent.push({
        path: `${params.id}/${params.photo}`,
        size: (await request.arrayBuffer()).byteLength,
      })
      return new HttpResponse(null, { status })
    }),
  )
  return sent
}

let done: () => void

beforeEach(() => {
  done = vi.fn()
  URL.createObjectURL = vi.fn(() => 'blob:photo')
  URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
  delete (navigator as { geolocation?: unknown }).geolocation
})

function show(props: Partial<Parameters<typeof InspectionForm>[0]> = {}) {
  return renderApp(<InspectionForm subject={SUBJECT} onDone={done} {...props} />, {
    me: makeMe(),
  })
}

const uploadInput = () => document.querySelector<HTMLInputElement>('input[type=file]')!

test('what was seen goes with an id of its own, and the form closes', async () => {
  const requests: { path: string; body: unknown }[] = []
  server.use(
    http.put('*/api/field/inspections/:id', async ({ request, params }) => {
      requests.push({ path: String(params.id), body: await request.json() })
      return HttpResponse.json({ id: params.id }, { status: 201 })
    }),
  )
  const user = userEvent.setup()
  show({ visitId: 'v-1' })

  await user.type(screen.getByLabelText(t('field.form.note')), '  Cordón roto  ')
  await user.click(screen.getByRole('button', { name: t('field.form.save') }))

  await waitFor(() => expect(done).toHaveBeenCalled())
  expect(requests[0].path).toMatch(/^[0-9a-f-]{36}$/)
  expect(requests[0].body).toMatchObject({
    subject: SUBJECT,
    visit_id: 'v-1',
    note: 'Cordón roto',
    location: null,
    accuracy_m: null,
    corrects_id: null,
  })
  expect(requests[0].body).not.toHaveProperty('id')
  expect(new Date((requests[0].body as { recorded_at: string }).recorded_at).getTime()).not.toBeNaN()
})

test('there is nothing to save without a note or a photo', async () => {
  const user = userEvent.setup()
  show()

  await user.click(screen.getByRole('button', { name: t('field.form.save') }))

  expect(await screen.findByText(t('field.form.needsSomething'))).toBeInTheDocument()
  expect(done).not.toHaveBeenCalled()
})

test('the photos go one by one after the inspection, each with an id of its own', async () => {
  server.use(
    http.put('*/api/field/inspections/:id', ({ params }) =>
      HttpResponse.json({ id: params.id }, { status: 201 }),
    ),
  )
  const sent = mockPhotos()
  const user = userEvent.setup()
  show()

  await user.upload(uploadInput(), [photo('a.jpg'), photo('b.jpg')])
  expect(screen.getByRole('button', { name: t('field.form.removePhoto', { number: 2 }) })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: t('field.form.save') }))

  await waitFor(() => expect(done).toHaveBeenCalled())
  expect(sent).toHaveLength(2)
  expect(new Set(sent.map((one) => one.path)).size).toBe(2)
  expect(sent[0].path.split('/')[0]).toBe(sent[1].path.split('/')[0])
})

test('a photo can be taken out before sending, and no more than six are kept', async () => {
  const user = userEvent.setup()
  show()

  await user.upload(uploadInput(), [1, 2, 3, 4, 5, 6, 7].map((n) => photo(`${n}.jpg`)))
  expect(screen.queryByRole('button', { name: t('field.form.addPhotos') })).toBeNull()
  await user.click(screen.getByRole('button', { name: t('field.form.removePhoto', { number: 1 }) }))

  expect(screen.getByRole('button', { name: t('field.form.addPhotos') })).toBeInTheDocument()
})

test('trying again after a photo failed sends the same ids and only what is missing', async () => {
  const inspections: string[] = []
  server.use(
    http.put('*/api/field/inspections/:id', ({ params }) => {
      inspections.push(String(params.id))
      return HttpResponse.json({ id: params.id }, { status: inspections.length === 1 ? 201 : 200 })
    }),
  )
  const sent = mockPhotos(201, 500, 201)
  const user = userEvent.setup()
  show()

  await user.upload(uploadInput(), [photo('a.jpg'), photo('b.jpg')])
  await user.click(screen.getByRole('button', { name: t('field.form.save') }))
  expect(await screen.findByText(t('field.form.photoFailed'))).toBeInTheDocument()
  expect(done).not.toHaveBeenCalled()

  await user.click(screen.getByRole('button', { name: t('field.form.retry') }))

  await waitFor(() => expect(done).toHaveBeenCalled())
  expect(inspections[0]).toBe(inspections[1])
  // The first photo arrived; the second is sent again under the same id.
  expect(sent.map((one) => one.path)).toEqual([sent[0].path, sent[1].path, sent[1].path])
})

test('an inspection that is refused shows why and can be sent again', async () => {
  server.use(
    http.put('*/api/field/inspections/:id', () =>
      HttpResponse.json({ error: { code: 'invalid_reference', message: '' } }, { status: 422 }),
    ),
  )
  const user = userEvent.setup()
  show()

  await user.type(screen.getByLabelText(t('field.form.note')), 'x')
  await user.click(screen.getByRole('button', { name: t('field.form.save') }))

  expect(await screen.findByText(t('errors.invalid_reference'))).toBeInTheDocument()
  expect(done).not.toHaveBeenCalled()
})

test('the position the phone says goes with the inspection, and can be taken back', async () => {
  mockPosition((found) =>
    found({ coords: { latitude: -31.5, longitude: -62.3, accuracy: 12.4 } } as GeolocationPosition),
  )
  const requests: unknown[] = []
  server.use(
    http.put('*/api/field/inspections/:id', async ({ request, params }) => {
      requests.push(await request.json())
      return HttpResponse.json({ id: params.id }, { status: 201 })
    }),
  )
  const user = userEvent.setup()
  show()

  await user.click(screen.getByRole('button', { name: t('field.form.usePosition') }))
  expect(await screen.findByText(t('field.form.positionTaken', { meters: 12 }))).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: t('field.form.removePosition') }))
  await user.click(screen.getByRole('button', { name: t('field.form.usePosition') }))
  await screen.findByText(t('field.form.positionTaken', { meters: 12 }))
  await user.type(screen.getByLabelText(t('field.form.note')), 'x')
  await user.click(screen.getByRole('button', { name: t('field.form.save') }))

  await waitFor(() => expect(done).toHaveBeenCalled())
  expect(requests[0]).toMatchObject({
    location: { type: 'Point', coordinates: [-62.3, -31.5] },
    accuracy_m: 12,
  })
})

test('a phone that does not say where it is does not stop the inspection', async () => {
  mockPosition((_found, failed) => failed({ code: 1 } as GeolocationPositionError))
  const user = userEvent.setup()
  show()

  await user.click(screen.getByRole('button', { name: t('field.form.usePosition') }))

  expect(await screen.findByText(t('field.form.positionDenied'))).toBeInTheDocument()
  expect(screen.getByRole('button', { name: t('field.form.save') })).toBeEnabled()
})

test('a browser without positions says so the same way', async () => {
  const user = userEvent.setup()
  show()

  await user.click(screen.getByRole('button', { name: t('field.form.usePosition') }))

  expect(await screen.findByText(t('field.form.positionDenied'))).toBeInTheDocument()
})

test('a correction says which inspection it corrects', async () => {
  const requests: unknown[] = []
  server.use(
    http.put('*/api/field/inspections/:id', async ({ request, params }) => {
      requests.push(await request.json())
      return HttpResponse.json({ id: params.id }, { status: 201 })
    }),
  )
  const user = userEvent.setup()
  show({ corrects: SEEN })

  await user.type(screen.getByLabelText(t('field.form.note')), 'Era el otro cordón')
  await user.click(screen.getByRole('button', { name: t('field.form.save') }))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0]).toMatchObject({ corrects_id: 'i-1' })
})
