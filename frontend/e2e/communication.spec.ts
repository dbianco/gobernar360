import path from 'node:path'

import { expect, test } from '@playwright/test'

import { goTo, login } from './helpers.ts'

const ACHIEVEMENT = 'Inauguración de la guardia nocturna'
const POST_URL = 'https://example.test/e2e/posts/guardia'
const FILES = path.resolve(import.meta.dirname, '../../backend/tests/imports/files')

test.describe.configure({ mode: 'serial' })

test('an editor loads a post, links an untold achievement and it leaves the pending list', async ({
  page,
}) => {
  test.slow()
  await login(page, 'carga@noetinger.test')
  await goTo(page, 'Comunicación')
  await page.getByRole('tab', { name: 'Logros' }).click()
  await page.getByRole('button', { name: 'Registrar un logro' }).click()
  const manual = page.getByRole('dialog')
  await manual.getByRole('textbox', { name: /^Qué se logró/ }).fill(ACHIEVEMENT)
  await manual.getByRole('button', { name: 'Guardar' }).click()
  const pending = page.getByRole('table', { name: 'Logros por contar' })
  await expect(pending.getByRole('row', { name: new RegExp(ACHIEVEMENT) })).toBeVisible()

  await page.getByRole('tab', { name: 'Publicaciones' }).click()
  await page.getByRole('button', { name: 'Cargar publicación' }).click()
  const form = page.getByRole('dialog')
  await form.getByRole('textbox', { name: /^Enlace/ }).fill(POST_URL)
  await form.getByRole('textbox', { name: /^De qué trata/ }).fill('La guardia atiende de noche')
  await form.getByRole('textbox', { name: 'Alcance' }).fill('1200')
  await form.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByRole('link', { name: 'Volver a las publicaciones' })).toBeVisible()

  await page.getByRole('checkbox', { name: new RegExp(ACHIEVEMENT) }).check()
  await page.getByRole('button', { name: 'Guardar logros' }).click()
  await expect(page.getByText('Logros guardados.')).toBeVisible()

  await page.getByRole('tab', { name: 'Logros' }).click()
  await expect(pending).toBeVisible()
  await expect(pending.getByRole('row', { name: new RegExp(ACHIEVEMENT) })).toHaveCount(0)
})

test('a file upload creates posts and shows them', async ({ page }) => {
  test.slow()
  await login(page, 'carga@noetinger.test')
  await goTo(page, 'Comunicación')
  await page.getByRole('tab', { name: 'Cargar archivos' }).click()
  const card = page.getByRole('region', { name: 'Publicaciones' })
  await card.locator('input[type=file]').setInputFiles(path.join(FILES, 'posts.csv'))
  await card.getByRole('button', { name: 'Revisar archivo de Publicaciones' }).click()
  await page.getByRole('button', { name: 'Cargar 2 filas' }).click()
  await expect(page.getByText('Listo: se cargó posts.csv.')).toBeVisible()

  await page.getByRole('tab', { name: 'Publicaciones' }).click()
  await page.getByRole('searchbox').fill('luminarias')
  await expect(page.getByRole('row', { name: /Entrega de luminarias/ })).toBeVisible()
})

test('a viewer sees the summary and no write buttons', async ({ page }) => {
  await login(page, 'lectura@noetinger.test')
  await goTo(page, 'Comunicación')
  await expect(page.getByRole('heading', { name: 'Publicaciones por semana' })).toBeVisible()
  await expect(page.getByRole('tab', { name: 'Cargar archivos' })).toHaveCount(0)
  await expect(page.getByRole('tab', { name: 'Parámetros' })).toHaveCount(0)
  await page.getByRole('tab', { name: 'Publicaciones' }).click()
  await expect(page.getByRole('table', { name: 'Publicaciones' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cargar publicación' })).toHaveCount(0)
  await page.getByRole('tab', { name: 'Logros' }).click()
  await expect(page.getByRole('button', { name: 'Registrar un logro' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Vincular a una publicación' })).toHaveCount(0)
})

test('the other municipality sees none of it', async ({ page }) => {
  await login(page, 'admin@comuna-demo.test')
  await goTo(page, 'Comunicación')
  await expect(page.getByText('Todavía no hay cuentas para seguir.')).toBeVisible()
  const posts = await page.request.get('/api/dashboards/communication/posts')
  expect((await posts.json()).total).toBe(0)
})
