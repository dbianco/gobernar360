import { expect, type Page, test } from '@playwright/test'

import { goTo, login } from './helpers.ts'

const TITLE = 'La plaza nueva'
const PHONE = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true }

test.describe.configure({ mode: 'serial' })

let address = ''

async function openSurvey(page: Page, title: string) {
  await goTo(page, 'Encuestas')
  await page.getByRole('tab', { name: 'Encuestas', exact: true }).click()
  await page.getByRole('link', { name: title, exact: true }).click()
  await expect(page.getByRole('heading', { name: title })).toBeVisible()
}

const confirm = (page: Page, action: string) =>
  page.getByRole('dialog').getByRole('button', { name: action }).click()

test('an employee writes a survey, which only an administrator opens', async ({ page }) => {
  await login(page, 'carga@noetinger.test')
  await goTo(page, 'Encuestas')
  await page.getByRole('tab', { name: 'Encuestas', exact: true }).click()
  await page.getByRole('link', { name: 'Nueva encuesta' }).click()
  await page.getByRole('textbox', { name: 'Título' }).fill(TITLE)
  const first = page.getByRole('region', { name: 'Pregunta 1' })
  await first.getByRole('textbox', { name: 'Qué se pregunta' }).fill('¿Cómo quedó la plaza?')
  await first.getByLabel('Qué servicio mide').selectOption({ label: 'Plazas y espacios verdes' })
  await page.getByRole('button', { name: 'Agregar pregunta' }).click()
  const second = page.getByRole('region', { name: 'Pregunta 2' })
  await second.getByRole('textbox', { name: 'Qué se pregunta' }).fill('¿Qué le falta?')
  await second.getByText('Elegir una opción').click()
  await second.getByRole('textbox', { name: 'Opción 1' }).fill('Sombra')
  await second.getByRole('textbox', { name: 'Opción 2' }).fill('Juegos')
  await page.getByRole('button', { name: 'Guardar borrador' }).click()

  await expect(page.getByRole('heading', { name: TITLE })).toBeVisible()
  await expect(page.getByText('la abre quien administra el tablero')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Abrir la encuesta' })).toHaveCount(0)
})

test('the administrator opens it and gets its address and its QR code', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await openSurvey(page, TITLE)
  await page.getByRole('button', { name: 'Abrir la encuesta' }).click()
  await confirm(page, 'Abrir la encuesta')

  await expect(page.getByRole('img', { name: 'Código QR de la dirección' })).toBeVisible()
  address = (await page.getByRole('link', { name: /\/encuestas\// }).getAttribute('href')) ?? ''
  expect(address).toMatch(/^\/p\/noetinger\/encuestas\/[a-z2-9]{8}$/)
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Descargar el QR' }).click()
  expect((await download).suggestedFilename()).toBe('qr-encuesta.png')
  await expect(page.getByText('cuando haya por lo menos 5 respuestas')).toBeVisible()
})

test('a resident answers from a phone, once', async ({ browser }) => {
  const context = await browser.newContext(PHONE)
  const page = await context.newPage()
  await page.goto('/p/noetinger')
  await page.getByRole('link', { name: TITLE }).tap()
  await expect(page.getByText('Contestaste 0 de 2.')).toBeVisible()
  await page.getByText('Muy bien').tap()
  await page.getByText('Sombra').tap()
  await expect(page.getByText('Contestaste 2 de 2.')).toBeVisible()
  expect(
    await page.evaluate<boolean>('document.documentElement.scrollWidth <= window.innerWidth'),
  ).toBe(true)
  await page.getByRole('button', { name: 'Enviar respuestas' }).tap()
  await expect(page.getByRole('heading', { name: '¡Gracias por contestar!' })).toBeVisible()

  await page.reload()
  await expect(page.getByRole('heading', { name: 'Ya contestaste esta encuesta' })).toBeVisible()
  // And if the browser forgot the mark but not its number, the server remembers.
  await page.evaluate(
    `Object.keys(localStorage).filter((k) => k.startsWith('g360.survey.')).forEach((k) => localStorage.removeItem(k))`,
  )
  await page.reload()
  await page.getByText('Muy mal').tap()
  await page.getByRole('button', { name: 'Enviar respuestas' }).tap()
  await expect(page.getByRole('heading', { name: 'Ya contestaste esta encuesta' })).toBeVisible()
  await context.close()
})

test('the results show when enough residents answered', async ({ browser, page }) => {
  for (let number = 0; number < 4; number++) {
    const context = await browser.newContext(PHONE)
    const phone = await context.newPage()
    await phone.goto(address)
    await phone.getByText(number === 0 ? 'Muy mal' : 'Bien', { exact: true }).tap()
    await phone.getByRole('button', { name: 'Enviar respuestas' }).tap()
    await expect(phone.getByRole('heading', { name: '¡Gracias por contestar!' })).toBeVisible()
    await context.close()
  }

  await login(page, 'lectura@noetinger.test')
  await openSurvey(page, TITLE)
  await expect(page.getByText('La contestaron 5 personas.', { exact: false })).toBeVisible()
  await expect(page.getByText('80 %', { exact: true })).toBeVisible()
  await expect(page.getByText('Bien o muy bien, de 5 respuestas')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cerrar la encuesta' })).toHaveCount(0)
})

test('zones with few answers are hidden also from who administers', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await openSurvey(page, '¿Cómo está tu barrio?')
  const zones = page.getByRole('table', { name: 'Conformes por zona' })
  await expect(zones.getByRole('row', { name: /Centro/ })).not.toContainText('Reservado')
  await expect(zones.getByText('Reservado').first()).toBeVisible()
})

test('once closed nobody answers it, and it can be repeated', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await openSurvey(page, TITLE)
  await page.getByRole('button', { name: 'Cerrar la encuesta' }).click()
  await confirm(page, 'Cerrar la encuesta')
  await expect(page.getByText('Cerrada', { exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Hacer una copia' }).click()
  await expect(page.getByText('Borrador', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Eliminar' }).click()
  await confirm(page, 'Eliminar')
  await expect(page.getByRole('link', { name: TITLE, exact: true })).toHaveCount(1)

  await page.goto(address)
  await expect(page.getByRole('heading', { name: 'Esta encuesta no está abierta' })).toBeVisible()
})

test('the other municipality sees none of them', async ({ page }) => {
  await login(page, 'admin@comuna-demo.test')
  await goTo(page, 'Encuestas')
  await page.getByRole('tab', { name: 'Encuestas', exact: true }).click()
  await expect(page.getByText('Todavía no hay encuestas.')).toBeVisible()
})
