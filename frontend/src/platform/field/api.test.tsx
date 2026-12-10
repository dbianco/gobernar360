import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'

import { mockApi, server } from '../../test/server'
import { directionsUrl, photoUrl, sendInspection, sendPhoto } from './api'

test('a visit is shown on the phones maps by its latitude and longitude', () => {
  expect(directionsUrl([-31.5, -62.3])).toBe(
    'https://www.google.com/maps/dir/?api=1&destination=-31.5,-62.3',
  )
})

test('an inspection goes to its own id, which is not part of the body', async () => {
  const sent = mockApi('put', '/field/inspections/i-9', { id: 'i-9' })
  await sendInspection({
    id: 'i-9',
    subject: { dashboard_key: 'projects', kind: 'project', ref: 'pr-1' },
    visit_id: null,
    note: 'x',
    recorded_at: '2026-03-10T14:00:00Z',
    location: null,
    accuracy_m: null,
    corrects_id: null,
  })

  expect(sent).toHaveLength(1)
  expect(sent[0].body).not.toHaveProperty('id')
  expect(sent[0].body).toMatchObject({ note: 'x', recorded_at: '2026-03-10T14:00:00Z' })
})

test('a photo goes as it is, under its own id', async () => {
  const sent: { type: string | null; size: number }[] = []
  // Not mockApi: what goes is an image, not JSON.
  server.use(
    http.put('*/api/field/inspections/i-9/photos/p-9', async ({ request }) => {
      sent.push({
        type: request.headers.get('content-type'),
        size: (await request.arrayBuffer()).byteLength,
      })
      return new HttpResponse(null, { status: 201 })
    }),
  )
  await sendPhoto('i-9', 'p-9', new Blob(['jpeg'], { type: 'image/jpeg' }))

  expect(sent).toEqual([{ type: 'image/jpeg', size: 4 }])
})

test('a photo is read from its address', () => {
  expect(photoUrl('i-9', 'p-9')).toBe('/api/field/inspections/i-9/photos/p-9')
})
