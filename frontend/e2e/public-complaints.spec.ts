import { expect, type Page, test } from '@playwright/test'

import { allowCidi, beAtCidi, goTo, login, theEmailTo } from './helpers.ts'

const FORM = '/p/noetinger/reclamos'
// As wide as a phone, touched with a finger and somewhere in Noetinger.
const PHONE = {
  viewport: { width: 390, height: 844 },
  hasTouch: true,
  isMobile: true,
  geolocation: { latitude: -32.3655, longitude: -62.3105 },
  permissions: ['geolocation'],
}
const ADDRESS = 'Frente a la escuela, Mitre 321'
const NOTE = 'NOTA-INTERNA-4417'

test.describe.configure({ mode: 'serial' })

let code = ''
let number = ''
let contact = ''
const started = new Date()

const fits = (page: Page) =>
  page.evaluate<boolean>('document.documentElement.scrollWidth <= window.innerWidth')

async function move(page: Page, action: string, message: string) {
  await page
    .getByRole('region', { name: 'Acciones' })
    .getByRole('button', { name: action })
    .click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('textbox', { name: 'Nota' }).fill(NOTE)
  await dialog.getByRole('textbox', { name: 'Mensaje para el vecino' }).fill(message)
  await dialog.getByRole('button', { name: action }).click()
  await expect(dialog).toBeHidden()
}

async function openFromTheWeb(page: Page) {
  await goTo(page, 'Reclamos')
  await page.getByRole('tab', { name: 'Reclamos', exact: true }).click()
  await page.getByLabel('Origen').selectOption({ label: 'Página web' })
  const row = page.getByRole('row', { name: new RegExp(ADDRESS) })
  await expect(row.getByText('Web', { exact: true })).toBeVisible()
  await row.getByRole('link', { name: `Abrir reclamo ${number}` }).click()
  await expect(page.getByRole('heading', { name: `Reclamo N.º ${number}` })).toBeVisible()
}

test('once the operator enables Reclamos, the public page takes complaints', async ({ page }) => {
  await login(page, 'operador@gobernar360.test')
  await page.getByRole('link', { name: 'Configurar Noetinger' }).click()
  // Another spec may have enabled it before.
  const dashboard = page.getByRole('checkbox', { name: 'Reclamos' })
  await expect(dashboard).toBeVisible()
  if (!(await dashboard.isChecked())) await dashboard.click()
  await expect(dashboard).toBeChecked()
})

test('a resident reports a problem from a phone, without an account', async ({ browser }) => {
  const context = await browser.newContext(PHONE)
  const page = await context.newPage()
  contact = `vecina-${Date.now()}@example.test`
  await page.goto('/p/noetinger')
  await page.getByRole('link', { name: 'Informar un problema' }).tap()

  await page.getByLabel('Tipo de problema').selectOption({ label: 'Luminaria apagada' })
  await page.getByRole('textbox', { name: 'Detalles' }).fill('No enciende desde el martes')
  await page.locator('input[type=file]').setInputFiles('public/apple-touch-icon.png')
  await expect(page.getByRole('img', { name: 'Foto 1' })).toBeVisible()
  await page.getByRole('textbox', { name: 'Dirección o referencia' }).fill(ADDRESS)
  await page.getByRole('button', { name: 'Usar mi ubicación' }).tap()
  await expect(page.getByText('Lugar marcado')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Mapa para marcar el lugar' })).toBeVisible()
  await page.getByRole('textbox', { name: 'Correo' }).fill(contact)
  expect(await fits(page)).toBe(true)
  await page.getByRole('button', { name: 'Enviar' }).tap()

  const heading = page.getByRole('heading', { name: /Recibimos tu reclamo N\.º \d+/ })
  await expect(heading).toBeVisible()
  number = (await heading.innerText()).replace(/\D/g, '')
  code = (await page.locator('[data-code]').innerText()).trim()
  expect(code).toMatch(/^[A-Z2-9]{5}-[A-Z2-9]{5}$/)
  await expect(page.getByText('No se pudo enviar', { exact: false })).toHaveCount(0)
  expect(await fits(page)).toBe(true)

  await page.getByRole('link', { name: 'Ver cómo va', exact: true }).tap()
  const progress = page.getByRole('region', { name: 'Cómo va el reclamo' })
  await expect(progress.getByRole('heading', { name: `Reclamo N.º ${number}` })).toBeVisible()
  await expect(progress.getByText('Con 1 foto.')).toBeVisible()
  await context.close()
})

test('the employees find it, see where it is and its photo, and answer', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await openFromTheWeb(page)

  await expect(page.getByText(contact)).toBeVisible()
  // By the trigger, from the point the phone gave.
  const place = page.getByRole('region', { name: 'Ubicación' })
  await expect(place.getByText('Centro', { exact: true }).first()).toBeVisible()
  await page.getByRole('button', { name: 'Ver Foto 1 en grande' }).click()
  const photo = page.getByRole('dialog').getByRole('img', { name: 'Foto 1' })
  await expect
    .poll(() => photo.evaluate((image) => (image as unknown as { naturalWidth: number }).naturalWidth))
    .toBeGreaterThan(0)
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toBeHidden()

  await move(page, 'Asignar al área', '')
  await move(page, 'Marcar como resuelto', 'Cambiamos la lámpara. ¡Gracias por avisar!')
  await expect(page.getByText('Al vecino: Cambiamos la lámpara.', { exact: false })).toBeVisible()
})

test('the resident sees the answer with the code, and nothing else', async ({ browser, page }) => {
  const context = await browser.newContext(PHONE)
  const phone = await context.newPage()
  const answers: string[] = []
  phone.on('response', async (response) => {
    if (response.url().includes('/api/public/')) answers.push(await response.text())
  })
  await phone.goto(`${FORM}/seguimiento`)
  // As somebody copies it from a paper.
  await phone
    .getByRole('textbox', { name: 'Código de seguimiento' })
    .fill(code.toLowerCase().replace('-', ' '))
  await phone.getByRole('button', { name: 'Ver', exact: true }).tap()

  const progress = phone.getByRole('region', { name: 'Cómo va el reclamo' })
  await expect(progress.getByText('El municipio lo dio por resuelto.')).toBeVisible()
  await expect(progress.getByText('Cambiamos la lámpara. ¡Gracias por avisar!')).toBeVisible()
  expect(await fits(phone)).toBe(true)
  const told = answers.join()
  expect(told).toContain('Cambiamos la lámpara')
  for (const secret of [NOTE, contact, ADDRESS, 'Ana Administradora']) {
    expect(told).not.toContain(secret)
  }

  await phone.getByRole('textbox', { name: 'Código de seguimiento' }).fill('AAAAA-AAAAA')
  await phone.getByRole('button', { name: 'Ver', exact: true }).tap()
  await expect(phone.getByText('No encontramos un reclamo con ese código.')).toBeVisible()
  await context.close()

  const email = await theEmailTo(page.request, contact, started)
  expect(email.subject).toBe(`Tu reclamo ${number} fue resuelto`)
  expect(email.text).toContain('Cambiamos la lámpara')
  expect(email.text + email.html).not.toContain(NOTE)
})

test('the complaint of a resident whom CiDi verified takes their name', async ({ page }) => {
  test.slow()
  await allowCidi(page, false, true)
  await page.goto(FORM)
  await page.getByRole('link', { name: 'Ingresar con CiDi' }).click()
  await beAtCidi(page, 'Vecina de Prueba')
  // Back to the form.
  await expect(page.getByLabel('Enviar a nombre de Vecina de Prueba')).toBeChecked()
  await expect(page.getByRole('textbox', { name: 'Nombre', exact: true })).toHaveValue('Vecina de Prueba')
  await page.getByLabel('Tipo de problema').selectOption({ label: 'Luminaria apagada' })
  await page.getByRole('textbox', { name: 'Dirección o referencia' }).fill('Colón 77')
  await page.getByRole('button', { name: 'Enviar' }).click()
  await expect(page.getByRole('heading', { name: /recib/i }).first()).toBeVisible()

  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Reclamos')
  await page.getByRole('tab', { name: 'Reclamos', exact: true }).click()
  await page.getByRole('row', { name: /Colón 77/ }).getByRole('link').first().click()
  await expect(page.getByText('CiDi verificó su nombre.', { exact: false })).toBeVisible()
  await expect(page.getByText('Vecina de Prueba')).toBeVisible()
  await allowCidi(page, false, false)
})

test('the administrator closes the form, and those already sent are still followed', async ({
  page,
}) => {
  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Reclamos')
  await page.getByRole('tab', { name: 'Parámetros' }).click()
  const open = page.getByRole('switch', { name: 'Recibir reclamos desde la página web' })
  const save = page.locator('form').filter({ has: open }).getByRole('button', { name: 'Guardar' })
  const qr = page.getByRole('img', { name: 'Código QR de la dirección' })
  await expect(qr).toBeVisible()
  await open.click()
  await save.click()
  await expect(qr).toBeHidden()

  await page.goto(FORM)
  await expect(page.getByText('no está recibiendo reclamos por esta página')).toBeVisible()
  await page.goto(`${FORM}/seguimiento#${code}`)
  await expect(page.getByRole('heading', { name: `Reclamo N.º ${number}` })).toBeVisible()
  await page.goto('/p/noetinger')
  await expect(page.getByRole('heading', { name: 'Noetinger', level: 1 })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Informar un problema' })).toHaveCount(0)
})
