import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import App from '../../App'
import { mapFrame } from '../../platform/geo/testData'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError, server } from '../../test/server'
import { API, CODE, FORM } from './testData'

const label = (key: string, options = {}) => t(`public.complaints.${key}`, options)
const SENT = { number: 12, code: CODE }

const photo = (name: string) => new File([name], name, { type: 'image/jpeg', lastModified: 1 })

/** Answer the photos in turn, and keep what was sent. */
function mockPhotos(...statuses: number[]) {
  const received: { code: string | null; body: string; type: string | null }[] = []
  server.use(
    http.post(`*/api${API}/tracking/photos`, async ({ request }) => {
      const status = statuses[received.length] ?? 201
      received.push({
        code: request.headers.get('X-Tracking-Code'),
        body: await request.text(),
        type: request.headers.get('Content-Type'),
      })
      return HttpResponse.json({ photos: received.length }, { status })
    }),
  )
  return received
}

async function open(form = FORM) {
  mockApi('get', API, form)
  // Nobody is signed in.
  renderApp(<App />, { me: null, route: '/p/noetinger/reclamos' })
  await screen.findByRole('heading', { name: label('title'), level: 1 })
  return userEvent.setup({ applyAccept: false })
}

const text = (key: string) => screen.getByRole('textbox', { name: label(key) })
const submit = () => screen.getByRole('button', { name: label('submit') })

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.selectOptions(screen.getByLabelText(label('type')), 'ty-2')
  await user.type(text('address'), 'San Martín 450')
}

/** The first time, the map may be drawn before it listens. */
async function touchMap() {
  const frame = await mapFrame(label('map'))
  await waitFor(() => {
    fireEvent.click(frame, { clientX: 200, clientY: 150 })
    expect(screen.getByText(label('marked'))).toBeInTheDocument()
  })
}

function mockPosition(answer: (found: PositionCallback, failed: PositionErrorCallback) => void) {
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { getCurrentPosition: answer },
  })
}

beforeEach(() => {
  vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined)
  URL.createObjectURL = vi.fn(() => 'blob:photo')
  URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
  vi.restoreAllMocks()
  delete (navigator as { geolocation?: unknown }).geolocation
})

it('says what the municipality wants said, and asks for no name', async () => {
  await open()

  expect(screen.getByText(/Los cortes de luz, a la cooperativa\./)).toBeInTheDocument()
  expect(screen.getByText(label('emergency'))).toBeInTheDocument()
  for (const field of ['contactName', 'contactEmail', 'contactPhone']) {
    expect(text(field)).not.toBeRequired()
  }
  expect(text('address')).toBeRequired()
  expect(screen.getByLabelText(label('type'))).toHaveValue('')
})

it('sends only what and where, and gives the code to follow it', async () => {
  const requests = mockApi('post', API, SENT, 201)
  const user = await open()
  await fill(user)

  await user.click(submit())

  const heading = await screen.findByRole('heading', { name: label('received', { number: 12 }) })
  await waitFor(() => expect(heading).toHaveFocus())
  expect(requests[0].body).toEqual({
    type_id: 'ty-2',
    address: 'San Martín 450',
    description: '',
    location: null,
    contact_name: '',
    contact_email: null,
    contact_phone: '',
    website: '',
  })
  expect(screen.getByText('K7M4P-2QX9R')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: label('follow') })).toHaveAttribute(
    'href',
    `/p/noetinger/reclamos/seguimiento#${CODE}`,
  )
})

it('sends the details, the photos one by one and how to be told', async () => {
  const requests = mockApi('post', API, SENT, 201)
  const photos = mockPhotos()
  const user = await open()
  await fill(user)
  await user.type(text('description'), 'No enciende')
  await user.type(text('contactName'), 'Lucía')
  await user.type(text('contactEmail'), ' lucia@example.test')
  await user.type(text('contactPhone'), '3472 15-1234')
  const input = document.querySelector<HTMLInputElement>('input[type=file]')!
  await user.upload(input, [photo('a.jpg'), photo('b.jpg'), photo('c.jpg'), photo('d.jpg')])

  // No more than the municipality keeps.
  expect(screen.getAllByRole('img')).toHaveLength(3)
  expect(screen.queryByRole('button', { name: label('addPhoto') })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: label('removePhoto', { number: 2 }) }))
  await user.click(submit())

  await screen.findByRole('heading', { name: label('received', { number: 12 }) })
  expect(requests[0].body).toMatchObject({
    description: 'No enciende',
    contact_name: 'Lucía',
    contact_email: 'lucia@example.test',
    contact_phone: '3472 15-1234',
  })
  // This browser (jsdom) cannot draw them again, so they go as they are.
  expect(photos).toEqual([
    { code: CODE, body: 'a.jpg', type: 'image/jpeg' },
    { code: CODE, body: 'c.jpg', type: 'image/jpeg' },
  ])
  expect(screen.queryByText(label('photosMissingBody'))).not.toBeInTheDocument()
})

it('does not add the same photo twice', async () => {
  const user = await open()
  const input = () => document.querySelector<HTMLInputElement>('input[type=file]')!
  await user.upload(input(), [photo('a.jpg')])
  await user.upload(input(), [photo('a.jpg'), photo('b.jpg')])
  expect(screen.getAllByRole('img')).toHaveLength(2)
})

it('a photo that fails does not lose the complaint, and can be tried again', async () => {
  mockApi('post', API, SENT, 201)
  const photos = mockPhotos(500, 201, 201)
  const user = await open()
  await fill(user)
  await user.upload(document.querySelector<HTMLInputElement>('input[type=file]')!, [
    photo('a.jpg'),
    photo('b.jpg'),
  ])
  await user.click(submit())

  expect(await screen.findByText(label('photosMissing', { count: 1 }))).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: label('retryPhotos') }))

  await waitFor(() =>
    expect(screen.queryByText(label('photosMissing', { count: 1 }))).not.toBeInTheDocument(),
  )
  expect(photos.map(({ body }) => body)).toEqual(['a.jpg', 'b.jpg', 'a.jpg'])
})

it('keeps what was written when it cannot be sent, and says why', async () => {
  mockApiError('post', API, 429, 'too_many_complaints')
  const user = await open()
  await fill(user)

  await user.click(submit())

  expect(await screen.findByText(t('errors.too_many_complaints'))).toBeInTheDocument()
  expect(text('address')).toHaveValue('San Martín 450')
  expect(submit()).toBeEnabled()
})

it('marks the place on the map, which opens only when asked for', async () => {
  const requests = mockApi('post', API, SENT, 201)
  const user = await open()
  await fill(user)
  expect(document.querySelector('.leaflet-container')).toBeNull()

  await user.click(screen.getByRole('button', { name: label('openMap') }))
  await touchMap()
  await user.click(submit())

  await screen.findByRole('heading', { name: label('received', { number: 12 }) })
  const { location } = requests[0].body as { location: { type: string; coordinates: number[] } }
  expect(location.type).toBe('Point')
  expect(location.coordinates[0]).toBeGreaterThan(-63)
  expect(location.coordinates[0]).toBeLessThan(-62)
})

it('a mark can be taken away', async () => {
  const user = await open()
  await user.click(screen.getByRole('button', { name: label('openMap') }))
  await touchMap()

  await user.click(await screen.findByRole('button', { name: label('removeMark') }))

  expect(screen.getByText(label('touchMap'))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('removeMark') })).not.toBeInTheDocument()
})

it('marks where the phone is', async () => {
  mockPosition((found) =>
    found({ coords: { longitude: -62.31000049, latitude: -32.365 } } as GeolocationPosition),
  )
  const requests = mockApi('post', API, SENT, 201)
  const user = await open()
  await fill(user)

  await user.click(screen.getByRole('button', { name: label('locate') }))
  expect(await screen.findByText(label('marked'))).toBeInTheDocument()
  await user.click(submit())

  await screen.findByRole('heading', { name: label('received', { number: 12 }) })
  expect(requests[0].body).toMatchObject({
    location: { type: 'Point', coordinates: [-62.31, -32.365] },
  })
})

it('says so when the phone does not tell where it is', async () => {
  mockPosition((_found, failed) => failed({} as GeolocationPositionError))
  const user = await open()
  await user.click(screen.getByRole('button', { name: label('locate') }))
  expect(await screen.findByText(label('locateFailed'))).toBeInTheDocument()
  expect(screen.getByText(label('touchMap'))).toBeInTheDocument()
})

it('copies and shares the code with its address', async () => {
  mockApi('post', API, SENT, 201)
  const user = await open()
  const share = vi.fn().mockRejectedValue(new Error('closed'))
  Object.assign(navigator, { share })
  await fill(user)
  await user.click(submit())

  await user.click(await screen.findByRole('button', { name: label('copy') }))
  expect(await screen.findByRole('button', { name: label('copied') })).toBeInTheDocument()
  const link = `${location.origin}/p/noetinger/reclamos/seguimiento#${CODE}`
  expect(await navigator.clipboard.readText()).toBe(`K7M4P-2QX9R\n${link}`)

  await user.click(screen.getByRole('button', { name: label('share') }))
  expect(share).toHaveBeenCalledWith({
    title: label('shareTitle', { number: 12 }),
    text: 'K7M4P-2QX9R',
    url: link,
  })
  delete (navigator as { share?: unknown }).share
})

it('another one starts empty, but for who sends it', async () => {
  mockApi('post', API, SENT, 201)
  const user = await open()
  await fill(user)
  await user.type(text('contactName'), 'Lucía')
  await user.click(submit())

  await user.click(await screen.findByRole('button', { name: label('another') }))

  expect(text('address')).toHaveValue('')
  expect(screen.getByLabelText(label('type'))).toHaveValue('')
  expect(text('contactName')).toHaveValue('Lucía')
})

it('a closed form still leads to those already sent', async () => {
  await open({ ...FORM, is_open: false, types: [], notice: '' })
  expect(screen.getByText(label('closed', { name: 'Noetinger' }))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: label('submit') })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: label('haveCode') })).toBeInTheDocument()
})

it('a municipality without a page has no form', async () => {
  mockApiError('get', API, 404, 'not_found')
  renderApp(<App />, { me: null, route: '/p/noetinger/reclamos' })
  expect(await screen.findByText(t('public.notFoundTitle'))).toBeInTheDocument()
})

it('says when the form could not be read', async () => {
  mockApiError('get', API, 500, 'boom')
  renderApp(<App />, { me: null, route: '/p/noetinger/reclamos' })
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('the public page leads to the form only while it is open', async () => {
  const site = {
    slug: 'noetinger',
    name: 'Noetinger',
    kind: 'municipality',
    small_count_threshold: 5,
    dashboards: [],
    indicators: [],
    contents: {},
    datasets: [],
    reports: [],
    catalog_datasets: 0,
  }
  mockApi('get', '/public/noetinger', site)
  mockApi('get', API, FORM)
  const view = renderApp(<App />, { me: null, route: '/p/noetinger' })
  const section = within(await screen.findByRole('region', { name: label('sectionTitle') }))
  expect(section.getByRole('link', { name: label('report') })).toHaveAttribute(
    'href',
    '/p/noetinger/reclamos',
  )
  expect(section.getByRole('link', { name: label('followOne') })).toBeInTheDocument()
  view.unmount()

  const asked = mockApi('get', API, { ...FORM, is_open: false })
  renderApp(<App />, { me: null, route: '/p/noetinger' })
  await screen.findByRole('heading', { name: 'Noetinger', level: 1 })
  await waitFor(() => expect(asked).toHaveLength(1))
  expect(screen.queryByRole('region', { name: label('sectionTitle') })).not.toBeInTheDocument()
})

// With CiDi

const SESSION = '/resident/noetinger/session'
const ANA = { slug: 'noetinger', name: 'Noetinger', level: 2, full_name: 'Ana Peralta' }
const cidi = (key: string, options = {}) => label(`cidi.${key}`, options)
const withName = () =>
  screen.findByRole('checkbox', { name: cidi('withName', { name: 'Ana Peralta' }) })

function openWith(session: object | null) {
  mockApi('get', '/cidi/residents/noetinger', { slug: 'noetinger', name: 'Noetinger' })
  if (session) mockApi('get', SESSION, session)
  else mockApiError('get', SESSION, 401, 'not_authenticated')
  return open()
}

it('says what signing in with CiDi is for, and comes back to the form', async () => {
  await openWith(null)
  expect(await screen.findByRole('link', { name: cidi('signIn') })).toHaveAttribute(
    'href',
    '/api/cidi/residents/noetinger/start?back_to=complaints',
  )
  expect(text('contactName')).toBeInTheDocument()
})

it('takes the name of whoever CiDi verified, and does not send one', async () => {
  const verified = mockApi('post', '/resident/noetinger/complaints', SENT, 201)
  const user = await openWith(ANA)
  expect(await withName()).toBeChecked()
  const name = screen.getByRole('textbox', { name: cidi('name') })
  expect(name).toHaveValue('Ana Peralta')
  expect(name).toHaveAttribute('readonly')
  await fill(user)
  await user.click(submit())
  await waitFor(() => expect(verified).toHaveLength(1))
  expect(verified[0].body).toMatchObject({ type_id: 'ty-2', address: 'San Martín 450' })
  expect(verified[0].body).not.toHaveProperty('contact_name')
})

it('goes without it when they would rather not say who they are', async () => {
  const anonymous = mockApi('post', API, SENT, 201)
  const user = await openWith(ANA)
  await user.click(await withName())
  expect(text('contactName')).toHaveValue('')
  await fill(user)
  await user.click(submit())
  await waitFor(() => expect(anonymous).toHaveLength(1))
  expect(anonymous[0].body).toMatchObject({ contact_name: '' })
})

it('tells whoever is not verified why it does not take their name', async () => {
  await openWith({ ...ANA, level: 1, full_name: '' })
  expect(await screen.findByText(cidi('notVerified'))).toBeInTheDocument()
  expect(text('contactName')).toBeInTheDocument()
})

it('keeps what was written when the session ended meanwhile', async () => {
  mockApiError('post', '/resident/noetinger/complaints', 401, 'not_authenticated')
  const user = await openWith(ANA)
  await withName()
  await fill(user)
  await user.click(submit())
  expect(await screen.findByText(cidi('ended'))).toBeInTheDocument()
  expect(text('address')).toHaveValue('San Martín 450')
  expect(text('contactName')).toHaveValue('')
  const anonymous = mockApi('post', API, SENT, 201)
  await user.click(submit())
  await waitFor(() => expect(anonymous).toHaveLength(1))
})
