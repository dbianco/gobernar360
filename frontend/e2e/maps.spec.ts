import { readFile } from 'node:fs/promises'

import { expect, type Page, test } from '@playwright/test'

import { goTo, login, logout, openMaps, sidebar } from './helpers.ts'

// The API answers layers with the saved IDECOR samples (GOBERNAR360_IDECOR_MODE=fake), and
// the tests run offline: background tiles never arrive.
const TILES = /openstreetmap\.org\/|geotematico01\.conae\.gov\.ar/
test.beforeEach(({ page }) => page.route(TILES, (route) => route.abort()))

const VACANT = 'Tierra urbana vacante 2022'
// The first colour of the layers: the only layer chosen wears it.
const FIRST_COLOUR = '#2a78d6'
const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])

const map = (page: Page) => page.getByRole('region', { name: /^Mapa del municipio/ })

/** Turn a layer on from the searchable list and wait until it is drawn. */
async function chooseLayer(page: Page, typed: string, title: string) {
  await page.getByRole('textbox', { name: 'Qué mostrar en el mapa' }).fill(typed)
  await page.getByRole('option', { name: title }).click()
  await page.keyboard.press('Escape')
  await expectDrawn(page, title)
}

async function expectDrawn(page: Page, title: string) {
  await expect(page.getByRole('button', { name: `Quitar ${title}` })).toBeVisible()
  await expect(page.getByText(`${title}: trayendo la capa de IDECOR…`)).toHaveCount(0)
  await expect(map(page).locator(`path[stroke="${FIRST_COLOUR}"]`).first()).toBeAttached()
}

async function openLayersSettings(page: Page) {
  await goTo(page, 'Configuración')
  await page.getByRole('tab', { name: 'Capas' }).click()
  await expect(page.getByRole('heading', { name: 'Capas guardadas' })).toBeVisible()
}

test('the operator turns Mapas on for a municipality and its administrator finds it', async ({
  page,
}) => {
  await login(page, 'operador@gobernar360.test')
  await page.getByRole('link', { name: 'Configurar Comuna Demo' }).click()
  const dashboard = page.getByRole('checkbox', { name: 'Mapas' })
  await expect(dashboard).not.toBeChecked()
  await dashboard.click()
  await expect(dashboard).toBeChecked()
  await logout(page)

  await login(page, 'admin@comuna-demo.test')
  await openMaps(page)
  await expect(page.getByRole('textbox', { name: 'Qué mostrar en el mapa' })).toBeVisible()
  await logout(page)

  // Other specs count on what the demo gives the commune.
  await login(page, 'operador@gobernar360.test')
  await page.getByRole('link', { name: 'Configurar Comuna Demo' }).click()
  await page.getByRole('checkbox', { name: 'Mapas' }).click()
  await expect(page.getByRole('checkbox', { name: 'Mapas' })).not.toBeChecked()
})

test('a member draws a layer, keeps the view and shares it; who may not see it does not', async ({
  page,
}) => {
  // A long story: several people, one after another.
  test.slow()
  const name = `Baldíos e2e ${Date.now()}`
  await login(page, 'carga@noetinger.test')
  await openMaps(page)
  await chooseLayer(page, 'vacante', VACANT)
  await map(page).locator(`path[stroke="${FIRST_COLOUR}"]`).first().click({ force: true })
  await expect(page.locator('.leaflet-popup')).toContainText(VACANT)
  await expect(page.locator('.leaflet-popup')).toContainText('Fuente: IDECOR')

  // The capture downloads a PNG of the map.
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Descargar imagen' }).click()
  const picture = await download
  expect(picture.suggestedFilename()).toMatch(/^mapa-noetinger-\d{4}-\d{2}-\d{2}\.png$/)
  const bytes = await readFile(await picture.path())
  expect(bytes.subarray(0, 8).equals(PNG_SIGNATURE)).toBe(true)

  // Saved private, as views are by default.
  await page.getByRole('button', { name: 'Vistas guardadas' }).click()
  await page.getByRole('button', { name: 'Guardar vista' }).click()
  const form = page.getByRole('dialog', { name: 'Guardar vista' })
  await expect(form.getByRole('switch', { name: 'Compartir con el municipio' })).not.toBeChecked()
  await form.getByLabel('Nombre de la vista').fill(name)
  await form.getByRole('button', { name: 'Guardar', exact: true }).click()
  await expect(form).toBeHidden()
  await page.getByRole('button', { name: `Abrir ${name}` }).click()
  await expect(page).toHaveURL(/\/d\/maps\/v\/[\w-]+$/)
  const link = new URL(page.url()).pathname
  await expect(page.getByText(name, { exact: true })).toBeVisible()
  await expectDrawn(page, VACANT)
  await logout(page)

  // Another member's private view is not found, and says nothing of it.
  await login(page, 'lectura@noetinger.test')
  await page.goto(link)
  await expect(page.getByText('No se encontró la vista.', { exact: false })).toBeVisible()
  await expect(page.getByText(name)).toHaveCount(0)
  await logout(page)

  await login(page, 'carga@noetinger.test')
  await openMaps(page)
  await page.getByRole('button', { name: 'Vistas guardadas' }).click()
  const sharing = page.getByRole('switch', { name: `Compartir ${name} con el municipio` })
  await sharing.locator('xpath=..').click()
  await expect(sharing).toBeChecked()
  await logout(page)

  await login(page, 'lectura@noetinger.test')
  await page.goto(link)
  await expect(page.getByText(name, { exact: true })).toBeVisible()
  await expectDrawn(page, VACANT)
  await logout(page)

  // Without a grant on Mapas there is no menu entry and the link leads nowhere.
  await login(page, 'sinacceso@noetinger.test')
  await expect(sidebar(page).getByRole('link', { name: 'Mapas', includeHidden: true })).toHaveCount(0)
  await page.goto(link)
  await expect(page.getByText('No tenés acceso a este tablero')).toBeVisible()
  await expect(page.getByText(name)).toHaveCount(0)
  await logout(page)

  // The administrator sees the stored layer, deletes it, and the next open fetches it again.
  await login(page, 'admin@noetinger.test')
  await openLayersSettings(page)
  await expect(page.getByRole('row', { name: new RegExp(VACANT) })).toContainText('Lista')
  await page.getByRole('button', { name: `Borrar ${VACANT}` }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Eliminar' }).click()
  await expect(page.getByText('Todavía no hay capas guardadas.')).toBeVisible()

  await page.goto(link)
  await expect(page.getByText(name, { exact: true })).toBeVisible()
  await expectDrawn(page, VACANT)
  await openLayersSettings(page)
  await expect(page.getByRole('row', { name: new RegExp(VACANT) })).toContainText('Lista')
})
