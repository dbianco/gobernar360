import { http, HttpResponse, type JsonBodyType } from 'msw'
import { setupServer } from 'msw/node'

export const STANDARD_MAP = {
  background: {
    key: 'standard',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    max_zoom: 19,
    provider: null,
    tile_size: 256,
    zoom_offset: 0,
    cors: true,
  },
  api_key: null,
}
const NO_FIGURES = { values: {}, groups: [], suppressed: false }
const NO_BREAKDOWN = {
  boundaries_as_of: null,
  metrics: [],
  grouping: null,
  zones: [],
  outside: NO_FIGURES,
  unlocated: NO_FIGURES,
  total: NO_FIGURES,
  threshold: null,
}

export const NO_NOTICE_SETTINGS = {
  resident_notice_channel: 'email',
  cidi_ordinance: '',
  adhesion_state: 'not_requested',
  adhesion_date: null,
  adhesion_file: '',
  system_name: '',
  publication_url: '',
  contact: '',
  secrets: [],
  missing: ['adhesion', 'system_name', 'publication_url', 'contact'],
  cidi_available: true,
  secrets_available: true,
}

// Answers that many screens need; tests that care about them mock them themselves.
export const server = setupServer(
  // Every dashboard summary shows its status strip.
  http.get('*/api/dashboards/:key/status', () => HttpResponse.json([])),
  // ...with what was agreed about each month; records show what was agreed about them.
  http.get('*/api/subjects/:key/commitments', () => HttpResponse.json([])),
  http.get('*/api/subjects/:key/:kind/:ref/commitments', () => HttpResponse.json([])),
  // What can be linked to: the project form asks whether there is a budget to charge it to.
  http.get('*/api/subjects/kinds', () => HttpResponse.json([])),
  // The header asks what one owes and follows; pages offer the people of the municipality.
  http.get('*/api/field/visits', () => HttpResponse.json([])),
  http.get('*/api/notifications', () => HttpResponse.json({ mine: [], others: [], recent: [] })),
  http.get('*/api/members', () => HttpResponse.json([])),
  http.get('*/api/admin/left-commitments', () =>
    HttpResponse.json({ commitments: [], hidden: 0 }),
  ),
  // A record's page shows what was seen there.
  http.get('*/api/field/inspections', () => HttpResponse.json([])),
  // The sign-in page asks whether to offer single sign-on.
  http.get('*/api/auth/sso', () => HttpResponse.json({ enabled: false })),
  // ...or CiDi, which an account can be linked to.
  http.get('*/api/auth/cidi', () => HttpResponse.json({ enabled: false })),
  http.get('*/api/auth/cidi/link', () =>
    HttpResponse.json({ linked: false, linked_at: null, available: false }),
  ),
  http.get('*/api/cidi/residents/:slug', () =>
    HttpResponse.json({ error: { code: 'not_found', message: '' } }, { status: 404 }),
  ),
  // The menu offers the assistant only where the municipality turned it on.
  http.get('*/api/assistant/status', () => HttpResponse.json({ available: false })),
  // The operator's pages show the assistant's settings, for the installation and for each
  // municipality.
  http.get('*/api/platform/ai', () =>
    HttpResponse.json({
      token_loaded: false,
      model: 'claude-sonnet-5-5',
      regenerations_per_day: 3,
      messages_per_user_day: 30,
      messages_per_municipality_day: 300,
    }),
  ),
  http.get('*/api/platform/municipalities/:id/ai', () =>
    HttpResponse.json({
      allowed: true,
      regenerations_per_day: null,
      messages_per_user_day: null,
      messages_per_municipality_day: null,
      usage: { reports: 0, messages: 0, input_tokens: 0, output_tokens: 0 },
    }),
  ),
  // Several flows end on the home page.
  http.get('*/api/overview', () => HttpResponse.json([])),
  http.get('*/api/dashboards/:key/evolution', () => HttpResponse.json([])),
  http.get('*/api/dashboards/:key/evolution/months', ({ request }) =>
    HttpResponse.json({
      year: Number(new URL(request.url).searchParams.get('year')),
      indicators: [],
      months: [],
    }),
  ),
  http.get('*/api/dashboards/:key/targets', () => HttpResponse.json([])),
  http.get('*/api/overview/combined', () => HttpResponse.json([])),
  // Summaries, detail screens and the home page show the geographic layer: no zones, no
  // locations.
  http.get('*/api/map-background', () => HttpResponse.json(STANDARD_MAP)),
  http.get('*/api/geo/reference-layers', () => HttpResponse.json([])),
  http.get('*/api/zones', () => HttpResponse.json([])),
  http.get('*/api/admin/zones/overlaps', () => HttpResponse.json([])),
  // The maps dashboard: nothing in its catalogue, no backgrounds of its own.
  http.get('*/api/dashboards/maps/layers', () => HttpResponse.json([])),
  http.get('*/api/dashboards/maps/backgrounds', () => HttpResponse.json([])),
  http.get('*/api/dashboards/:key/geo/:record/zones', () => HttpResponse.json(NO_BREAKDOWN)),
  http.get('*/api/dashboards/:key/geo/:record/unzoned', () =>
    HttpResponse.json({ items: [], total: 0 }),
  ),
  http.get('*/api/dashboards/:key/geo/:record/:id/location', () =>
    HttpResponse.json({ location: null, kinds: ['Point'], zones: [] }),
  ),
  // A public page asks whether residents can complain from it.
  http.get('*/api/public/:slug/complaints', () =>
    HttpResponse.json({ error: { code: 'not_found', message: '' } }, { status: 404 }),
  ),
  // And which surveys they can answer.
  http.get('*/api/public/:slug/surveys', () => HttpResponse.json([])),
  // The first tab of Configuración says how residents are told things.
  http.get('*/settings/notices', () => HttpResponse.json(NO_NOTICE_SETTINGS)),
)

type Method = 'get' | 'post' | 'put' | 'patch' | 'delete'

export interface RecordedRequest {
  url: URL
  body: unknown
  headers: Headers
}

/**
 * Answer `method path` with a JSON body and record the requests received.
 * `path` is relative to /api, e.g. "/auth/me".
 */
export function mockApi(
  method: Method,
  path: string,
  body: JsonBodyType | ((request: RecordedRequest) => JsonBodyType) = null,
  status = 200,
): RecordedRequest[] {
  const requests: RecordedRequest[] = []
  server.use(
    http[method](`*/api${path}`, async ({ request }) => {
      const text = await request.text()
      const recorded = {
        url: new URL(request.url),
        body: text ? JSON.parse(text) : undefined,
        headers: request.headers,
      }
      requests.push(recorded)
      if (status === 204) return new HttpResponse(null, { status })
      return HttpResponse.json(typeof body === 'function' ? body(recorded) : body, { status })
    }),
  )
  return requests
}

export function mockApiError(method: Method, path: string, status: number, code: string) {
  return mockApi(method, path, { error: { code, message: `Server said ${code}` } }, status)
}
