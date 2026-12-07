import { expect, type Page, test } from '@playwright/test'

import { login, logout, sidebar } from './helpers.ts'

const TITLES = [
  'Nómina de funcionarios',
  'Escala salarial',
  'Ordenanza presupuestaria',
  'Ordenanza tarifaria',
]
const FILES = '/api/public/noetinger/datasets'

async function openTransparency(page: Page) {
  await sidebar(page).getByRole('link', { name: 'Datos abiertos' }).click()
  await page.getByRole('link', { name: 'Transparencia activa' }).click()
}

const tab = (page: Page, name: string) => page.getByRole('tab', { name }).click()

/** The switches are drawn by their labels. */
async function choose(page: Page, title: string, published: boolean) {
  const control = page.getByRole('switch', { name: `Mostrar ${title} en el portal público` })
  await control.locator('xpath=..').click()
  await expect(control).toBeChecked({ checked: published })
}

test('the four datasets of the Province are made from what is kept, names only by decision', async ({
  page,
  browser,
}) => {
  // Two people, four datasets and what the public gets of each.
  test.slow()
  await login(page, 'admin@noetinger.test')
  await sidebar(page).getByRole('link', { name: 'Datos abiertos' }).click()
  await expect(page.getByRole('link', { name: 'Transparencia activa' })).toBeVisible()
  // The test of the open data may have presented the catalogue already.
  if (await page.getByText('Completá la presentación del catálogo').isVisible()) {
    await page.getByLabel('Email de contacto').fill('transparencia@noetinger.gob.ar')
    await page.getByRole('button', { name: 'Guardar el catálogo' }).click()
    await expect(page.getByLabel('Email de contacto')).toHaveCount(0)
  }
  await logout(page)
  const visitor = await (await browser.newContext()).newPage()
  const text = async (name: string) =>
    (await visitor.request.get(`${FILES}/${name}`)).text()

  // Nothing is out until each one is shown.
  await login(page, 'carga@noetinger.test')
  await openTransparency(page)
  await expect(page.getByText('Falta la ordenanza de')).toBeVisible()
  expect((await visitor.request.get(`${FILES}/escala-salarial.csv`)).status()).toBe(404)
  for (const title of TITLES) await choose(page, title, true)

  // A raise: a new scale, from the last one.
  await tab(page, 'Escala salarial')
  await page.getByRole('button', { name: 'Nueva escala' }).click()
  await page.getByLabel('Sueldo básico de la fila 1').fill('4000000,5')
  await page.getByLabel('Qué cambió (opcional)').fill('Paritaria.')
  await page.getByRole('button', { name: 'Guardar la escala' }).click()
  await expect(page.getByText('Vigente', { exact: true })).toBeVisible()
  const [header, mayor] = (await text('escala-salarial.csv')).split('\r\n')
  expect(header).toBe('denominacion_cargo,categoria,salario_basico')
  expect(mayor).toMatch(/^Intendente,.*,4000000\.5$/)

  // The ordinance that was missing, as a document.
  await tab(page, 'Ordenanzas')
  await page.getByRole('button', { name: 'Agregar ordenanza tarifaria' }).click()
  const dialog = page.getByRole('dialog')
  const year = await dialog.getByLabel('Año').inputValue()
  await dialog.getByLabel('Número').fill('1182')
  await dialog.locator('input[type=file]').setInputFiles({
    name: 'tarifaria.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4\n% Ordenanza tarifaria\n%%EOF\n'),
  })
  await dialog.getByRole('button', { name: 'Guardar' }).click()
  await expect(dialog).toHaveCount(0)
  await tab(page, 'Resumen')
  await expect(page.getByText('Al día')).toHaveCount(4)

  // The public has the scales and the ordinances, the earlier ones too, and the posts of the
  // officials without their names.
  await visitor.goto('/p/noetinger/datos')
  const scale = visitor.getByRole('article', { name: 'Escala salarial' })
  await expect(scale).toContainText(/Versión 2, publicada el .* por Carla Carga/)
  await expect(scale.getByRole('link', { name: /^Escala salarial \(.*\) en XLSX$/ })).toHaveCount(3)
  const opened = await visitor.request.get(`${FILES}/ordenanza-tarifaria/files/ordenanza-tarifaria-${year}.pdf`)
  expect(opened.headers()['content-type']).toBe('application/pdf')
  expect(await opened.text()).toContain('% Ordenanza tarifaria')
  const staff = await text('nomina-de-funcionarios.csv')
  expect(staff.split('\r\n')[0]).toBe('cargo,categoria,salario_basico')
  expect(staff).toMatch(/\r\nIntendente,.*,4000000\.5\r\n/)
  expect(staff).not.toContain('Quiroga')

  // What the Province gets.
  const arriving = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Descargar el paquete' }).click()
  expect((await arriving).suggestedFilename()).toMatch(/\.zip$/)
  await tab(page, 'Nómina de funcionarios')
  await expect(page.getByText('Lo deciden quienes administran el municipio.')).toBeVisible()
  await logout(page)

  // An administrator says the municipality decided to give the names, and goes back on it.
  await login(page, 'admin@noetinger.test')
  await openTransparency(page)
  await tab(page, 'Nómina de funcionarios')
  await page.getByRole('button', { name: 'Publicar los nombres' }).click()
  await dialog.getByLabel('Norma o motivo').fill('Decreto 45')
  await dialog.getByLabel('El municipio decidió').check()
  await dialog.getByRole('button', { name: 'Publicar los nombres' }).click()
  await expect(page.getByText('Ana Administradora decidió publicarlos. Decreto 45')).toBeVisible()
  const named = await text('nomina-de-funcionarios.csv')
  expect(named.split('\r\n')[0]).toBe(
    'apellido,nombre,nivel_jerarquico,cargo,funciones,dependencia_jerarquica,fecha_inicio,fecha_fin',
  )
  expect(named).toContain('Quiroga')
  await page.getByRole('button', { name: 'Dejar de publicar los nombres' }).click()
  await dialog.getByRole('button', { name: 'Dejar de publicar los nombres' }).click()
  await expect(page.getByText('Ana Administradora decidió dejar de publicarlos.')).toBeVisible()
  expect(await text('nomina-de-funcionarios.csv')).not.toContain('Quiroga')

  // Hidden, they are gone; it also leaves the page as the other tests expect it.
  await tab(page, 'Resumen')
  for (const title of TITLES) await choose(page, title, false)
  expect((await visitor.request.get(`${FILES}/nomina-de-funcionarios.csv`)).status()).toBe(404)
  await visitor.context().close()
})
