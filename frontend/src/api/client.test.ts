import { http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { mockApi, mockApiError, server } from '../test/server'
import { api, ApiError, downloadUrl, saveFile, setSessionLostHandler } from './client'

afterEach(() => {
  setSessionLostHandler(null)
  vi.restoreAllMocks()
})

describe('api client', () => {
  it('returns the parsed JSON body', async () => {
    mockApi('get', '/health', { status: 'ok' })

    await expect(api('/health')).resolves.toEqual({ status: 'ok' })
  })

  it('throws ApiError with the server error code', async () => {
    mockApiError('post', '/auth/login', 401, 'invalid_credentials')

    const request = api('/auth/login', { method: 'POST', body: {} })

    await expect(request).rejects.toBeInstanceOf(ApiError)
    await expect(request).rejects.toMatchObject({ status: 401, code: 'invalid_credentials' })
  })

  it('sends the CSRF header on every request', async () => {
    const requests = mockApi('post', '/auth/logout', null, 204)

    await api('/auth/logout', { method: 'POST' })

    expect(requests[0].headers.get('x-requested-with')).toBe('gobernar360')
  })

  it('sends the body as JSON and skips empty query values', async () => {
    const requests = mockApi('post', '/things', { ok: true })

    await api('/things', { method: 'POST', body: { name: 'x' }, query: { a: 1, b: null, c: '' } })

    expect(requests[0].body).toEqual({ name: 'x' })
    expect(requests[0].headers.get('content-type')).toContain('application/json')
    expect(requests[0].url.search).toBe('?a=1')
  })

  it('sends a file as it is, with its own type', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => Response.json({}))
    const pdf = new File(['%PDF-'], 'a.pdf', { type: 'application/pdf' })
    const unknown = new Blob(['x'])

    await api('/file', { method: 'PUT', file: pdf })
    await api('/file', { method: 'PUT', file: unknown })

    const sent = fetchSpy.mock.calls.map(([, init]) => init as RequestInit)
    expect(sent.map((init) => init.body)).toEqual([pdf, unknown])
    expect(sent.map((init) => new Headers(init.headers).get('content-type'))).toEqual([
      'application/pdf',
      'application/octet-stream',
    ])
  })

  it('returns undefined for empty responses', async () => {
    mockApi('delete', '/things/1', null, 204)

    await expect(api('/things/1', { method: 'DELETE' })).resolves.toBeUndefined()
  })

  it('builds download urls with the given filters', () => {
    expect(downloadUrl('/export/projects.csv', { year: 2024, axis_id: null })).toBe(
      '/api/export/projects.csv?year=2024',
    )
  })

  it('asks with GET, sending the session cookie and no content type, by default', async () => {
    const requests = mockApi('get', '/health', { status: 'ok' })
    const fetchSpy = vi.spyOn(globalThis, 'fetch')

    await api('/health', { query: { flag: false, zero: 0 } })

    const [, init] = fetchSpy.mock.calls[0]
    expect(init).toMatchObject({ method: 'GET', credentials: 'include', body: undefined })
    expect(requests[0].headers.get('content-type')).toBeNull()
    expect(requests[0].url.search).toBe('?flag=false&zero=0')
  })

  it('says the server could not be reached when the request fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))

    await expect(api('/health')).rejects.toMatchObject({
      status: 0,
      code: 'network',
      message: 'Could not reach the server.',
    })
  })

  it('passes on the message and the details of a server error', async () => {
    const details = [{ field: 'name', message: 'required' }]
    mockApi('put', '/things/1', { error: { code: 'validation_error', message: 'Bad.', details } }, 422)

    await expect(api('/things/1', { method: 'PUT', body: {} })).rejects.toMatchObject({
      name: 'ApiError',
      status: 422,
      code: 'validation_error',
      message: 'Bad.',
      details,
    })
  })

  it('reports an error without a JSON body as generic, with the status text', async () => {
    server.use(
      http.get('*/api/broken', () => new HttpResponse('<html>oops</html>', { status: 502, statusText: 'Bad Gateway' })),
    )

    await expect(api('/broken')).rejects.toMatchObject({
      status: 502,
      code: 'generic',
      message: 'Bad Gateway',
      details: undefined,
    })
  })

  it('says the session was lost when any request outside sign-in answers 401', async () => {
    const lost = vi.fn()
    setSessionLostHandler(lost)
    mockApiError('get', '/projects', 401, 'not_authenticated')
    mockApiError('get', '/auth/me', 401, 'not_authenticated')
    mockApiError('get', '/secret', 403, 'forbidden')

    await expect(api('/auth/me')).rejects.toBeInstanceOf(ApiError)
    await expect(api('/secret')).rejects.toBeInstanceOf(ApiError)
    expect(lost).not.toHaveBeenCalled()
    await expect(api('/projects')).rejects.toMatchObject({ status: 401 })
    expect(lost).toHaveBeenCalledTimes(1)
  })

  it('builds download urls without filters', () => {
    expect(downloadUrl('/export/projects.csv')).toBe('/api/export/projects.csv')
  })
})

describe('api client failures', () => {
  it('reports an unreachable server as a network error', async () => {
    server.use(http.get('*/api/down', () => HttpResponse.error()))

    await expect(api('/down')).rejects.toMatchObject({ status: 0, code: 'network' })
  })

  it('falls back to a generic error when the body is not the usual error', async () => {
    server.use(
      http.get(
        '*/api/broken',
        () => new HttpResponse('<html>', { status: 502, statusText: 'Bad Gateway' }),
      ),
    )

    await expect(api('/broken')).rejects.toMatchObject({
      status: 502,
      code: 'generic',
      message: 'Bad Gateway',
    })
  })
})

describe('saving a file the API makes', () => {
  const saved: { name: string; href: string }[] = []

  function browser() {
    saved.length = 0
    const create = vi.fn((blob: Blob) => `blob:${blob.size}`)
    const revoke = vi.fn()
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke }))
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push({ name: this.download, href: this.href })
    })
    return revoke
  }
  afterEach(() => vi.unstubAllGlobals())

  const answer = (headers: Record<string, string>) =>
    server.use(
      http.post('*/api/export', () => new HttpResponse('12345', { headers })),
    )

  it('saves it under the name it comes with', async () => {
    const revoke = browser()
    answer({ 'Content-Disposition': 'attachment; filename="saira-2026-12-07.zip"' })

    await saveFile('/export', { method: 'POST' })

    expect(saved).toEqual([{ name: 'saira-2026-12-07.zip', href: 'blob:5' }])
    expect(revoke).toHaveBeenCalledWith('blob:5')
  })

  it('leaves the name to the browser when it comes without one', async () => {
    browser()
    answer({})

    await saveFile('/export', { method: 'POST' })

    expect(saved).toEqual([{ name: '', href: 'blob:5' }])
  })

  it('saves nothing when the API refuses', async () => {
    browser()
    mockApiError('post', '/export', 403, 'forbidden')

    await expect(saveFile('/export', { method: 'POST' })).rejects.toMatchObject({
      code: 'forbidden',
    })
    expect(saved).toEqual([])
  })
})
