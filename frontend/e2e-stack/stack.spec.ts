import { expect, type Page, test } from '@playwright/test'

// What only an installation has: HTTPS, its headers, its security policy and its own cookies. What
// the application does is tested in `e2e`. It needs the demo data (deploy/test-stack.sh loads it).

const PASSWORD = 'gobernar360-demo'
const ADMIN = 'admin@noetinger.test'

/** Everything the security policy stopped, and every error of the page. */
function watch(page: Page): string[] {
  const found: string[] = []
  page.on('console', (message) => {
    if (/Content Security Policy|Refused to/i.test(message.text())) found.push(message.text())
  })
  page.on('pageerror', (error) => found.push(error.message))
  return found
}

async function signIn(page: Page, email = ADMIN) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Contraseña').fill(PASSWORD)
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await expect(page.getByRole('heading', { name: 'Resumen general' })).toBeVisible()
}

test('every screen works under the security policy', async ({ page }) => {
  const found = watch(page)
  await signIn(page)
  const dashboards = (await (await page.request.get('/api/auth/me')).json()).dashboards as {
    key: string
  }[]
  expect(dashboards.length).toBeGreaterThan(7)

  const screens = [
    ...dashboards.map(({ key }) => `/d/${key}`),
    '/d/projects/map',
    '/d/social/load',
    '/commitments',
    '/admin/settings',
    '/admin/settings/maps',
    '/admin/reports',
    '/admin/publication',
    '/open-data',
    '/help',
    '/account',
    '/p/noetinger',
  ]
  for (const screen of screens) {
    await page.goto(screen)
    await expect(page.getByRole('heading').first(), screen).toBeVisible()
    await page.waitForLoadState('networkidle').catch(() => undefined)
    // The policy stopped nothing, images of the maps included, whether or not they can be reached.
    expect(found, screen).toEqual([])
  }
})

test('the image of a map can be downloaded', async ({ page }) => {
  const found = watch(page)
  await signIn(page)
  await page.goto('/d/maps')
  const download = page.waitForEvent('download')

  await page.getByRole('button', { name: 'Descargar imagen' }).click()

  expect((await download).suggestedFilename()).toMatch(/\.png$/)
  expect(found).toEqual([])
})

test('the session is only for this site, by HTTPS and out of reach of the page', async ({
  page,
  context,
}) => {
  await signIn(page)

  const session = (await context.cookies()).find(({ name }) => name === 'g360_session')!
  expect(session).toMatchObject({ httpOnly: true, secure: true, sameSite: 'Lax' })
  expect(await page.evaluate('document.cookie')).toBe('')
})

test('every answer has its headers, and plain HTTP goes to HTTPS', async ({ request, baseURL }) => {
  for (const path of ['/', '/api/health']) {
    const headers = (await request.get(path)).headers()
    expect(headers['strict-transport-security'], path).toContain('max-age=')
    expect(headers['content-security-policy'], path).toContain("frame-ancestors 'none'")
    expect(headers['x-content-type-options'], path).toBe('nosniff')
    expect(headers['server'], path).toBeUndefined()
  }
  expect((await request.get('/api/auth/me')).headers()['cache-control']).toBe('no-store')
  expect((await request.get('/api/health/ready')).status()).toBe(200)
  // It describes itself only in development.
  expect((await request.get('/api/docs')).status()).toBe(404)

  const plain = process.env.STACK_HTTP_URL ?? baseURL!.replace('https:', 'http:')
  const redirected = await request.get(plain, { maxRedirects: 0 })
  expect([301, 308]).toContain(redirected.status())
  expect(redirected.headers()['location']).toMatch(/^https:/)
})

test('who is asking is known through the proxy, and cannot be invented', async ({ request }) => {
  const attempt = (address: number) =>
    request.post('/api/auth/login', {
      headers: { 'X-Requested-With': 'gobernar360', 'X-Forwarded-For': `203.0.113.${address}` },
      data: { email: 'nadie@noetinger.test', password: 'una clave equivocada' },
    })

  const codes: number[] = []
  for (let address = 0; address < 11; address += 1) codes.push((await attempt(address)).status())

  expect(codes).toEqual([...Array<number>(10).fill(401), 429])
})

test('a body that is too large is refused before it reaches the application', async ({
  request,
}) => {
  const response = await request.post('/api/auth/login', {
    headers: { 'X-Requested-With': 'gobernar360' },
    data: Buffer.alloc(32 * 1024 * 1024),
  })

  expect(response.status()).toBe(413)
})
