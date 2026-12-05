import { expect, type Locator, type Page, test } from '@playwright/test'

import { login, logout, sidebar } from './helpers.ts'

// Everything of a purchase, as a municipality goes through it, and what each reader is told.
const TITLE = 'Bancos para la plaza central'
const row = (scope: Page | Locator, name: string) => scope.getByRole('row', { name })

/** Days from today in Argentina, as they are typed. */
function day(from: number): string {
  return new Date(Date.now() + from * 24 * 60 * 60 * 1000).toLocaleDateString('es-AR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    timeZone: 'America/Argentina/Buenos_Aires',
  })
}

async function openPurchases(page: Page, tab?: string) {
  await sidebar(page).getByRole('link', { name: 'Compras' }).click()
  await expect(page.getByRole('heading', { name: 'Compras', level: 2 })).toBeVisible()
  if (tab) await page.getByRole('tab', { name: tab }).click()
}

async function openPurchase(page: Page, title = TITLE) {
  await openPurchases(page, 'Compras')
  await page.getByRole('searchbox', { name: 'Buscar' }).fill(title)
  await page.getByRole('link', { name: title }).click()
  await expect(page.getByRole('heading', { name: title })).toBeVisible()
}

async function pick(page: Page, dialog: Locator, field: string, typed: string, option: RegExp) {
  await dialog.getByRole('combobox', { name: field }).fill(typed)
  await page.getByRole('option', { name: option }).click()
}

async function save(dialog: Locator, button = 'Guardar') {
  await dialog.getByRole('button', { name: button, exact: true }).click()
  await expect(dialog).toHaveCount(0)
}

test('a purchase goes from the need to the last payment, and is published as open data', async ({
  page,
  browser,
}) => {
  await login(page, 'carga@noetinger.test')
  await openPurchases(page, 'Compras')
  await page.getByRole('button', { name: 'Nueva compra' }).click()
  let dialog = page.getByRole('dialog', { name: 'Nueva compra' })
  await dialog.getByRole('textbox', { name: 'Qué se compra' }).fill(TITLE)
  await dialog.getByRole('textbox', { name: 'Expediente o número' }).fill('Licitación 99/2026')
  await dialog.getByRole('textbox', { name: 'Importe estimado' }).fill('5.000.000')
  await dialog.getByRole('textbox', { name: 'Para qué hace falta' }).fill('Los actuales están rotos.')
  await dialog.getByRole('textbox', { name: 'Notas internas' }).fill('Que no sean de madera.')
  await pick(page, dialog, 'Partida del presupuesto', 'plazas', /Plazas y espacios verdes/)
  await save(dialog, 'Crear en planificación')
  await expect(page.getByRole('heading', { name: TITLE })).toBeVisible()

  // Without a closing date nobody could be called.
  await page.getByRole('button', { name: 'Cambiar estado' }).click()
  dialog = page.getByRole('dialog', { name: 'Cambiar estado' })
  await dialog.getByLabel('Qué pasó').selectOption('Abrir el llamado')
  await expect(dialog.getByText(/Falta la fecha de cierre/)).toBeVisible()
  await dialog.getByRole('button', { name: 'Cancelar', exact: true }).click()
  await page.getByRole('button', { name: 'Editar', exact: true }).click()
  dialog = page.getByRole('dialog', { name: 'Editar compra' })
  await dialog.getByRole('textbox', { name: 'Cierre', exact: true }).fill(day(-2))
  await dialog.getByRole('textbox', { name: 'Hora de cierre' }).fill('9.30')
  await save(dialog)
  await page.getByRole('button', { name: 'Cambiar estado' }).click()
  dialog = page.getByRole('dialog', { name: 'Cambiar estado' })
  await dialog.getByLabel('Qué pasó').selectOption('Abrir el llamado')
  await dialog.getByRole('textbox', { name: 'Cuándo' }).fill(day(-20))
  await save(dialog, 'Abrir el llamado')
  await expect(page.getByText('En curso', { exact: true }).first()).toBeVisible()

  for (const [name, amount] of [
    ['Metalúrgica Noetinger', '4.800.000'],
    ['Constructora Tres Ríos', '5.100.000,50'],
  ]) {
    await page.getByRole('button', { name: 'Cargar oferta' }).click()
    dialog = page.getByRole('dialog', { name: 'Cargar oferta' })
    await pick(page, dialog, 'Oferente', name, new RegExp(name))
    await dialog.getByRole('textbox', { name: 'Recibida' }).fill(day(-3))
    await dialog.getByRole('textbox', { name: 'Importe' }).fill(amount)
    await save(dialog)
  }
  const offers = page.getByRole('region', { name: 'Ofertas' })
  await expect(row(offers, 'Metalúrgica Noetinger SRL')).toContainText('4.800.000,00')
  await logout(page)

  // Whoever only reads is not told who competes, nor the notes.
  await login(page, 'lectura@noetinger.test')
  await openPurchase(page)
  await expect(offers.getByText('Quiénes ofertaron se sabe cuando se adjudica.')).toBeVisible()
  await expect(page.getByText('Metalúrgica')).toHaveCount(0)
  await expect(page.getByText('Que no sean de madera.')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Cambiar estado' })).toHaveCount(0)
  await logout(page)

  // It is published while offers compete: the page does not tell them either.
  await login(page, 'admin@noetinger.test')
  await sidebar(page).getByRole('link', { name: 'Página pública' }).click()
  const publish = async (name: string) => {
    const choice = page.getByRole('checkbox', { name: `Publicar ${name}` })
    if (await choice.isChecked()) return
    await choice.click()
    await expect(choice).toBeChecked()
  }
  const purchases = page.getByRole('switch', { name: /^Publicar Compras/ })
  if (!(await purchases.isChecked())) await purchases.click()
  await expect(page.getByRole('checkbox', { name: `Publicar ${TITLE}` })).toBeEnabled()
  await publish(TITLE)
  await publish('Archivo de datos abiertos (OCDS)')
  const resident = await (await browser.newContext()).newPage()
  await resident.goto('/p/noetinger')
  const published = resident.getByRole('article', { name: TITLE })
  await expect(published).toContainText('En curso')
  await expect(published).toContainText('09:30')
  await expect(resident.getByText('Metalúrgica')).toHaveCount(0)

  await openPurchase(page)
  await page.getByRole('button', { name: 'Adjudicar', exact: true }).click()
  dialog = page.getByRole('dialog', { name: 'Adjudicar' })
  await expect(dialog.getByRole('textbox', { name: 'Importe adjudicado' })).toHaveValue(
    '4.800.000,00',
  )
  await save(dialog)
  await expect(page.getByText('Adjudicada', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Cargar contrato u orden de compra' }).click()
  dialog = page.getByRole('dialog', { name: 'Cargar contrato u orden de compra' })
  await dialog.getByRole('textbox', { name: 'Número' }).fill('OC 500/2026')
  await save(dialog)
  const contract = page.getByRole('region', { name: 'OC 500/2026' })
  await contract.getByRole('button', { name: 'Cargar pago' }).click()
  dialog = page.getByRole('dialog', { name: 'Cargar pago' })
  await dialog.getByRole('textbox', { name: 'Pagado' }).fill('1.200.000')
  await save(dialog)
  await expect(contract.getByText(/^Pagado: \$\s1\.200\.000,00 \(25 %\)$/)).toBeVisible()
  const history = page.getByRole('region', { name: 'Historial' })
  await expect(history.getByText('Se cargó un pago')).toBeVisible()
  await expect(history.getByText('Ana Administradora').first()).toBeVisible()

  // The page follows at once, and the file has the whole process in the standard's words.
  await resident.reload()
  await expect(published).toContainText(/Adjudicado a Metalúrgica Noetinger SRL por \$\s4\.800\.000/)
  const files = resident.getByRole('region', { name: 'Datos abiertos' })
  const link = await files.getByRole('link', { name: 'Descargar JSON' }).getAttribute('href')
  const dataset = await (await resident.request.get(link!)).json()
  expect(dataset.version).toBe('1.1')
  const release = dataset.releases.find(
    (entry: { tender: { title: string } }) => entry.tender.title === TITLE,
  )
  expect(release.ocid).toMatch(/^ocds-000000-noetinger-\d+$/)
  expect(release.tag).toEqual(['planning', 'tender', 'award', 'contract', 'implementation'])
  expect(release.tender.status).toBe('complete')
  expect(release.tender.numberOfTenderers).toBe(2)
  expect(release.contracts[0].implementation.transactions[0].value).toEqual({
    amount: 1200000,
    currency: 'ARS',
  })
  expect(JSON.stringify(dataset)).not.toContain('madera')
  // The budget line is a choice of its own.
  expect(release.planning).toEqual({ rationale: 'Los actuales están rotos.' })
  await resident.context().close()
})

test('a direct purchase is one form, and a person who sells is known only to some', async ({
  page,
}) => {
  await login(page, 'carga@noetinger.test')
  await openPurchases(page, 'Compras')
  await page.getByRole('button', { name: 'Cargar compra directa' }).click()
  const dialog = page.getByRole('dialog', { name: 'Compra directa ya hecha' })
  await dialog.getByRole('textbox', { name: 'Qué se compra' }).fill('Cortinas para el salón')
  await pick(page, dialog, 'Proveedor', '27-24444444', /Tejidos Doña Rosa/)
  await dialog.getByRole('textbox', { name: 'Importe' }).fill('85000,5')
  await save(dialog)
  await expect(page.getByRole('heading', { name: 'Cortinas para el salón' })).toBeVisible()
  await expect(page.getByText('Contratación directa')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Tejidos Doña Rosa' }).first()).toBeVisible()
  const release = page.getByRole('link', { name: 'Descargar en OCDS' })
  const href = await release.getAttribute('href')
  const data = await (await page.request.get(href!)).text()
  expect(data).toContain('Persona humana')
  expect(data).not.toContain('Rosa')

  // She stays in the registry: her purchase needs her.
  await page.getByRole('link', { name: 'Tejidos Doña Rosa' }).first().click()
  await page.getByRole('button', { name: 'Eliminar', exact: true }).first().click()
  await page.getByRole('dialog').getByRole('button', { name: 'Eliminar' }).click()
  await expect(page.getByText(/está siendo usado por otros registros/)).toBeVisible()
})

test('the summary tells how the year is going, and the administrator says who buys', async ({
  page,
}) => {
  await login(page, 'admin@noetinger.test')
  await openPurchases(page)
  await expect(page.getByRole('region', { name: 'Reciben ofertas' })).toContainText(
    'Luminarias LED para el barrio Norte',
  )
  const methods = page.getByRole('region', { name: 'Cómo se compró' })
  await expect(methods.getByRole('row', { name: /^Licitación pública/ })).toBeVisible()
  await expect(page.getByRole('link', { name: /^Descargar las compras de/ })).toBeVisible()

  await page.getByRole('tab', { name: 'Parámetros' }).click()
  await page.getByRole('textbox', { name: 'CUIT del municipio' }).fill('30-99999999-4')
  const settings = page.getByRole('region', { name: 'Cómo compra el municipio' })
  await settings.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByText('Revisá los datos ingresados.')).toBeVisible()
  await page.getByRole('textbox', { name: 'CUIT del municipio' }).fill('30-99999999-5')
  await settings.getByRole('button', { name: 'Guardar' }).click()
  await expect(settings.getByText('Guardado.')).toBeVisible()
})
