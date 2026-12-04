import path from 'node:path'

import { expect, type Page, test } from '@playwright/test'

import { backendCommand, login, sidebar } from './helpers.ts'

const SAMPLES = path.resolve(import.meta.dirname, '../../docs/idecor/samples')
const HISTORY = 'Indicadores de gestión por mes'
const SCHOOLS = 'Establecimientos educativos'

const dataset = (page: Page, title: string) =>
  page.getByRole('switch', { name: `Publicar ${title}` })

/** The switches are drawn by their labels. */
async function choose(page: Page, title: string, published: boolean) {
  await dataset(page, title).locator('xpath=..').click()
  await expect(dataset(page, title)).toBeChecked({ checked: published })
}

async function chooseIndicator(page: Page, name: string, published: boolean) {
  const box = page.getByRole('checkbox', { name: `Publicar ${name}` })
  await box.click()
  await expect(box).toBeChecked({ checked: published })
}

test('the datasets chosen are downloaded by anyone and harvested as a catalogue', async ({
  page,
  browser,
}) => {
  backendCommand('import-idecor', 'noetinger', '--layers', 'schools', '--from-dir', SAMPLES)
  await login(page, 'admin@noetinger.test')
  await sidebar(page).getByRole('link', { name: 'Página pública' }).click()
  const section = page.getByRole('region', { name: 'Datos abiertos' })
  const visitor = await (await browser.newContext()).newPage()
  expect((await visitor.request.get('/api/public/noetinger/data.json')).status()).toBe(404)

  // Nothing can be chosen before saying who publishes it.
  await expect(dataset(page, SCHOOLS)).toBeDisabled()
  await expect(section.getByLabel('Quién publica')).toHaveValue('Municipalidad de Noetinger')
  await section.getByLabel('Email de contacto').fill('transparencia@noetinger.gob.ar')
  await section.getByRole('button', { name: 'Guardar el catálogo' }).click()
  await expect(dataset(page, SCHOOLS)).toBeEnabled()

  // The history has the indicators of the page, so it waits for one.
  await expect(section.getByText('Todavía no hay nada para publicar.')).toBeVisible()
  await chooseIndicator(page, 'Presupuesto ejecutado', true)
  await expect(section.getByText('Columnas: indice_tiempo, presupuesto_ejecutado')).toBeVisible()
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
