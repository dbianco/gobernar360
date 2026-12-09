import { expect, type Page, test } from '@playwright/test'

import { goTo, login, tile } from './helpers.ts'

const MONTHS = [
  'Enero',
  'Febrero',
  'Marzo',
  'Abril',
  'Mayo',
  'Junio',
  'Julio',
  'Agosto',
  'Septiembre',
  'Octubre',
  'Noviembre',
  'Diciembre',
]
const THIS_MONTH = MONTHS[new Date().getMonth()]

const strip = (page: Page) => page.getByRole('region', { name: 'Estado mensual' })
async function openEnvironment(page: Page) {
  await goTo(page, 'Ambiental')
  await expect(strip(page)).toBeVisible()
}

test('admin changes this month and the overview shows it', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  // The demo leaves the current month of Ambiental in order.
  await expect(tile(page, 'Ambiental')).toContainText('En orden')
  await openEnvironment(page)

  await strip(page).getByRole('button', { name: `${THIS_MONTH}: En orden` }).click()
  await page.getByRole('menuitem', { name: 'Crítico' }).click()
  await expect(strip(page).getByRole('button', { name: `${THIS_MONTH}: Crítico` })).toBeVisible()

  await goTo(page, 'Resumen general')
  await expect(tile(page, 'Ambiental')).toContainText('Crítico')
})

test('viewer sees the lights but cannot change them', async ({ page }) => {
  await login(page, 'lectura@noetinger.test')
  await expect(tile(page, 'Proyectos')).toBeVisible()
  await openEnvironment(page)

  await expect(strip(page).getByRole('img', { name: `${THIS_MONTH}: Crítico` })).toBeVisible()
  // Nothing but the button of the month's numbers.
  await expect(strip(page).getByRole('button')).toHaveCount(1)
})

test('a member only sees the lights of the dashboards granted to them', async ({ page }) => {
  // An earlier spec gave this member the projects dashboard and nothing else.
  await login(page, 'sinacceso@noetinger.test')

  const lights = page.getByRole('region', { name: 'Estado de los tableros' })
  await expect(tile(page, 'Proyectos')).toBeVisible()
  await expect(lights.getByRole('link')).toHaveCount(1)
  const response = await page.request.get('/api/dashboards/environment/status?year=2025')
  expect(response.status()).toBe(403)
})

test('another municipality does not see these lights', async ({ page }) => {
  await login(page, 'admin@comuna-demo.test')

  await expect(tile(page, 'Ambiental')).toContainText('Sin estado')
})

test('a column header explains itself', async ({ page }) => {
  await login(page, 'lectura@noetinger.test')
  await openEnvironment(page)

  await page.getByRole('button', { name: 'Qué significa Subcategoría' }).first().hover()

  await expect(page.getByRole('tooltip')).toContainText('División de la categoría')
})

test('the theme and the size of the letters stay after reloading', async ({ page }) => {
  await login(page, 'lectura@noetinger.test')
  const root = page.locator('html')
  const heading = page.getByRole('heading', { name: 'Resumen general' })
  const height = async () => (await heading.boundingBox())!.height
  const before = await height()

  await page.getByRole('button', { name: 'Tamaño de letra' }).click()
  await page.getByRole('menuitemradio', { name: 'Muy grande' }).click()
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Pasar al tema oscuro' }).click()
  await page.reload()

  await expect.poll(height).toBeGreaterThan(before)
  await expect(root).toHaveAttribute('data-mantine-color-scheme', 'dark')
  await expect(page.getByRole('button', { name: 'Pasar al tema claro' })).toBeVisible()
})
