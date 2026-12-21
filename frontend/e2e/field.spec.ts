import { expect, type Page, test } from '@playwright/test'

import { accountMenu, choosePerson, goTo, login, logout } from './helpers.ts'

const PROJECT = 'Pavimentación de la calle San Martín'
const TO_LOOK_AT = 'Revisar la señalización (e2e)'
const SEEN = 'Señalización pintada, falta el cartel (e2e)'

// One story: each step needs the one before.
test.describe.configure({ mode: 'serial' })

/** A small photo, made by the browser itself. The page code is a string: this project's e2e types have no DOM. */
const PHOTO_SCRIPT = `(() => {
  const canvas = document.createElement('canvas')
  canvas.width = 64
  canvas.height = 48
  const context = canvas.getContext('2d')
  context.fillStyle = '#c33'
  context.fillRect(0, 0, 64, 48)
  return canvas.toDataURL('image/jpeg').split(',')[1]
})()`

async function aPhoto(page: Page) {
  const base64 = await page.evaluate<string>(PHOTO_SCRIPT)
  return { name: 'cartel.jpg', mimeType: 'image/jpeg', buffer: Buffer.from(base64, 'base64') }
}

test('an editor sees what was inspected and gives a visit', async ({ page }) => {
  await login(page, 'carga@noetinger.test')
  await goTo(page, 'Proyectos')
  await page.getByRole('tab', { name: 'Proyectos' }).click()
  await page.getByRole('link', { name: PROJECT }).click()

  const panel = page.getByRole('region', { name: 'Inspecciones' })
  await expect(panel.getByText(/La calzada está terminada/)).toBeVisible()
  await expect(panel.getByRole('img')).toHaveCount(1)

  await panel.getByRole('button', { name: 'Dar visita' }).click()
  const form = page.getByRole('dialog', { name: 'Dar una visita' })
  await choosePerson(page, form.getByRole('combobox', { name: 'A quién' }), 'Leo', 'Leo Lectura')
  await form.getByLabel('Qué mirar').fill(TO_LOOK_AT)
  await form.getByRole('button', { name: 'Dar visita' }).click()
  await expect(form).toBeHidden()
})

test('on a phone, the visit is inspected with a photo and shows once in the record', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 800 })
  await login(page, 'lectura@noetinger.test')
  await page.goto('/visits')

  const visit = page.getByRole('article').filter({ hasText: TO_LOOK_AT })
  await expect(visit).toBeVisible()
  await visit.getByRole('button', { name: 'Inspeccionar' }).click()
  const form = page.getByRole('dialog', { name: 'Inspección' })
  await form.getByLabel('Qué se vio').fill(SEEN)
  await form.locator('input[type=file]').setInputFiles(await aPhoto(page))
  await form.getByRole('button', { name: 'Guardar inspección' }).click()
  await expect(form).toBeHidden()

  // It is done: it goes to the ones made.
  await expect(page.getByRole('heading', { name: 'Hechas' })).toBeVisible()
  await expect(
    page.getByRole('article').filter({ hasText: TO_LOOK_AT }).getByRole('button'),
  ).toHaveCount(0)

  await page.getByRole('link', { name: PROJECT }).first().click()
  const panel = page.getByRole('region', { name: 'Inspecciones' })
  await expect(panel.getByText(SEEN)).toHaveCount(1)
  await expect(panel.getByRole('article').filter({ hasText: SEEN }).getByRole('img')).toHaveCount(1)
})

test('somebody who was not given anything has an empty list', async ({ page }) => {
  await login(page, 'sinacceso@noetinger.test')
  await page.getByRole('link', { name: /^Pendientes:/ }).click()
  await page.getByRole('tab', { name: 'Visitas' }).click()

  await expect(page.getByText('No tenés visitas pendientes.')).toBeVisible()
  await logout(page)
  await expect(accountMenu(page)).toHaveCount(0)
})
