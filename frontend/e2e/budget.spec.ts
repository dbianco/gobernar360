import path from 'node:path'

import { expect, type Locator, type Page, test } from '@playwright/test'

import { login, logout, sidebar } from './helpers.ts'

// Comuna Demo has the dashboard and no budget: what is loaded there are the sample files the
// API's tests use, with the figures each one must give.
const FILES = path.resolve(import.meta.dirname, '../../backend/tests/imports/files')
const year = new Date().getFullYear()

async function openBudget(page: Page, tab?: string) {
  await sidebar(page).getByRole('link', { name: 'Presupuesto' }).click()
  await expect(page.getByRole('heading', { name: 'Presupuesto', level: 2 })).toBeVisible()
  if (tab) await page.getByRole('tab', { name: tab }).click()
}

async function upload(page: Page, kind: string, file: string) {
  const card = page.getByRole('region', { name: kind })
  await card.locator('input[type=file]').setInputFiles(path.join(FILES, file))
  await card.getByRole('button', { name: `Revisar archivo de ${kind}` }).click()
  await expect(page.getByRole('heading', { name: file })).toBeVisible()
}

/** Choices are saved on the server first and then shown, so they are clicked, not checked. */
async function publish(page: Page, name: string, published = true) {
  const choice = page.getByRole('checkbox', { name: `Publicar ${name}`, exact: true })
  if ((await choice.isChecked()) === published) return
  await choice.click()
  await expect(choice).toBeChecked({ checked: published })
}

const row = (scope: Page | Locator, name: string) =>
  scope.getByRole('row', { name: new RegExp(`^${name}`) })

test('a commune loads its budget and its execution from its own files, and undoes them', async ({
  page,
}) => {
  await login(page, 'admin@comuna-demo.test')
  await openBudget(page, 'Parámetros')
  await page.getByRole('button', { name: 'Empezar con las más usadas' }).click()
  await expect(page.getByText('Objeto del gasto', { exact: true })).toBeVisible()

  // A file with mistakes says which rows, and why, and loads nothing.
  await page.getByRole('tab', { name: 'Cargar archivos' }).click()
  await upload(page, 'Partidas del presupuesto', 'budget_lines_with_errors.csv')
  await expect(row(page, '9 93.10.01')).toContainText('«ochenta» no es un importe.')
  await expect(row(page, '8 91.20.01')).toContainText('Ya está en la fila 4 del archivo.')
  await page.getByRole('button', { name: 'Descartar' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Descartar' }).click()

  // Given in the wrong place, the file is recognised and read as what it is.
  await upload(page, 'Ejecución mensual', 'budget_lines.csv')
  await expect(page.getByText('Este archivo parece ser de «Partidas del presupuesto»')).toBeVisible()
  await page.getByRole('button', { name: 'Revisarlo como Partidas del presupuesto' }).click()
  await expect(page.getByText(/Gastos aprobados: \$\s630\.000\.000,75/)).toBeVisible()
  // Last year's: its months are over whenever this runs.
  await page.getByRole('textbox', { name: 'Año del presupuesto' }).fill(String(year - 1))
  await page.keyboard.press('Tab')
  await expect(page.getByText(`Se crea el presupuesto ${year - 1}.`)).toBeVisible()
  await page.getByRole('button', { name: 'Cargar 11 filas' }).click()
  await expect(page.getByText('Listo: se cargó budget_lines.csv.')).toBeVisible()

  await upload(page, 'Ejecución mensual', 'budget_execution.csv')
  await page.getByRole('button', { name: 'Cargar 33 filas' }).click()
  await expect(page.getByText('Listo: se cargó budget_execution.csv.')).toBeVisible()

  // The summary gives the percentages of the file.
  await page.getByRole('tab', { name: 'Resumen' }).click()
  const areas = page.getByRole('region', { name: 'Gastos por área' })
  await expect(row(areas, 'Obras y Servicios')).toContainText('29 %')
  await expect(row(areas, 'Obras y Servicios')).toContainText('23,2 %')
  await expect(row(areas, 'Total')).toContainText('26,5 %')

  // The same file again has nothing new.
  await page.getByRole('tab', { name: 'Cargar archivos' }).click()
  await upload(page, 'Partidas del presupuesto', 'budget_lines.csv')
  await page.getByRole('textbox', { name: 'Año del presupuesto' }).fill(String(year - 1))
  await page.keyboard.press('Tab')
  await expect(page.getByText('No hay nada nuevo para cargar.')).toBeVisible()
  await page.getByRole('button', { name: 'Descartar' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Descartar' }).click()

  // Each file can be undone, the last one first.
  await page.getByRole('button', { name: 'Deshacer budget_lines.csv' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Deshacer' }).click()
  await expect(page.getByText(/No se puede deshacer/)).toBeVisible()
  for (const file of ['budget_execution.csv', 'budget_lines.csv']) {
    await page.getByRole('button', { name: `Deshacer ${file}` }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Deshacer' }).click()
    await expect(page.getByRole('button', { name: `Deshacer ${file}` })).toHaveCount(0)
  }
  await page.getByRole('tab', { name: 'Resumen' }).click()
  await expect(page.getByText('Todavía no hay un presupuesto cargado')).toBeVisible()
})

test('residents see only the area that was published, with the figures of the budget', async ({
  page,
  browser,
}) => {
  await login(page, 'admin@noetinger.test')
  await openBudget(page)
  const areas = page.getByRole('region', { name: 'Gastos por área' })
  const approved = '1.160.000.000'
  await expect(row(areas, 'Salud y Medioambiente')).toContainText(approved)

  await sidebar(page).getByRole('link', { name: 'Página pública' }).click()
  await page.getByRole('switch', { name: /^Publicar Presupuesto/ }).click()
  await expect(page.getByRole('checkbox', { name: `Publicar ${year}`, exact: true })).toBeEnabled()
  await publish(page, String(year))
  await publish(page, 'Presupuesto aprobado por área')
  await publish(page, 'Presupuesto ciudadano: de cada $100, cuánto va a cada área')
  await publish(page, 'Salud y Medioambiente')

  const resident = await (await browser.newContext()).newPage()
  await resident.goto('/p/noetinger')
  const budget = resident.getByRole('region', { name: 'Presupuesto', exact: true })
  await expect(budget.getByText(/^\$\s100 van a Salud y Medioambiente$/)).toBeVisible()
  await expect(row(budget, 'Salud y Medioambiente')).toContainText(approved)
  await expect(budget.getByText(/no es el presupuesto entero/)).toBeVisible()
  // Neither the other areas, nor the execution, which was not chosen.
  await expect(budget.getByText('Obras Públicas')).toHaveCount(0)
  await expect(budget.getByRole('region', { name: 'Cómo se va gastando' })).toHaveCount(0)

  await publish(page, 'Obras Públicas')
  await resident.reload()
  await expect(budget.getByText(/ van a Obras Públicas$/)).toBeVisible()

  // Unpublished, it is gone at once.
  await page.getByRole('switch', { name: /^Publicar Presupuesto/ }).click()
  await expect(page.getByRole('checkbox', { name: `Publicar ${year}`, exact: true })).toBeDisabled()
  await resident.reload()
  await expect(resident.getByRole('heading', { name: 'Noetinger' })).toBeVisible()
  await expect(budget).toHaveCount(0)
  await resident.context().close()
})

test('a project is charged to a line, which only whoever sees the budget can open', async ({
  page,
}) => {
  await login(page, 'carga@noetinger.test')
  await sidebar(page).getByRole('link', { name: 'Proyectos' }).click()
  await page.getByRole('tab', { name: 'Proyectos' }).click()
  await page.getByRole('link', { name: 'Pavimentación de la calle San Martín' }).click()
  const link = page.getByRole('link', { name: `01.20.03 · Pavimentación de calles (${year})` })
  await expect(link).toBeVisible()

  await page.getByRole('button', { name: 'Editar', exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('combobox', { name: 'Partida del presupuesto' }).fill('materiales')
  await page
    .getByRole('option', { name: `01.20.02 · Materiales para calles y veredas (${year})` })
    .click()
  await dialog.getByRole('button', { name: 'Guardar' }).click()
  const changed = page.getByRole('link', { name: /01\.20\.02 · Materiales para calles/ })
  await changed.click()
  await expect(
    page.getByRole('heading', { name: '01.20.02 · Materiales para calles y veredas' }),
  ).toBeVisible()
  await logout(page)
})

test('an amount that went in wrong is corrected, and the line says who did it', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await openBudget(page, 'Partidas')
  // The summary has a year to choose too.
  await expect(page.getByRole('button', { name: 'Agregar partida' })).toBeVisible()
  // Last year's: its months are over whenever this runs.
  const line = row(page, '01.20.01')
  const thisYear = await line.textContent()
  await page.getByLabel('Presupuesto', { exact: true }).selectOption(String(year - 1))
  await expect(line).not.toHaveText(thisYear!)
  await line.getByRole('button', { name: /^Corregir los importes de / }).click()
  const dialog = page.getByRole('dialog', { name: 'Corregir importes' })
  const approved = dialog.getByRole('textbox', { name: 'Importe aprobado' })
  const paid = dialog.getByRole('textbox', { name: 'Pagado de enero' })
  await expect(dialog.getByText(`(presupuesto ${year - 1})`)).toBeVisible()
  const before = { approved: await approved.inputValue(), paid: await paid.inputValue() }

  // A dot meant as the decimal comma is seen before it is saved.
  await paid.fill('1.234')
  await expect(dialog.getByText(/^Se lee \$\s1\.234,00$/)).toBeVisible()
  await paid.fill('1234.5')
  await approved.fill('1,000,000,000.25')
  const result = dialog.getByRole('region', { name: 'Cómo queda' })
  await expect(result.getByText(/^antes .* %$/)).toHaveCount(2)
  const ratio = (await result.getByText(/^[\d,]+ %$/).first().textContent())!
  await dialog.getByRole('textbox', { name: 'Motivo del cambio' }).fill('Error de coma')
  await dialog.getByRole('button', { name: 'Guardar' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(line).toContainText(ratio)

  await line.getByRole('link', { name: '01.20.01' }).click()
  const change = page
    .getByRole('region', { name: 'Historial de cambios' })
    .getByRole('row', { name: /A mano/ })
  await expect(change).toContainText('Admin')
  await expect(change).toContainText('Motivo: Error de coma')
  await expect(change).toContainText(`Aprobado: $ ${before.approved} → $ 1.000.000.000,25`)
  await expect(change).toContainText(`Pagado de enero: $ ${before.paid} → $ 1.234,50`)
  await expect(page.getByRole('row', { name: /^Enero/ })).toContainText('1.234,50')
})

test('a viewer reads the budget and loads nothing', async ({ page }) => {
  await login(page, 'lectura@noetinger.test')
  await openBudget(page)

  await expect(page.getByRole('tab', { name: 'Cargar archivos' })).toHaveCount(0)
  await page.getByRole('tab', { name: 'Partidas' }).click()
  await expect(page.getByRole('link', { name: '01.20.01' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Agregar partida' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /^Corregir los importes/ })).toHaveCount(0)
  await page.goto('/d/budget/load')
  await expect(page.getByText('No tenés acceso')).toBeVisible()
})
