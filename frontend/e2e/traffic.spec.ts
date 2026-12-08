import { expect, type Page, test } from '@playwright/test'

import { goTo, login } from './helpers.ts'

const WHERE = 'Alvear y Las Heras'
const RESERVED = 'Venía de la cancha'

async function open(page: Page, email: string, tab?: string) {
  await login(page, email)
  await goTo(page, 'Tránsito')
  if (tab) await page.getByRole('tab', { name: tab }).click()
}

test('an incident is recorded, placed on the map, and counted', async ({ page }) => {
  test.slow()
  // No background is needed: the tests run offline.
  await page.route(/tile\.openstreetmap\.org/, (route) => route.abort())
  await open(page, 'carga@noetinger.test')
  const total = page.getByRole('region', { name: 'Siniestros viales' }).locator('[data-indicator]').first()
  await expect(total).toContainText('Siniestros')
  const before = Number((await total.innerText()).match(/\d+/)![0])

  await page.getByRole('tab', { name: 'Siniestros' }).click()
  await page.getByRole('button', { name: 'Nuevo siniestro' }).click()
  const form = page.getByRole('dialog')
  await form.getByLabel('Qué pasó').selectOption({ label: 'Atropello' })
  await form.getByLabel('Personas heridas').fill('1')
  await form.getByLabel('Bicicleta').check()
  await form.getByLabel('Lugar').fill(WHERE)
  await form.getByLabel('Circunstancias').fill(RESERVED)
  await form.getByRole('button', { name: 'Guardar' }).click()

  // On to its page, where its place is marked.
  await expect(page.getByRole('heading', { name: /^Atropello · / })).toBeVisible()
  const location = page.getByRole('region', { name: 'Ubicación' })
  await location.getByRole('button', { name: 'Ubicar en el mapa' }).click()
  await location.getByRole('textbox', { name: 'Coordenadas' }).fill('-32.3661, -62.3105')
  await location.getByRole('button', { name: 'Guardar' }).click()
  await expect(location.getByText('Centro', { exact: true })).toBeVisible()

  await page.getByRole('tab', { name: 'Resumen' }).click()
  await expect(total).toContainText(String(before + 1))
})

test('a viewer sees how many by zone, and not where nor what was written', async ({ page }) => {
  await open(page, 'lectura@noetinger.test', 'Siniestros')
  await expect(page.getByRole('table', { name: 'Siniestros' })).toBeVisible()
  await expect(page.getByText('los ve quien carga')).toBeVisible()
  await expect(page.getByText(WHERE)).toHaveCount(0)
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('link', { name: 'Descargar siniestros' }).click(),
  ])
  const chunks: Buffer[] = []
  for await (const chunk of await download.createReadStream()) chunks.push(chunk as Buffer)
  const file = Buffer.concat(chunks).toString('utf-8')
  expect(file).toContain('run_over')
  expect(file).not.toMatch(/Alvear|cancha|latitude|-62\./)

  await page.getByRole('tab', { name: 'Mapa' }).click()
  await expect(page.getByText('Dónde fue cada siniestro es un dato reservado')).toBeVisible()
  await expect(page.getByRole('table').getByText('Reservado').first()).toBeVisible()
})

test('the fines of a month are typed where they are read', async ({ page }) => {
  await open(page, 'carga@noetinger.test', 'Multas')
  const cell = page.getByRole('textbox', { name: 'Alcoholemia positiva, Diciembre' })
  await cell.fill('7')
  await cell.blur()
  await expect(page.getByRole('row', { name: /^Total/ })).toBeVisible()
  await page.reload()
  await expect(cell).toHaveValue('7')
  await cell.fill('')
  await cell.blur()
  await page.reload()
  await expect(cell).toHaveValue('')
})
