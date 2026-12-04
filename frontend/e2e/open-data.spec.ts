import path from 'node:path'

import { expect, type Page, test } from '@playwright/test'

import { backendCommand, login, logout, sidebar } from './helpers.ts'

const SAMPLES = path.resolve(import.meta.dirname, '../../docs/idecor/samples')
const HISTORY = 'Indicadores de gestión por mes'
const SCHOOLS = 'Establecimientos educativos'

const dataset = (page: Page, title: string) =>
  page.getByRole('switch', { name: `Mostrar ${title} en el portal público` })

const openData = (page: Page) =>
  sidebar(page).getByRole('link', { name: 'Datos abiertos' }).click()

const upload = (page: Page, name: string, text: string) =>
  page.locator('input[type="file"]').setInputFiles({
    name,
    mimeType: 'text/csv',
    // As Excel saves it in Argentina.
    buffer: Buffer.from(text, 'latin1'),
  })

/** The switches are drawn by their labels. */
async function choose(page: Page, title: string, published: boolean) {
  await dataset(page, title).locator('xpath=..').click()
  await expect(dataset(page, title)).toBeChecked({ checked: published })
}

async function chooseIndicator(page: Page, name: string, published: boolean) {
  await sidebar(page).getByRole('link', { name: 'Página pública' }).click()
  const box = page.getByRole('checkbox', { name: `Publicar ${name}` })
  await box.click()
  await expect(box).toBeChecked({ checked: published })
  await openData(page)
}

test('the datasets chosen are downloaded by anyone and harvested as a catalogue', async ({
  page,
  browser,
}) => {
  backendCommand('import-idecor', 'noetinger', '--layers', 'schools', '--from-dir', SAMPLES)
  await login(page, 'admin@noetinger.test')
  await openData(page)
  const visitor = await (await browser.newContext()).newPage()
  expect((await visitor.request.get('/api/public/noetinger/data.json')).status()).toBe(404)

  // Nothing can be chosen before saying who publishes it.
  await expect(dataset(page, SCHOOLS)).toBeDisabled()
  await expect(page.getByLabel('Quién publica')).toHaveValue('Municipalidad de Noetinger')
  await page.getByLabel('Email de contacto').fill('transparencia@noetinger.gob.ar')
  await page.getByRole('button', { name: 'Guardar el catálogo' }).click()
  await expect(dataset(page, SCHOOLS)).toBeEnabled()

  // The history has the indicators of the page, so it waits for one.
  await expect(page.getByText('Todavía no hay nada para publicar.')).toBeVisible()
  await chooseIndicator(page, 'Presupuesto ejecutado', true)
  await expect(page.getByText(/^Todavía no se publicó · \d+ filas/).first()).toBeVisible()
  await choose(page, HISTORY, true)
  await choose(page, SCHOOLS, true)

  // Anyone gets there from the public page, without signing in.
  await visitor.goto('/p/noetinger')
  await visitor.getByRole('link', { name: 'Ver el catálogo de datos abiertos' }).click()
  await expect(visitor.getByRole('heading', { name: 'Datos abiertos de Noetinger' })).toBeVisible()
  await expect(visitor.getByRole('link', { name: 'Creative Commons Attribution 4.0' }))
    .toBeVisible()
  const history = visitor.getByRole('article', { name: HISTORY })
  await expect(history).toContainText(/Última actualización: \d\d\/\d\d\/\d{4}/)
  const arriving = visitor.waitForEvent('download')
  await history.getByRole('link', { name: `Descargar ${HISTORY} en CSV` }).click()
  const download = await arriving
  expect(download.suggestedFilename()).toBe('indicadores-mensuales.csv')
  const table = await (
    await visitor.request.get('/api/public/noetinger/datasets/indicadores-mensuales.csv')
  ).text()
  const [header, ...rows] = table.trim().split('\r\n')
  expect(header).toBe('indice_tiempo,presupuesto_ejecutado')
  expect(rows.length).toBeGreaterThanOrEqual(12)
  for (const row of rows) expect(row).toMatch(/^\d{4}-\d\d-01,(0\.\d+|1)?$/)

  // What a portal reads leads to files that are there.
  const catalog = await (await visitor.request.get('/api/public/noetinger/data.json')).json()
  expect(catalog.publisher.mbox).toBe('transparencia@noetinger.gob.ar')
  expect(catalog.dataset.map((item: { title: string }) => item.title)).toEqual([HISTORY, SCHOOLS])
  for (const item of catalog.dataset) {
    for (const { downloadURL } of item.distribution) {
      expect((await visitor.request.head(downloadURL)).status(), downloadURL).toBe(200)
    }
  }

  // Withdrawing takes effect at once. It also leaves the page as the other tests expect it.
  await choose(page, SCHOOLS, false)
  await choose(page, HISTORY, false)
  await chooseIndicator(page, 'Presupuesto ejecutado', false)
  await visitor.reload()
  await expect(visitor.getByText('Todavía no hay conjuntos de datos publicados.')).toBeVisible()
  expect(
    (
      await visitor.request.get('/api/public/noetinger/datasets/establecimientos-educativos.csv')
    ).status(),
  ).toBe(404)
  await visitor.context().close()
})

test('somebody with the permission uploads data, and the public sees every change', async ({
  page,
  browser,
}) => {
  // Several people and files in one go.
  test.slow()
  await login(page, 'admin@noetinger.test')
  await openData(page)
  await expect(page.getByRole('heading', { name: 'Datos abiertos' })).toBeVisible()
  // The other test may have presented the catalogue already.
  if (await page.getByText('Completá la presentación del catálogo').isVisible()) {
    await page.getByLabel('Email de contacto').fill('transparencia@noetinger.gob.ar')
    await page.getByRole('button', { name: 'Guardar el catálogo' }).click()
  }
  await logout(page)

  await login(page, 'carga@noetinger.test')
  await expect(sidebar(page).getByRole('link', { name: 'Página pública' })).toHaveCount(0)
  await openData(page)
  await page.getByRole('button', { name: 'Nuevo conjunto de datos' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Nombre público').fill('Compras por área')
  await dialog.getByLabel('Definición').fill('Lo que compró cada área.')
  await dialog.getByLabel('Fuente').fill('Secretaría de Hacienda')
  await dialog.getByLabel('Temas').press('ArrowDown')
  await page.getByRole('option', { name: 'Economía y finanzas' }).click()
  // Closes the list, which may cover the rest of the form.
  await dialog.getByLabel('Temas').press('Tab')
  await dialog.getByRole('button', { name: 'Crear' }).click()

  // The first file. One number of the column tells how the others are written.
  await page.getByRole('button', { name: 'Subir el archivo' }).click()
  const first = 'Área;Compras;Monto\r\nObras Públicas;14;1.250.300\r\nSalud;3;845.120\r\n'
  await upload(page, 'compras.csv', first)
  const sample = page.getByRole('table', { name: 'Primeras filas' })
  await expect(sample.getByRole('row').nth(2)).toHaveText('Salud—845.120')
  await page.getByLabel('monto cuenta casos').uncheck()
  await page.getByLabel('Qué cambió (opcional)').first().fill('Tercer trimestre.')
  await page.getByRole('button', { name: 'Publicar la versión nueva' }).click()
  await expect(page.getByText(/^Versión 1, publicada el .* por Carla Carga/)).toBeVisible()

  await page.getByRole('button', { name: 'Subir una versión nueva' }).click()
  await upload(page, 'compras.csv', `${first}Cultura;9;95.400\r\n`)
  await expect(page.getByText('Antes tenía 2 filas; ahora, 3.')).toBeVisible()
  await page.getByRole('button', { name: 'Publicar la versión nueva' }).click()
  await expect(page.getByText(/^Versión 2, publicada/)).toBeVisible()
  await page.getByLabel('Nombre público').fill('Compras del municipio')
  await page.getByRole('button', { name: 'Guardar la ficha' }).click()
  await expect(page.getByText(/^Versión 3, publicada/)).toBeVisible()

  const visitor = await (await browser.newContext()).newPage()
  await visitor.goto('/p/noetinger/datos')
  const shown = visitor.getByRole('article', { name: 'Compras del municipio' })
  await expect(shown).toContainText(/Versión 3, publicada el .* por Carla Carga/)
  await shown.getByText('Historial de cambios').click()
  const entries = shown.locator('ol > li')
  await expect(entries).toHaveCount(3)
  await expect(entries.nth(0)).toContainText('Se corrigió: el nombre.')
  await expect(entries.nth(1)).toContainText('Datos nuevos: de 2 a 3 filas.')
  await expect(entries.nth(2)).toContainText('Tercer trimestre.')
  const file = async (version: string) =>
    (
      await visitor.request.get(`/api/public/noetinger/datasets/compras-por-area${version}.csv`)
    ).text()
  expect(await file('/versions/1')).toBe(
    'area,compras,monto\r\nObras Públicas,14,1250300\r\nSalud,,845120\r\n',
  )
  expect((await file('')).trim().split('\r\n')).toHaveLength(4)

  // Hidden, nobody sees it or its history; it also leaves the page as the other tests expect.
  await page.getByRole('switch', { name: 'Mostrar en el portal público' }).locator('xpath=..').click()
  await expect(page.getByText('Está oculto:')).toBeVisible()
  await visitor.reload()
  await expect(visitor.getByRole('article', { name: 'Compras del municipio' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Eliminar el conjunto de datos' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Eliminar' }).click()
  await expect(page.getByRole('heading', { name: 'Datos abiertos', level: 2 })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Compras del municipio' })).toHaveCount(0)
  await visitor.context().close()
})
