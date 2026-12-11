/** Thin wrapper over fetch for the gobernar360 API. */

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details?: { field: string; message: string }[]

  constructor(status: number, code: string, message: string, details?: ApiError['details']) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

export type Query = Record<string, string | number | boolean | null | undefined>

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  /** Sent as it is, instead of a JSON body. */
  file?: Blob
  query?: Query
  headers?: Record<string, string>
  /** Cancels the request, e.g. when the map moved on before it was answered. */
  signal?: AbortSignal
}

function withQuery(path: string, query?: Query): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined && value !== '') params.set(key, String(value))
  }
  const search = params.toString()
  return `/api${path}${search ? `?${search}` : ''}`
}

/** URL for a plain link or download, e.g. a CSV export. */
export function downloadUrl(path: string, query?: Query): string {
  return withQuery(path, query)
}

let onSessionLost: (() => void) | null = null
let onMunicipalitySuspended: (() => void) | null = null

/** Register what to do when the API says the session is no longer valid. */
export function setSessionLostHandler(handler: (() => void) | null) {
  onSessionLost = handler
}

/** Register what to do when the API says the active municipality was suspended. */
export function setMunicipalitySuspendedHandler(handler: (() => void) | null) {
  onMunicipalitySuspended = handler
}

/** Ask the API for something and fail with an `ApiError` unless it went well. */
async function send(path: string, options: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = {
    // The API rejects unsafe requests without this header (CSRF protection).
    'X-Requested-With': 'gobernar360',
    ...options.headers,
  }
  if (options.file) headers['Content-Type'] = options.file.type || 'application/octet-stream'
  else if (options.body !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(new URL(withQuery(path, options.query), window.location.origin), {
      method: options.method ?? 'GET',
      credentials: 'include',
      headers,
      body:
        options.file ?? (options.body === undefined ? undefined : JSON.stringify(options.body)),
      signal: options.signal,
    })
  } catch {
    throw new ApiError(0, 'network', 'Could not reach the server.')
  }

  if (response.ok) return response
  const payload = await response.json().catch(() => null)
  const error = payload?.error
  // Sign-in and profile checks answer 401 as part of normal use, and a resident has a session of
  // their own; anything else lost its session.
  if (response.status === 401 && !/^\/(auth|resident)\//.test(path)) onSessionLost?.()
  // The operator suspended the municipality while the user was working in it.
  if (error?.code === 'municipality_suspended') onMunicipalitySuspended?.()
  throw new ApiError(
    response.status,
    error?.code ?? 'generic',
    error?.message ?? response.statusText,
    error?.details,
  )
}

export async function api<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await send(path, options)
  if (response.status === 204) return undefined as T
  return (await response.json().catch(() => null)) as T
}

/**
 * Show what the API answers in a tab of its own, for a document that is made on request and
 * only to be looked at. The tab opens first, in the click, or the browser takes it for a popup.
 */
export async function openFile(path: string, options: RequestOptions = {}): Promise<void> {
  const tab = window.open('', '_blank')
  try {
    const response = await send(path, options)
    const url = URL.createObjectURL(await response.blob())
    if (tab) tab.location.href = url
    else window.location.assign(url)
    // The tab has read it by then.
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (error) {
    tab?.close()
    throw error
  }
}

/**
 * Save what the API answers as a file, under the name it gives. For what is made on request;
 * a file that is just read is a plain link (`downloadUrl`).
 */
export async function saveFile(path: string, options: RequestOptions = {}): Promise<void> {
  const response = await send(path, options)
  const named = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') ?? '')
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = named?.[1] ?? ''
  link.click()
  URL.revokeObjectURL(url)
}
